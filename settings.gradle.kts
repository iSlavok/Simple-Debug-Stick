pluginManagement {
    repositories {
        maven("https://maven.fabricmc.net/") { name = "Fabric" }
        maven("https://maven.kikugie.dev/releases") { name = "KikuGie" }
        gradlePluginPortal()
        mavenCentral()
    }
}

plugins {
    id("dev.kikugie.stonecutter") version "0.10.1"
}

stonecutter {
    kotlinController = true
    centralScript = "build.gradle.kts"
    create(rootProject) {
        // One jar per anchor; each covers the patches listed in its build script via the
        // version range in fabric.mod.json. Split points follow what actually differs:
        //   1.19.2  - `Registries` only exists from 1.19.3.
        //   1.18.1  - block tags got TagKey / RegistryEntry in 1.18.2.
        //   1.20.5 data components, 1.21.2 the canMine signature, and the Java bumps.
        //   1.21.3, 1.21.4, 1.21.11 - intermediary ids re-issued or members removed.
        // scripts/check.sh proves every claimed patch resolves.
        versions(
            "1.18.1", "1.18.2", "1.19.2", "1.19.4", "1.20.4", "1.20.6", "1.21.1",
            "1.21.3", "1.21.4", "1.21.8", "1.21.10", "1.21.11",
        )
        // Minecraft 26+ is unobfuscated and needs JDK 25 + a non-remapping toolchain, so it
        // lives in its own build script. The daemon is pinned to 25 in
        // gradle/gradle-daemon-jvm.properties. Fail loudly on anything older: quietly
        // leaving these nodes out would make a release that is missing versions.
        check(JavaVersion.current() >= JavaVersion.VERSION_25) {
            "Building every version needs a JDK 25 Gradle daemon, this is ${JavaVersion.current()}"
        }
        for (mc in listOf("26.1.2", "26.2", "26.3", "26.4.1")) {
            version(mc, mc).buildscript = "build.unobfuscated.gradle.kts"
        }
        vcsVersion = "1.21.8"
    }
}

rootProject.name = "simple-debug-stick"

// The server plugin is a separate Gradle build (its own settings), kept out of the
// Stonecutter version grid. Included here only so the IDE lists its tasks (e.g.
// runServer); it is NOT wired into the root `build`. CI builds it via `-p plugin`.
includeBuild("plugin")
