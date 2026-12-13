# Quake 1 Sacrilege and Occult Removal

A mod for Quake (the 2021 rerelease, also called Quake Enhanced) that removes
pentagrams, crosses and images of Jesus from the game and its add-ons, and puts
the Quake logo or a plain version of the same surface in their place.

**Download:** get `Quake1-Sacrilege-and-Occult-Removal-<version>-windows.zip`
from the [Releases](../../releases) page, unzip it anywhere and run
**Quake 1 Sacrilege and Occult Removal.exe**. The download contains none of
the game's files: the mod is built from your own copy of the game when you
install it.

## What it changes

* Pentagrams, crosses and inverted crosses painted, carved or drawn on walls,
  floors, doors, windows, switches and decorations are removed, or replaced
  with the Quake logo.
* Cross-shaped lights become plain vertical bars.
* Images of Jesus are removed.
* The zombies hung on walls (in every episode and add-on) hang with their
  arms raised straight above their heads instead of spread out in a cross.
  Only that wall-hanging animation changes, in both the classic and the
  enhanced zombie model.
* The "Pentagram of Protection" becomes "Invulnerability": its name and its
  "nearly depleted" message (in all six languages), a red Quad-style pick-up,
  and the HUD shows 999 instead of 666.
* The pentagram rune in Dimension of the Machine and Dawn of the Machine
  becomes a Quake logo (the pick-up and its HUD icon).
* The bull skulls on the big archways become human skulls.
* Steam achievements are off unless you turn them on, because some of their
  icons on Steam show a pentagram (see Achievements below).

Left as they are: level architecture that happens to be cross- or
star-shaped, human skulls and bones, and the games' invented runes.

### Games

Quake, Scourge of Armagon, Dissolution of Eternity, Dimension of the Past,
Dimension of the Machine, Dawn of the Machine, Capture the Flag and Quake 64.

Add-ons downloaded from the game's Add-ons menu get the same fixes wherever
they reuse the base game's art. Honey and Terra were also checked by hand:
their own pentagrams, crosses and saint figure are fixed, Terra's four occult
seals are plain glowing shapes instead (a trapezoid, the Quake logo, a
triangle and a square), invulnerability there shows 999, and their
achievements follow the same on/off setting as the main games'. Other
add-ons' own new art and game code are not changed, so picking up
invulnerability there may still show 666.

Tested with the Steam version on Windows. GOG and Epic installs are found
automatically as well, but have not been tested. This is not for the original
1996 release or for source ports.

## Install

1. Close Quake.
2. Unzip the download anywhere, for example to your Desktop.
3. Run **Quake 1 Sacrilege and Occult Removal.exe** and choose 1 (Install).
   Windows may show "Windows protected your PC", because the program is not
   signed: click "More info", then "Run anyway".
4. It finds Quake by itself, builds the mod from your own game files (this
   takes a minute or two) and installs it. Then play as usual.

Run it again after a game update, or after you download a new add-on, so the
mod is rebuilt from the new files. If Quake is not found, the program asks
where it is: give it the `rerelease` folder inside the game's folder, the one
that has `id1` and `QuakeEX.kpf` in it (on Steam: right-click Quake > Manage >
Browse local files).

**Uninstall:** run Quake 1 Sacrilege and Occult Removal.exe and choose 2
(Uninstall). Only the files the mod added are removed; the game is exactly as
it was.

### Achievements

Steam achievements are off by default, because some of their icons on Steam
show a pentagram. To turn them on, run the program again and choose 3; choose
3 again to turn them back off. Reinstalling or updating keeps your choice.
From the command line: `install --achievements on` (or `off`).

## How it works

The program reads your own copy of the game and writes one extra file next to
each game's `pak0.pak`: normally `pak1.pak`, plus a small
`pak1.pak.sacrilege-and-occult-removal` that marks it as this mod's. The
game's own files are never changed, and Steam's "Verify integrity of game
files" leaves the mod in place. Everything it changed is listed in
`Quake 1 Sacrilege and Occult Removal log.txt`, saved next to the program.

* **Images** (level textures, HUD graphics, model skins) are found by a hash
  of their pixels, listed in `tools/targets.json`, and rebuilt by the recipe
  named there (`tools/art.py`). Everything new is drawn by the program; no
  outside art is used.
* **Game code** (the invulnerability changes and the achievements switch) is
  QuakeC, built on id Software's released source and compiled with FTEQCC.
  Every achievement it grants is behind a switch, `achievements_on`, which is
  off; turning achievements on sets it in the installed `progs.dat`. Quake 64,
  Honey and Terra have no released source, so their compiled code is patched
  instead, and with achievements on their achievement calls are left as
  they were (`tools/patch_q64.py`).
* **Models and level geometry:** the rune pick-up is rebuilt as a Quake logo
  (`tools/rune_model.py`), Terra's seals as plain shapes
  (`tools/seal_model.py`), and the wall-hung zombies' arms are turned to
  point straight up in their hanging frames (`tools/zombie_model.py`).

## Repository layout

```
tools/                      the program (Python 3.10 or newer)
  mod_installer.py            the installer: finds the game, builds, installs
  build.py                    builds a pak per game from the player's own files
  art.py, targets.json        every replaced image and the recipe to rebuild it
  rune_model.py               the Quake-logo rune pick-up (Machine add-ons)
  seal_model.py               Terra's seals, rebuilt as plain shapes
  zombie_model.py             the wall-hung zombies, arms raised
  patch_q64.py                game code with no source (Quake 64, Honey, Terra)
  games.py, pak.py, quakefmt.py, progsinfo.py
                              finding the game, reading its files
  progs/                      the compiled game code, built from src/
  expected.json               what a build of the tested game version changes,
                              so the installer can warn after a game update
  compile_progs.py            compiles src/ with FTEQCC
  apply_qc.py, achievement_switch.py
                              the scripts that made the QuakeC changes
                              (invulnerability; achievements behind a switch)
  make_release.py             makes the release
src/
  quakec_source.zip           the six QuakeC codebases with this mod's
                              changes, complete (quakec, quakec_hipnotic,
                              quakec_rogue, quakec_mg1, quakec_mg3, quakec_ctf)
  quakec_changes.diff         every change against id Software's release
  invuln.qc                   the invulnerability code the codebases share
release_docs/README.txt       the read-me that goes into the Windows download
```

## Running from source (Windows, Linux, Steam Deck)

```
python -m pip install numpy pillow opencv-python-headless
python tools/mod_installer.py                    (menu)
python tools/mod_installer.py install --game-dir "PATH/TO/Quake/rerelease"
python tools/mod_installer.py install --achievements on
python tools/mod_installer.py uninstall
```

On Linux the add-ons folder is looked for inside the game's Proton prefix;
use `--user-dir` to give it if needed. (Linux has not been tested.)

## Rebuilding the game code

Get FTEQCC from <https://www.fteqcc.org>, then

```
python tools/compile_progs.py tools/progs --fteqcc PATH/TO/fteqcc64.exe
```

The codebases are compiled from `src/quakec_source.zip`. To change them,
unzip it into `src/`: folders there are used in place of the zip. FTEQCC
writes the compile date into some progs.dat files; apart from that the result
is identical to the release's.

## Making a release

```
python -m pip install pyinstaller
python tools/make_release.py
```

This writes `release/github/` (the files of this repository),
`Quake1-Sacrilege-and-Occult-Removal-<version>-windows.zip` and
`Quake1-Sacrilege-and-Occult-Removal-<version>-source.zip` in `release/`.
Nothing is uploaded anywhere. Every file is checked for game data and for
anything identifying the person making the release (user name, computer name,
folder names, Windows and git account names); more strings to refuse can be
listed in the `PRIVATE_STRINGS` environment variable, separated by `;`.

## Credits and license

Quake is by id Software; the 2021 rerelease is by id Software and Nightdive
Studios, with add-ons by Hipnotic Interactive, Rogue Entertainment and
MachineGames, among others. Quake 1 Sacrilege and Occult Removal is an
unofficial fan mod; it is not made, supported or endorsed by id Software,
Bethesda, ZeniMax, Nightdive Studios or MachineGames.

The game-code changes are built on the rerelease's QuakeC source, which id
Software released under the GNU General Public License
(<https://github.com/id-Software/quake-rerelease-qc>). Quake 1 Sacrilege and
Occult Removal is released under the GNU General Public License, version 2:
see [LICENSE](LICENSE). The Windows program includes Python, NumPy, OpenCV
and Pillow; their licenses are in its `third_party_licenses` folder.
