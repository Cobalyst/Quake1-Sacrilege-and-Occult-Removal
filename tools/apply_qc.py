"""Apply the invulnerability changes to a QuakeC codebase (idempotence: run
on a fresh copy of the upstream source). usage: apply_qc.py DIR"""
import re, shutil, sys, os

D = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
fails = []

def sub(fn, pattern, repl, count=1):
    p = os.path.join(D, fn)
    raw = open(p, 'rb').read().decode('latin-1')
    nl = '\r\n' if '\r\n' in raw else '\n'
    text = raw.replace('\r\n', '\n')
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n != count:
        fails.append(f'{fn}: {n} matches for {pattern!r}')
        return
    open(p, 'wb').write(new.replace('\n', nl).encode('latin-1'))

# shared helpers
src = open(os.path.join(HERE, '..', 'src', 'invuln.qc'), 'rb').read()
open(os.path.join(D, 'invuln.qc'), 'wb').write(src)
sub('progs.src', r'^(defs\.qc[^\n]*\n)', r'\1invuln.qc\n')

# damage: armor is not used up while invulnerable
sub('combat.qc', r'^(\s*)save = ceil\(targ\.armortype\*damage\);',
    r'\1if (targ.invincible_finished >= time)\n\1\tsave = 0;\n\1else\n\1\tsave = ceil(targ.armortype*damage);')

# real armor back before any of the player's own logic; display after it
sub('client.qc', r'^(void\(\) PlayerPreThink =\n\{\n)', r'\1\tInvulnDisplayOff (self);\n\n')
sub('client.qc', r'^(void\(\) SetChangeParms =\n\{\n)', r'\1\tInvulnDisplayOff (self);\n\n')
sub('client.qc', r'^(\tCheckPowerups ?\(\);\n)(\};)', r'\1\tInvulnDisplayOn (self);\n\2')
sub('client.qc', r'^(void\(\) PutClientInServer =\n\{\n\s*local\s+entity\s+spot;\n)', r'\1\n\tself.invuln_display = FALSE;\n')
sub('client.qc', r'^(\s*)self\.items = self\.items - IT_INVULNERABILITY;',
    r'\1self.items = self.items - (self.items & IT_INVULNERABILITY);\n\1InvulnDisplayOff (self);')
sub('player.qc', r"^(\s*)(self\.invisible_finished = 0;\s*// don't die as eyes)", r'\1\2\n\1InvulnDisplayOff (self);')

# pickup: never give the engine flag (it draws 666 and a pentagram)
sub('items.qc', r'^(\s*)(other\.invincible_time = 1;)',
    r'\1// never give the engine flag: it draws 666 and a pentagram on the HUD\n\1other.items = other.items - (other.items & IT_INVULNERABILITY);\n\1\2')

# armor pickups compare against the real armor
sub('items.qc', r'^(\s*)(if \(other\.armortype\*other\.armorvalue >= type\*value\))',
    r'\1InvulnDisplayOff (other);\n\n\1\2')
if os.path.exists(os.path.join(D, 'horde.qc')):
    sub('horde.qc', r'^(\s*)(if \(other\.armortype\*other\.armorvalue >= type\*value\))',
        r'\1InvulnDisplayOff (other);\n\n\1\2')
if os.path.exists(os.path.join(D, 'mg3_items.qc')):
    sub('mg3_items.qc', r'^(\s*)(if \(other\.armorvalue >= 200\))', r'\1InvulnDisplayOff (other);\n\n\1\2')

print('\n'.join(fails) if fails else 'ok', D)

# achievements behind a switch: off unless the player turns them on
import subprocess
subprocess.run([sys.executable, os.path.join(HERE, "achievement_switch.py"), D], check=True)
