"""What a survival player does with the debug stick; run by smoke_server.py on every version.

The mod (Fabric) and the plugin (Paper) are meant to behave the same, so both run this.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

AT = (0, -60, 2)

# A stand-in for a region protection plugin and a permissions plugin (Paper only). It also
# puts the ingredients into a real smithing table and reports what comes out.
GUARD = """
package smoke;

import org.bukkit.Material;
import org.bukkit.block.Block;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.Event;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityChangeBlockEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.java.JavaPlugin;

public final class Guard extends JavaPlugin implements Listener {
    @Override public void onEnable() {
        getServer().getPluginManager().registerEvents(this, this);
    }

    @Override public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        Player player = getServer().getPlayerExact(args[0]);
        Inventory table = player.openSmithingTable(null, true).getTopInventory();
        String[] inputs = {"NETHERITE_UPGRADE_SMITHING_TEMPLATE", "STICK", "NETHERITE_INGOT"};
        for (int slot = 0; slot < inputs.length; slot++) {
            table.setItem(slot, new ItemStack(Material.valueOf(inputs[slot])));
        }
        getServer().getScheduler().runTaskLater(this, () -> {
            ItemStack result = table.getItem(3);
            getLogger().info("smithing result: " + (result == null ? "nothing" : result.getType().name()));
            table.clear();
            player.closeInventory();
        }, 5L);
        return true;
    }

    @EventHandler public void join(PlayerJoinEvent event) {
        if (event.getPlayer().getName().equals("NoPerm")) {
            event.getPlayer().addAttachment(this, "simpledebugstick.use", false);
        }
    }

    // HIGH: later than most listeners, the way some protection plugins are.
    @EventHandler(priority = EventPriority.HIGH) public void interact(PlayerInteractEvent event) {
        Block block = event.getClickedBlock();
        if (block == null || block.getZ() != 2) return;
        if (block.getX() == 2) event.setCancelled(true);
        if (block.getX() == -2) event.setUseItemInHand(Event.Result.DENY);
    }

    @EventHandler public void change(EntityChangeBlockEvent event) {
        if (event.getBlock().getZ() == 2 && event.getBlock().getX() == 1) event.setCancelled(true);
    }
}
"""


def prepare(folder, platform, version):
    if platform != "paper":
        return
    harness = sys.modules["__main__"]
    javac = harness.java_binary(harness.java_level(version)).with_name("javac")
    libraries = os.pathsep.join(str(p) for p in (folder / "libraries").rglob("*.jar"))
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp, "smoke", "Guard.java")
        source.parent.mkdir()
        source.write_text(GUARD)
        subprocess.run([javac, "--release", "17", "-proc:none", "-cp", libraries, "-d", tmp, source],
                       check=True)
        with zipfile.ZipFile(folder / "plugins" / "guard.jar", "w") as jar:
            jar.write(Path(tmp, "smoke", "Guard.class"), "smoke/Guard.class")
            jar.writestr("plugin.yml", "name: Guard\nversion: '1'\nmain: smoke.Guard\napi-version: '1.18'\n"
                                       "commands:\n  smithtest: {}\n")


def scenario(ctx):
    paper = ctx.platform == "paper"
    config_file = (ctx.folder / "plugins" / "SimpleDebugStick" / "SimpleDebugStick.json" if paper
                   else ctx.folder / "config" / "SimpleDebugStick.json")
    default = json.loads(config_file.read_text())
    frame_rule = {"id": "end_portal_frame", "properties": {"facing": ["all"]}}
    ctx.check(default["forbidden"]["blocks"] == [frame_rule], "the default forbids turning end portal frames")
    ctx.check("facing" not in default["forbidden"]["properties"], "the default has no dead facing rule")
    ctx.check(default["whitelist"] is False, "the default is a deny-list")

    def join(name):
        bot = ctx.join(name)
        ctx.command(f"gamemode survival {name}")
        ctx.command(f"tp {name} 0.5 -60 0.5 0 0")
        ctx.ticks(10)
        return bot

    def stick(name="Sticker"):
        """A fresh stick: the mod remembers the selected property on the item."""
        ctx.command(f"item replace entity {name} weapon.mainhand with minecraft:air")
        ctx.command(f"item replace entity {name} weapon.mainhand with minecraft:debug_stick")
        ctx.ticks(3)

    def place(block, x=AT[0]):
        ctx.command(f"setblock {x} {AT[1]} {AT[2]} minecraft:air")
        ctx.command(f"setblock {x} {AT[1]} {AT[2]} minecraft:{block}")

    def now(block, x=AT[0]):
        return ctx.test_block(x, AT[1], AT[2], f"minecraft:{block}")

    def punch(x=AT[0], by=None):
        (by or player).dig(x, AT[1], AT[2])
        ctx.ticks(8)  # longer than the punch cooldown

    def click(x=AT[0], by=None):
        (by or player).use_on(x, AT[1], AT[2])
        ctx.ticks(5)

    def use(x=AT[0], by=None):
        punch(x, by)
        click(x, by)

    player = join("Sticker")
    ctx.command("fill -3 -60 2 3 -59 3 minecraft:air")

    # The smithing recipe works (the plugin only has one from 1.20). Paper 26.4 looks recipes
    # given by command up in a registry that plugin recipes are not part of, so the plugin is
    # asked through an actual smithing table.
    if not paper:
        output = "\n".join(ctx.command("recipe give Sticker simple-debug-stick:debug_stick_smithing"))
        ctx.check("Unlocked" in output, f"the smithing recipe exists: {output}")
    elif ctx.key >= (1, 20):
        start = len(ctx.lines)
        ctx.command("smithtest Sticker")
        line = ctx.lines[ctx.wait_for(r"smithing result: ", start=start)]
        ctx.check(line.endswith("DEBUG_STICK"), f"a smithing table makes the stick: {line}")

    # A punch selects a property, a right-click changes its value.
    stick()
    place("oak_log[axis=y]")
    use()
    ctx.check(not now("oak_log[axis=y]"), "a survival player changes a log's axis")

    place("oak_stairs[facing=north,half=bottom]")
    punch()
    punch()
    click()
    ctx.check(now("oak_stairs[facing=north,half=top]"), "the second punch selects the next property")

    # Forbidden by the default config, and facing elsewhere still free.
    stick()
    place("composter[level=0]")
    use()
    ctx.check(now("composter[level=0]"), "a composter's level stays")
    place("end_portal_frame[facing=north,eye=false]")
    use()
    ctx.check(now("end_portal_frame[facing=north,eye=false]"), "an end portal frame is not turned")
    place("carved_pumpkin[facing=north]")
    use()
    ctx.check(not now("carved_pumpkin[facing=north]"), "facing still changes on other blocks")

    # One punch is one selection, also on a block that a punch would break at once.
    if not paper:
        stick()
        ctx.command("setblock 0 -60 3 minecraft:stone")
        place("tripwire_hook[facing=north]")
        use()
        ctx.check(now("tripwire_hook[facing=north,attached=true]"),
                  "a punch on an instantly breakable block selects only once")
        ctx.command("setblock 0 -60 2 minecraft:air")
        ctx.command("setblock 0 -60 3 minecraft:air")

    # Adventure mode: neither a punch nor a right-click does anything.
    stick()
    place("stone_stairs[facing=north,half=bottom]")
    punch()  # selects facing
    ctx.command("gamemode adventure Sticker")
    ctx.ticks(5)
    punch()  # would select half
    click()
    ctx.check(now("stone_stairs[facing=north,half=bottom]"), "an adventure player changes nothing")
    ctx.command("gamemode survival Sticker")
    ctx.ticks(5)
    click()
    ctx.check(now("stone_stairs[half=bottom]") and not now("stone_stairs[facing=north]"),
              "an adventure player's punch does not move the selection")

    # An operator in survival is filtered; in creative they have the vanilla stick.
    ctx.command("op Sticker")
    place("composter[level=0]")
    use()
    ctx.check(now("composter[level=0]"), "a survival operator is filtered")
    ctx.command("gamemode creative Sticker")
    ctx.ticks(5)
    place("composter[level=0]")
    click()
    ctx.check(not now("composter[level=0]"), "a creative operator is not filtered")
    ctx.command("deop Sticker")
    place("composter[level=0]")
    use()
    ctx.check(now("composter[level=0]"), "a creative player who is not an operator is filtered")
    ctx.command("gamemode survival Sticker")
    ctx.ticks(5)

    # Reload: a block tag rule, an allow-list, and back.
    def reload(config):
        config_file.write_text(json.dumps(config))
        start = len(ctx.lines)
        ctx.command("simpledebugstick reload" if paper else "reload")
        ctx.wait_for(r"Loaded .*SimpleDebugStick\.json", start=start)
        ctx.ticks(10)

    tagged = copy.deepcopy(default)
    tagged["forbidden"]["tags"] = [{"id": "logs"}]
    reload(tagged)
    stick()
    place("oak_log[axis=y]")
    use()
    ctx.check(now("oak_log[axis=y]"), "a reloaded block tag rule applies")
    place("carved_pumpkin[facing=north]")
    use()
    ctx.check(not now("carved_pumpkin[facing=north]"), "blocks without the tag stay editable")

    allow = copy.deepcopy(default)
    allow["whitelist"] = True
    allow["allowed"]["tags"] = [{"id": "logs"}]
    reload(allow)
    stick()
    place("oak_log[axis=y]")
    use()
    ctx.check(not now("oak_log[axis=y]"), "an allow-list lets the listed tag through")
    place("carved_pumpkin[facing=north]")
    use()
    ctx.check(now("carved_pumpkin[facing=north]"), "an allow-list denies everything else")
    reload(default)

    if paper:
        plugin_only(ctx, join, stick, place, now, use)

    for bot in ctx.bots:
        ctx.check(bot.kicked is None, f"{bot.name} stayed online ({bot.kicked})")


def plugin_only(ctx, join, stick, place, now, use):
    # Protection plugins: a cancelled click, a denied item use, a vetoed block change.
    stick()
    for x, how in ((2, "a cancelled click"), (-2, "a denied item use"), (1, "a vetoed block change")):
        place("oak_log[axis=y]", x)
        use(x)
        ctx.check(now("oak_log[axis=y]", x), f"{how} is respected")
    place("oak_log[axis=y]")
    use()
    ctx.check(not now("oak_log[axis=y]"), "unprotected blocks stay editable")

    ctx.command("clear Sticker")
    ctx.command("simpledebugstick give Sticker")
    ctx.check(ctx.test("entity @a[name=Sticker,nbt={Inventory:[{id:\"minecraft:debug_stick\"}]}]"),
              "the give command hands out a stick")

    # Without the permission the plugin stays out of the way.
    ctx.command("tp Sticker 10 -60 10")
    other = join("NoPerm")
    stick("NoPerm")
    place("oak_log[axis=y]")
    use(by=other)
    ctx.check(now("oak_log[axis=y]"), "a player without the permission changes nothing")
