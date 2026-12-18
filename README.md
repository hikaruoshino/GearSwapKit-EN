# GearSwapKit

Build a working GearSwap job file for FFXI **without writing a single line of Lua.**

Put your gear on in game, run `//gs export`, tell the kit which situation that gear is for, and it writes the job Lua for you.

After about six months of planning, testing, and plenty of trial and error, GearSwapKit is finally out as a full release: a toolkit that lets anyone put together a GearSwap setup with ease.

> The app runs in English or Japanese (pick one the first time you launch it; switch any time from **Language / 言語** at the top). In English it writes Lua for the **English client**.

![GearSwapKit main window: a Paladin idle set](images/main.jpg)

![Language picker on first launch](images/language.jpg)

---

## Before you start

- **Third-party tools are against the FFXI Terms of Service.** That includes Windower and GearSwap. Using them can get your account actioned, and the author takes no responsibility for that. **Use at your own risk.**
- The kit **never touches the game**: no input, no memory reads or writes. All it reads is the `//gs export` files you create yourself and Windower's `res` folder (to look up names). All it writes is one job Lua and a save file for your work.
- The kit **doesn't optimize gear.** It won't tell you which piece is best. It takes the gear you were wearing and puts it in the set you picked.
- The Lua it makes is a **starting point**. Read it, try it, and tweak it as you learn.

## Download

Grab `GearSwapKit.exe` from [Releases](../../releases) and double-click it. Nothing to install.

You can also run it from source with Python 3 (with tkinter): `python app.py`.

## Quick start

1. **Equip the gear** for one situation in game (say, your idle set).
2. Type `//gs export`. GearSwap writes a file to `Windower4/addons/gearswap/data/export/`. Repeat for each situation (idle, engaged, precast…). You can **rename the exported files**, even to Japanese names (for example `待機セット.lua`): the kit reads the contents, not the file name.
3. Start the kit and pick your **job** and your **GearSwap data folder** (`…/Windower4/addons/gearswap/data`). The kit remembers the folder.
4. Pick a set from the list on the left. The right side explains what it's for.
5. Click **Assign export…** and choose the export file for that set.
   - If you edited the export by hand and some lines can't be read (a doubled `=`, a missing quote or `}`, a misspelled slot name…), the kit tells you which ones, e.g. "Line 12: …" (since 1.2.5). Everything it could read is still assigned.
6. **Preview Lua** shows what you'll get. **Make Lua** writes `data/<JOB>.lua` (if the file already exists, a backup is saved next to it first).
7. In game, `//gs reload`. Remember to reload every time you remake the Lua.

For gear searches (job ability gear, weapon cycles, ammo), also run `//gs export all` once so the kit can see what you own.

## What it does

- **Pick sets from a list**: idle, engaged, precast (Fast Cast), weapon skills, midcast by magic skill and spell family (Cure, Regen, Refresh, Drain, Helix...), each with a short explanation.
- **Weapon skills sorted for you**: magical, critical-hit (Evisceration, Vorpal Blade, Blade: Jin...), and ranged weapon skills each go to their own set, and per-WS sets are built on top of the right one.
- **Modes**: make the set and the mode shows up. `IdleMode` (DT, Evasion, Refresh), `OffenseMode` (Acc, SubtleBlow, plus Parry on DNC and Enn on RDM), `HybridMode` (DT, Evasion), `CastingMode` (MB and Acc on BLM/RDM/SCH/GEO), `RangedMode` (Acc, plus Critical on RNG/COR). Evasion (since 1.3.0) shows up only when you've made that set.
- **Treasure Hunter**: `//gs c toggle TreasureHunter` layers your TH gear over engaged gear until you turn it off.
- **Dual wield by subjob**: `sets.engaged.dual11` goes on automatically when you're /NIN, `dual21` when you're /DNC.
- **Waking up from sleep**: put slip gear in `sets.Sleep` and it goes on the moment you're slept; the HP drain wakes you, and your weapons and gear come back afterward. Gear that works: Frenzy Sallet, Berserker's Torque, Vim Torque (+1), Sacrifice Torque, and stage-one and stage-two prime weapons (the same weapon at stage three or higher doesn't have the drain).
- **Doom**: `sets.midcast.IncreasedCursna` goes on when someone casts Cursna on you, when you use Holy Water, and stays layered over idle and engaged gear while you're Doomed. You still use the Holy Water yourself.
- **More spell families**: Curaga, Cursna, Protect, Shell, bar-status spells, Absorb, Storms; enhancing spells on others (SCH/RDM/WHM); enfeebles split into INT-based and MND-based (RDM/WHM).
- **Impact** (since 1.3.1): its own precast and midcast sets (`sets.precast.FC['Impact']`, `sets.midcast['Impact']`) on WHM/BLM/RDM/DRK/SMN/SCH/GEO. **Put Twilight Cloak (or Crepuscular Cloak) in the body slot of both and leave the head slot empty**: you can't cast Impact without the cloak, and it covers your head too, so the sets take your hat off. They aren't built on top of your regular Fast Cast set or your Elemental Magic sets (MB and Acc included), so fill in every slot you want. Buff gear (SCH stratagems, etc.) isn't layered on either.
- **Add per skill**: give a specific weapon skill, job ability, spell or pet move its own gear by picking it from a dropdown. No typos, no silent failures. Weapon skills are filtered by what your job can use, including mythic and ergon WS.
- **Job ability gear, found for you**: the kit knows every relic and empyrean piece that enhances a job ability, across all 22 jobs and every upgrade stage, and finds the ones you own. It also knows *when* each piece needs to be on: just when you use the ability, the whole time the buff is up, or while you cast under it.
- **Weapon cycle**: `//gs c cycle MainWeapons` (and `SubWeapons` / `RangeWeapons`) swaps through weapons in the order you picked them.
- **Lockstyle**: set a lockstyle number and it's applied after the file loads.
- **Fast Cast math**: adds up the Fast Cast on your precast set and warns you when you're wasting slots past the 80% cap (counting the Red Mage trait and /RDM).
- **Your work is saved**: the kit saves when you close it and reopens your last session next time. Since 1.2.3, your work, the settings and the Lua are written to a temporary file first and then swapped in, so a crash mid-save never leaves you with an empty file.

Picking a weapon skill for its own set:

![Add per skill: weapon skill dropdown](images/ws_dropdown.jpg)

Job ability gear the kit found in a Paladin's inventory:

![Job ability gear picker](images/job_ability_gear.jpg)

Choosing weapons for the cycle, in the order you want them:

![Weapon cycle picker (Summoner)](images/weapon_cycle.jpg)

### Checking Fast Cast

[Loquacious Earring](https://wiki.ffo.jp/html/2367.html) counts as an estimated 2%. [Fi Follet Cape +1](https://wiki.ffo.jp/html/33912.html) contributes only its augment. An explicit Fast Cast value counts once. With only a rank, the supported values are 1% at rank 1, 5% at ranks 5 and 6, and 10% at rank 15.

`//gs export` can omit Rare gear augments. Missing or conflicting cape values are flagged and excluded from the subtotal. Check the actual augment in game, enter the corrected **total** in **Fast Cast in this set (%)**, and save your work. For example, enter 52 if the subtotal is 42% and excludes your rank 15 cape. Enter a whole number from -10 to 999. Entering 52% saves 52. Recalculating the same gear or reopening your work preserves the manual total. To return to automatic calculation, clear the field and click **Calculate from gear**. Changing or removing gear resets the correction. Leave the gear's augment strings unchanged.

Only slots written to the normal precast set count toward the total. Weapons excluded from output or managed by weapon cycling are omitted. Paladin ammo still counts. To include Fast Cast from a weapon you keep equipped, check the actual gear and enter the total manually.

Paladin’s 3-stage swap uses one Fast Cast total for all spells. If **Precast (Cure)** changes the gear worn at the start of casting, the normal calculation alone cannot confirm that total. Enter a verified common total or match the precast gear and recalculate. Changing only landing gear preserves your correction.

Older work files do not distinguish manual corrections from calculated values. The saved total stays visible but unconfirmed. Click **Calculate from gear** to update it, or verify and re-enter the previous total to keep your correction.

The initial 0 is unconfirmed. A zero you enter or calculate from gear is valid. For variable bonuses such as Tanmogayi’s, check the current bonus and enter the total.

Missing item descriptions or a failed calculation can leave the total unconfirmed, even after saving and reopening. For Paladin's 3-stage swaps, recalculate successfully or enter the verified total before generating Lua.

## Job-specific features

All of these are opt-in (a checkbox or a mode), so they stay out of your way if you don't want them.

**Paladin**
- Enmity, max-enmity, spell interruption and Cure sets. Abilities with no set of their own use your enmity gear.
- **3-stage swap**: Fast Cast at precast, spell interruption while casting, then your Cure or enmity gear right before the spell lands. Timed from your Fast Cast; adjust with `//gs c landadjust 0.4`.
- Magic-defense and status-resist sets you toggle with `//gs c toggle Magical` / `StatusResist`, including the sword and shield; turning them off puts your chosen weapons back.
- Phalanx with Phalanx+ weapons (1.2.1; Phalanx II since 1.2.2): the Phalanx and Phalanx II spell sets and the Phalanx-received set keep the sword and shield from your export. Your weapons from before go back on when the spell lands, or when you finish casting it yourself. If you'd rather not lose TP, drop the weapons from the export or the Lua.

**Puppetmaster**
- Automaton tank and automaton Store TP modes for idle and engaged.
- Automaton WS and enmity (Strobe / Flashbulb) gear, **pre-equipped** before the move fires (at 930 TP, or 2 seconds before Strobe/Flashbulb is ready), since the automaton fires instantly at 1000 TP. Swaps to Xiucoatl for the WS unless you're holding Kenkonken. This is an opt-in checkbox (off by default); in game, `//gs c toggle PetAutoGear` turns it off for a while.
- Maneuvers swap to Kenkonken and put your weapon back afterward (or keep it with `//gs c toggle KeepManeuverWeapon` to save TP).

**Summoner**
- Blood Pact delay, Summoning Magic skill, and physical / magical / buff / debuff Blood Pact sets. The kit knows which pact is which.

**Beastmaster**
- Pet moves split into physical (accuracy, TP bonus) and magical/debuff (magic accuracy).

**Corsair / Ranger / Samurai**
- Snapshot (`sets.precast.RA`) and ranged attack sets: Store TP (`sets.RA_STP`) and accuracy (`sets.RA_ACC`, via `RangedMode`). Samurai gets these plus a ranged physical WS set for bows.

**Corsair**
- Phantom Roll (`sets.CorsairRoll`); per-roll gear is built on top of it.
- Quick Draw in three flavors: Store TP (`sets.RA_QDSTP`), damage (`sets.RA_QDDPS`), and magic accuracy (`sets.RA_QDACC`). Make the first two and `//gs c cycle QuickDrawMode` switches between them. Light Shot and Dark Shot always use the accuracy set.

**Ranger and Corsair ranged midcast**

1. Assign Snapshot, normal ranged gear, idle and engaged gear. Include every slot you want restored after a shot or interruption.
2. On RNG, assign **Ranged midcast (Double Shot active)** (`sets.RA_DoubleShot`). On COR, use **Ranged midcast (Triple Shot active)** (`sets.RA_TripleShot`). Assign only the slots you want to change.
3. Generate and reload the Lua. Each normal shot starts in Snapshot gear. At midcast, the kit checks the current buff and layers the special slots over your selected ranged set. This works even if the buff was active at reload. Mote-Include restores idle or engaged gear after the action.

The new slots take precedence over existing Double Shot enhancement gear. Leave the new set empty to keep your current behavior. Use **Add per skill** → **Job ability** for activation gear. The new set does not apply to weapon skills or Quick Draw.

**Corsair / Ranger ammo**
- **Ammo by role**: physical bullets for shooting and physical WS, magic bullets for Leaden Salute and friends, a Quick Draw bullet, and special bullets for chosen WS. Special and Quick Draw bullets are swapped back out afterward so you never shoot them by accident.
- Separate WS sets for melee, ranged, magical and ranged-magical weapon skills.

**Bard (1.4.0)**
- Put Fast Cast gear in song precast and duration gear in the common beneficial-song set (`SongEffect`). At midcast, family gear overrides common gear, then the individual song overrides matching slots. Gjallarhorn is the default instrument for ordinary beneficial songs. Set the ranged slot in `SongEffect` to choose another instrument.
- Use **Choose dummy songs** to select the songs that open extra slots. Put your instrument, such as Daurdabla or Terpander, in the dummy-song set. An empty ranged slot defaults to Daurdabla. Once the slots are open, overwrite the dummy songs with the songs you want to keep.
- Configuring a common set, a dummy-song set or a dummy song enables instrument changes for ordinary beneficial songs at midcast. Song instruments still change with weapon export turned off. If you use ranged weapon cycling, the selected ranged weapon returns after casting.
- If you added Honor March or Aria of Passion as a spell in 1.3.1, open the saved project and regenerate the Bard Lua. Configuring only those songs preserves instrument choices for other songs. For an ordinary beneficial song, an exported instrument in its individual or family set takes precedence over the common instrument.
- Dummy songs use only the dummy-song set for midcast armor. Adjust its duration gear so you can overwrite the dummy songs with the songs you want to keep.
- Without ranged weapon cycling, the kit restores the instrument you wore before casting by name. If you own two identically named instruments with different augments, it cannot distinguish the original copy. Remove incompatible ammunition before exporting a song set.
- Honor March uses Marsyas and Aria of Passion uses Loughnashade from precast through midcast. Assign Honor-specific armor to its individual set to override matching March slots. Hostile songs retain their own gear and instrument.
- While casting a beneficial song whose instrument the kit manages, entering another song cancels the new request so the first song keeps its midcast gear. This applies to repeats, other beneficial songs and hostile songs. Starting with a hostile song does not trigger this protection. Other spells and abilities pass through and can change your gear. If you configured only the instrument-specific songs, protection starts only when you cast Honor March or Aria of Passion.
- The kit displays “Already singing. The additional song request was canceled.” at most once per cast. Even if you start a new cast, it suppresses further notices for three seconds after the previous cancellation notice. These limits apply only to the kit’s cancellation notice.
- Even when the notice is suppressed, a canceled song is not queued. Enter it again after the first song finishes or is interrupted. If the server response is delayed or lost, you may need to wait for the response or for GearSwap’s record of the cast to expire. Song midcast swaps and duration gear have been confirmed working without errors in 1.4.0 on the Japanese client (the re-entry cancellation guard and its chat notice have been tested in simulation and remain unverified in game).

**Blue Mage**
- Blue magic split into physical, magical, buff, healing and debuff (magic accuracy) sets. The kit ships with the spell list (`blu_spells.json`), so it works on the English client too.

**Summoner**
- Idle gear while Avatar's Favor is up (`sets.idle.Avatar.Favor`).

**Paladin / Rune Fencer**
- Low-HP gear layered on at 30% HP or less (`sets.LowHp`), and a knockback guard toggled with `//gs c toggle KnockBack`.

**Geomancer**
- Use `sets.idle.Luopan` for idle gear while a luopan is out.
- For gear worn when you **activate Entrust**, choose **Add per skill** → **Job ability** → **Entrust**. Leave it unassigned if you don't need an ability swap. Putting Gada in **Indi spell under Entrust** alone won't equip it when you activate the ability.

For example, to cast with Idris normally and use Gada for Indi spells under Entrust, put your usual weapon in **Idle** and the weapon you want in combat in **Engaged (normal)**. Leave **Weapon cycle (main)** empty and turn on **Include weapons (main / sub / range / ammo) in sets**. A weapon cycle keeps its slot out of the generated sets. Changing weapons resets TP.

Even if you cast Stone between Entrust and an Indi spell, the Indi cast follows this order while Entrust is active.

1. Start casting in **Precast (Fast Cast)** gear.
2. At midcast, GearSwap checks for Entrust before the server reports the result. It applies **Midcast (Geomancy)** with Idris, then any gear for that specific spell from **Add per skill** → **Spell**, then **Indi spell under Entrust** (`sets.midcast.Entrust`) with Gada. Each set overrides only the slots it lists.
3. When the cast finishes or is interrupted, GearSwap returns to your current idle or engaged set.

Ordinary Indi casts and Geo spells keep their usual gear selection. If Sleep or Doom temporarily changes a weapon, GearSwap restores it when the effect wears off. If both effects need the same slot, the remaining effect still takes priority.

Set the weapon you want to return to in every idle and combat set you use, including DT and Acc. If Sleep interrupts a cast on an English client, GearSwap may miss the interruption. A set with no weapon specified can then leave the Indi weapon equipped. GearSwapKit checks weapon names and cannot distinguish augments on two copies of the same weapon.

**Upgrading to 1.5.2** — Back up your manual edits first, including `GEO_gear.lua` if you keep sets in a separate file. Use **Make Lua** to regenerate `GEO.lua`. If you use a split file, check the sets in that file too. They still take precedence over the generated sets.

**Dancer**
- Waltz, Samba, Jig, Step and Flourish I sets.

**Scholar**
- **Hachirin-no-Obi or Orpheus's Sash**, whichever is better for the weather (storms included), day, and distance to the target.
- Immanence gear always wins while Immanence is up.
- Stormsurge feet when casting storms.

## Keeping your gear sets in a separate file (JOB_gear.lua)

Since 1.2.1, the Lua the kit makes has the gear-swap logic ("SYSTEM") at the top and the gear sets (`init_gear_sets`) at the very bottom, between `-- ======== GEAR SETS BEGIN ========` and `-- ======== GEAR SETS END ========`.

If you want to maintain the gear sets yourself, create `data/<character name>/<JOB>_gear.lua` and paste everything between those two marks into it. It works as is, and GearSwap will use the sets from that file (the same mechanism described below). Leave the system part in `<JOB>.lua`.

From then on, edit your sets in `<JOB>_gear.lua`. While that file exists, gear changes you make in the kit won't apply, even if you regenerate the Lua; the kit is still useful for updating the system part. You'll get a warning about the file when you make the Lua, and it's fine to go ahead.

## If GearSwap ignores your sets

GearSwap loads extra files after your job Lua and they can override it: `user-globals.lua`, `<Name>-globals.lua`, and `<JOB>_gear.lua` / `<Name>_<JOB>_gear.lua`. If any of those define `init_gear_sets`, the kit's sets won't be used. **Make Lua** warns you when it finds one. New GearSwap users usually don't have these.

## Changelog

### 1.5.2

- GEO now keeps Entrust activation gear separate from **Indi spell under Entrust**. Activating Entrust alone no longer equips the Indi set. The midcast swap still works after an intervening spell such as Stone.
- Indi casts under Entrust now use Fast Cast at precast, then Geomancy, per-spell and Entrust gear in that order at midcast. Only the specified slots change. Idle or engaged gear returns afterward. Normal Indi casts and Geo spells keep their usual behavior.
- Fixed GEO weapon recovery after Sleep and Doom. Back up any hand-edited files and regenerate `GEO.lua` to apply these changes. See the **Geomancer** section for weapon settings and split files.
- Tested in a simulated GearSwap environment. These GEO changes have not been tested in FFXI on either client.

### 1.5.1

- Gear totals over 100% are preserved when calculated, entered by hand, saved and reopened. Enter a whole number from -10 to 999. PLD's three-stage swap keeps the full total in Lua and caps Fast Cast at 80% only for timing.
- PLD's three-stage swap now ignores pending commands from interrupted spells and from before `//gs reload`. Regenerate your PLD Lua file to apply the fix.
- On each cast, PLD adds the current /RDM trait (0% below level 15, 10% at 15, 15% at 35 and 20% at 55). If the subjob ID, required /RDM level or cast time is unavailable, a chat message explains why the three-stage swap was skipped.
- Fast Cast now excludes automaton and other non-wearer effects, checks ear placement and counts penalties. Conditional bonuses and ambiguous item versions are flagged. Only confirmed values count toward the subtotal.
- Use **Calculate from gear** to refresh older automatic totals. Manual totals are preserved. These changes have not been tested in game.

### 1.5.0
- Added ranged midcast sets for active Double Shot and Triple Shot.
- Updated Fast Cast calculations for Loquacious Earring and Fi Follet Cape +1. These changes have passed simulated tests. In-game verification is pending.

## Status

- Tested in game on the **Japanese client** (Summoner, Paladin, Puppetmaster, Corsair, Ranger, Scholar, Red Mage, Blue Mage, Bard (1.4.0 song midcast and duration) and more), including the Evasion sets (since 1.3.0: assigning them in the window, generating the Lua, and switching with IdleMode / HybridMode).
- **Not yet tested on the English client.** The English output follows the same logic with English names. If something doesn't swap, please open an issue with your job, what you did, and what you saw. Reports are very welcome.
- Beastmaster pet move sorting is tested only in a simulated GearSwap.

## Thanks

- Byrth (GearSwap), Motenten (Mote-Include) and the Windower team.
- Data on job ability gear, Blood Pacts, pet moves, and weather and day bonuses comes from the Japanese FFXI wiki (wiki.ffo.jp).
- Part of the job ability gear timing was cross-checked against greeds' GearSwap data. No code was used.
- The idea of building GearSwap without writing Lua was inspired by Masin-M's GearSwap tools (invdump, GearSwap Generator, GearSwap Optimizer). GearSwapKit is a separate tool written from scratch.

## License

MIT (see `LICENSE`).

## Feedback

Bug reports and "does it work on my job?" reports go in [Issues](../../issues).

Missing a set you'd like? Say, a Thief set for a particular situation — open an issue and describe it, and I'll look at adding it to the kit.
