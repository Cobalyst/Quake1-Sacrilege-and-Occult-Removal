/*
==============================================================================

INVULNERABILITY (Quake 1 Sacrilege and Occult Removal)

The engine shows 666 in the armor counter, a pentagram icon and a red screen
tint whenever IT_INVULNERABILITY is in a player's items. To avoid all of
that, the powerup never sets IT_INVULNERABILITY; invincible_finished alone
makes the player invulnerable.

To show 999 instead, armorvalue holds 999 only between the end of
PlayerPostThink and the start of the next PlayerPreThink, which is when the
engine sends stats to the client. The real armor is kept in
invuln_real_armor. Anything that needs the real value while the display may
be on calls InvulnDisplayOff first.

==============================================================================
*/

float INVULN_DISPLAY_ARMOR = 999;

.float invuln_display;		// TRUE while armorvalue holds the display value
.float invuln_real_armor;	// the player's real armor while it does

void(entity p) InvulnDisplayOff =
{
	if (!p.invuln_display)
		return;

	p.armorvalue = p.invuln_real_armor;
	p.invuln_display = FALSE;
};

void(entity p) InvulnDisplayOn =
{
	if (p.invuln_display)
		return;

	if (p.invincible_finished <= time)
		return;

	p.invuln_real_armor = p.armorvalue;
	p.armorvalue = INVULN_DISPLAY_ARMOR;
	p.invuln_display = TRUE;
};

/*
==============================================================================

STEAM ACHIEVEMENTS (Quake 1 Sacrilege and Occult Removal)

Every achievement the game code grants is behind "if (achievements_on)". It is
0, so achievements are off: some of their Steam icons show a pentagram. When
the player turns achievements on, the installer sets it to 1 in the installed
progs.dat. nosave: a saved game never brings back an old setting.

==============================================================================
*/

nosave float achievements_on;
