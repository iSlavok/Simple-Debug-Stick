import org.gradle.api.tasks.bundling.AbstractArchiveTask
import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import org.jetbrains.kotlin.gradle.dsl.KotlinVersion
import org.jetbrains.kotlin.gradle.tasks.KotlinCompile

// Build script for the unobfuscated era (Minecraft 26+). No Yarn mappings exist; the
// game ships with Mojang names, so this uses the non-remapping Loom variant.
plugins {
    id("dev.kikugie.stonecutter")
    id("net.fabricmc.fabric-loom") version "1.20.2" // non-remapping variant
    kotlin("jvm") version "2.4.10"
    id("me.modmuss50.mod-publish-plugin") version "2.2.1"
}

data class Unobf(
    val fapi: String,
    val flk: String,
    val runtimeJava: Int,     // Java the game requires at runtime (fabric.mod.json + mixin level)
    // Every Minecraft version this anchor's jar is claimed to run on, ascending.
    val gameVersions: List<String>,
    val recipeEra: String = "transform-new",
) {
    // Derived, never hand-written - same rule as the yarn matrix in build.gradle.kts.
    val depends: String get() = ">=${gameVersions.first()} <=${gameVersions.last()}"
}

// Our bytecode targets 21; Java 21 classes run fine on the game's Java 25 runtime.
// The mixin compatibility level must match the game's class version, so that uses
// runtimeJava.
val compileJava = 21

val mcVersion = stonecutter.current.version
val u = when (mcVersion) {
    "26.1.2" -> Unobf(
        fapi = "0.155.5+26.1.2", flk = "1.13.13+kotlin.2.4.10", runtimeJava = 25,
        gameVersions = listOf("26.1", "26.1.1", "26.1.2"),
    )
    "26.2" -> Unobf(
        fapi = "0.161.2+26.2", flk = "1.13.13+kotlin.2.4.10", runtimeJava = 25,
        gameVersions = listOf("26.2"),
    )
    "26.3" -> Unobf(
        fapi = "0.170.0+26.3", flk = "1.13.13+kotlin.2.4.10", runtimeJava = 25,
        gameVersions = listOf("26.3"),
    )
    "26.4.1" -> Unobf(
        fapi = "0.170.1+26.4.1", flk = "1.13.13+kotlin.2.4.10", runtimeJava = 25,
        gameVersions = listOf("26.4", "26.4.1"),
    )
    else -> error("Unconfigured Minecraft version: $mcVersion")
}

version = "${property("mod_version")}+mc$mcVersion"
group = property("maven_group") as String
base { archivesName.set(property("archives_base_name") as String) }

repositories {
    mavenCentral()
}

dependencies {
    minecraft("com.mojang:minecraft:$mcVersion")
    // No mappings() — unobfuscated.
    implementation("net.fabricmc:fabric-loader:${property("loader_version")}")
    implementation("net.fabricmc.fabric-api:fabric-api:${u.fapi}")
    // Runtime-only language adapter: our code never references its classes, but the
    // mod depends on it in fabric.mod.json, so the dev client/server needs it on the
    // runtime classpath. Players supply it themselves at install time.
    runtimeOnly("net.fabricmc:fabric-language-kotlin:${u.flk}")

    testImplementation(kotlin("test"))
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.2")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test {
    useJUnitPlatform()
}

sourceSets.main {
    resources.srcDir("src/main/recipes/${u.recipeEra}")
}

// This jar is compiled against one Minecraft version but claims a whole band of patches.
// Describe that claim next to the jar: scripts/verify_compat.py and scripts/smoke_server.py
// read it and prove every claimed version, instead of trusting the list above.
val writeCompatManifest by tasks.registering {
    val jarFile = tasks.named<AbstractArchiveTask>("jar").flatMap { it.archiveFile }
    val manifest = layout.buildDirectory.file("compat.json")
    val anchor = mcVersion
    val claimed = u.gameVersions
    inputs.property("claimed", claimed)
    inputs.property("jar", jarFile.map { it.asFile.absolutePath })
    outputs.file(manifest)
    doLast {
        val versions = claimed.joinToString(", ") { "\"$it\"" }
        manifest.get().asFile.writeText(
            """{"jar": "${jarFile.get().asFile.invariantSeparatorsPath}", "anchor": "$anchor", "minecraft": [$versions]}""" + "\n",
        )
    }
}
tasks.named("assemble") { dependsOn(writeCompatManifest) }

// In-game gametest on the non-remapping toolchain. It is apply-only here (the registry
// API is Mojang-mapped), but booting proves the required Mojang-named mixin applied —
// which compile-time cannot check without remapping. Runs on the JDK 25 daemon.
fabricApi {
    configureTests {
        createSourceSet = true
        modId = "${property("archives_base_name")}-test"
        eula = true
    }
}
tasks.named("check") { dependsOn("runGameTest") }
dependencies {
    "gametestImplementation"("net.fabricmc.fabric-api:fabric-api:${u.fapi}")
}

tasks.processResources {
    val props = mapOf(
        "version" to project.version,
        "java_level" to u.runtimeJava,
        "minecraft_dep" to u.depends,
        "fabric_api_id" to "fabric-api", // the old "fabric" alias is gone in 26+
    )
    inputs.properties(props)
    filesMatching(listOf("fabric.mod.json", "*.mixins.json")) { expand(props) }
}

tasks.withType<JavaCompile>().configureEach { options.release.set(compileJava) }

tasks.withType<KotlinCompile>().configureEach {
    compilerOptions {
        jvmTarget.set(JvmTarget.fromTarget(compileJava.toString()))
        apiVersion.set(KotlinVersion.KOTLIN_2_0)
    }
}

java {
    withSourcesJar()
    val jv = JavaVersion.toVersion(compileJava)
    sourceCompatibility = jv
    targetCompatibility = jv
}

tasks.jar {
    from(rootProject.file("LICENSE")) { rename { "${it}_${base.archivesName.get()}" } }
}

// Non-remapping build: publish the plain `jar` (there is no remapJar here).
publishMods {
    file.set(tasks.named<AbstractArchiveTask>("jar").flatMap { it.archiveFile })
    version.set(project.version.toString())
    type.set(me.modmuss50.mpp.ReleaseType.STABLE)
    modLoaders.add("fabric")
    // Quilt Loader has no build for 26.4 yet.
    val quilt = mcVersion != "26.4.1"
    if (quilt) modLoaders.add("quilt")
    changelog.set("See https://github.com/iSlavok/Simple-Debug-Stick/releases")
    displayName.set("Simple Debug Stick ${property("mod_version")} (${if (quilt) "Fabric/Quilt" else "Fabric"}, MC $mcVersion)")
    modrinth {
        projectId.set(providers.gradleProperty("modrinth_id"))
        accessToken.set(providers.environmentVariable("MODRINTH_TOKEN"))
        // Modrinth guesses when this is missing, and rejects projects over it. Server-side only;
        // players can join without the mod.
        environment.set(SERVER_ONLY)
        minecraftVersions.addAll(u.gameVersions)
        requires("fabric-api")
        requires("fabric-language-kotlin")
    }
}
