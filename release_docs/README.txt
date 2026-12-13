QUAKE 1 SACRILEGE AND OCCULT REMOVAL {VERSION}
==========================================

A mod for Quake (the 2021 rerelease, also called Quake Enhanced) that removes
pentagrams, crosses and images of Jesus from the game and its add-ons, and puts
the Quake logo or a plain version of the same surface in their place.


WHAT IT CHANGES
---------------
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
  icons on Steam show a pentagram (see ACHIEVEMENTS below).

Left as they are: level architecture that happens to be cross- or star-shaped,
human skulls and bones, and the games' invented runes.


GAMES
-----
Quake, Scourge of Armagon, Dissolution of Eternity, Dimension of the Past,
Dimension of the Machine, Dawn of the Machine, Capture the Flag and Quake 64.

Add-ons downloaded from the game's Add-ons menu get the same fixes wherever
they reuse the base game's art. Honey and Terra were also checked by hand:
their own pentagrams, crosses and saint figure are fixed, Terra's four
occult seals are plain glowing shapes instead (a trapezoid, the Quake logo,
a triangle and a square), invulnerability there shows 999, and their
achievements follow the same on/off setting as the main games'.
Other add-ons' own new art and game code are not changed, so picking up
invulnerability there may still show 666.

Tested with the Steam version on Windows. GOG and Epic installs are found
automatically as well, but have not been tested. This is not for the original
1996 release or for source ports.


INSTALL
-------
1. Close Quake.
2. Unzip this folder anywhere, for example to your Desktop.
3. Run "Quake 1 Sacrilege and Occult Removal.exe" and choose 1 (Install).
   Windows may show "Windows protected your PC", because the program is not
   signed: click "More info", then "Run anyway".
4. It finds Quake by itself, builds the mod from your own game files (this
   takes a minute or two) and installs it. Then play as usual.

Run it again after a game update, or after you download a new add-on, so the
mod is rebuilt from the new files.

If Quake is not found, the program asks where it is: give it the "rerelease"
folder inside the game's folder, the one that has id1 and QuakeEX.kpf in it.
(On Steam: right-click Quake > Manage > Browse local files.)


UNINSTALL
---------
Run "Quake 1 Sacrilege and Occult Removal.exe" and choose 2 (Uninstall).
Only the files the mod added are removed; the game is exactly as it was.


ACHIEVEMENTS
------------
Steam achievements are off by default, because some of their icons on Steam
show a pentagram. To turn them on, run the program again and choose 3; choose
3 again to turn them back off. Reinstalling or updating keeps your choice.


HOW IT WORKS
------------
This download contains none of the game's files. The program reads your own
copy of the game and writes one extra file next to each game's pak0.pak
(normally pak1.pak, plus a small pak1.pak.sacrilege-and-occult-removal that
marks it as this mod's). The game's own files are never changed, and Steam's
"Verify integrity of game files" leaves the mod in place.

Everything it changed is listed in "Quake 1 Sacrilege and Occult Removal
log.txt", saved next to the program.


NOTES
-----
* Playing online with people who don't have the mod has not been tested.
* Linux / Steam Deck: there is no .exe for these, but the Python version in
  the "source" folder should work there (untested); see source\README.md.


CREDITS AND LICENSE
-------------------
Quake is by id Software; the 2021 rerelease is by id Software and Nightdive
Studios, with add-ons by Hipnotic Interactive, Rogue Entertainment and
MachineGames, among others. Quake 1 Sacrilege and Occult Removal is an
unofficial fan mod; it is not made, supported or endorsed by id Software,
Bethesda, ZeniMax, Nightdive Studios or MachineGames.

The game-code changes are built on the rerelease's QuakeC source, which id
Software released under the GNU General Public License, version 2. This mod is
released under the same license (LICENSE.txt). Its complete source, including
the changed QuakeC, is in the "source" folder. Game code compiled with FTEQCC.
The program includes Python, NumPy, OpenCV and Pillow; their licenses are in
the "third_party_licenses" folder.
