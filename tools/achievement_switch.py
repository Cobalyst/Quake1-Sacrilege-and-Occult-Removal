"""Put every Steam achievement in a QuakeC codebase behind a switch.

Achievements are granted only by QuakeC sending
    WriteByte (MSG_x, SVC_ACHIEVEMENT); WriteString (MSG_x, "ACH_...");
Both calls of each such pair get "if (achievements_on)" in front of them.
achievements_on (declared in invuln.qc) is 0, so achievements are off by
default: some of their Steam icons show a pentagram. When the player turns
them on, the installer sets it to 1 in the installed progs.dat.

usage: DIR [DIR...]      (safe to run again: guarded pairs are left alone)
"""
import glob, os, re, sys

GUARD = 'if (achievements_on) '
NOTE = ' // only when turned on (Quake 1 Sacrilege and Occult Removal)'
PAIR = re.compile(r'(?<!' + re.escape(GUARD) + r')'
                  r'(WriteByte\s*\(\s*(MSG_\w+)\s*,\s*SVC_ACHIEVEMENT\s*\)\s*;)'
                  r'(\s*)(WriteString\s*\(\s*\2\s*,[^;]*\)\s*;)')


def guard(m):
    between = m.group(3)
    note = NOTE if '\n' in between else ''      # a pair on one line gets no comment
    return f'{GUARD}{m.group(1)}{note}{between}{GUARD}{m.group(4)}'


def main(dirs):
    for d in dirs:
        total = 0
        for p in sorted(glob.glob(os.path.join(d, '**', '*.qc'), recursive=True)):
            raw = open(p, 'rb').read().decode('latin-1')
            new, n = PAIR.subn(guard, raw)
            if n:
                open(p, 'wb').write(new.encode('latin-1'))
                total += n
            left = [l for l in new.splitlines()
                    if 'SVC_ACHIEVEMENT' in l and GUARD.strip() not in l and 'float' not in l]
            if left:
                raise SystemExit(f'{p}: unhandled achievement code: {left}')
        print(f'{d}: {total} achievement triggers put behind the switch')


if __name__ == '__main__':
    main(sys.argv[1:])
