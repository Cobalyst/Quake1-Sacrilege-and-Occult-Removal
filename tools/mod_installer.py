"""Quake 1 Sacrilege and Occult Removal - installs the mod into Quake (the 2021 rerelease).

Run it with no arguments (or double-click the .exe) for a menu, or:
    mod_installer.py install      build the mod from your game files and install it
    mod_installer.py uninstall    remove it
    mod_installer.py status       show where it is installed
options:
    --game-dir DIR     the Quake "rerelease" folder (the one with id1 in it)
    --user-dir DIR     the add-ons folder (Saved Games/Nightdive Studios/Quake)
    --yes              never wait for Enter
    --achievements on|off
                       Steam achievements (off unless turned on: some of their
                       icons show a pentagram; the choice is kept on updates)
    --build-only DIR   only build the paks into DIR (for testing)

The game's own files are never changed.  For each game this reads the game's
paks and writes one more pak beside them (normally pak1.pak) holding just the
changed files, plus pakN.pak.sacrilege-and-occult-removal to mark it as
this mod's.
"""
import json, os, shutil, subprocess, sys, tempfile, time, traceback

VERSION = '1.0.0'
NAME = 'Quake 1 Sacrilege and Occult Removal'

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else HERE

import games
from games import MARK, title


class Log:
    def __init__(self):
        self.lines = []
        self.keep = False       # only installs, uninstalls and errors replace the saved log

    def __call__(self, *a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True)
        self.lines.append(s)

    def quiet(self, s):
        self.lines.append(s)

    def save(self):
        text = '\n'.join(self.lines) + '\n'
        for d in (APP_DIR, tempfile.gettempdir()):
            p = os.path.join(d, f'{NAME} log.txt')
            try:
                with open(p, 'w', encoding='utf-8') as f:
                    f.write(text)
                return p
            except OSError:
                pass
        return None


say = Log()


# ---------------------------------------------------------------- checks

def running_quake():
    """Names of running Quake (KEX engine) processes."""
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                                 errors='replace', creationflags=0x08000000).stdout
            rows = [[c.strip('"') for c in line.split('","')] for line in out.splitlines()]
            procs = [(r[0], r[1]) for r in rows if len(r) > 1]
        else:
            out = subprocess.run(['ps', '-eo', 'pid=,comm='], capture_output=True, text=True, errors='replace').stdout
            procs = [(l.split(None, 1)[1], l.split(None, 1)[0]) for l in out.splitlines() if len(l.split(None, 1)) == 2]
    except OSError:
        return []
    found = set()
    for name, pid in procs:
        low = name.lower()
        if pid.strip() == str(os.getpid()) or 'sacrilege' in low:
            continue
        if low.startswith(('quake_x64', 'quakeex')) or low == 'quake.exe' or 'kex' in low:
            found.add(name)
    return sorted(found)


def wait_for_quake_closed(interactive):
    while True:
        procs = running_quake()
        if not procs:
            return True
        say(f'\nQuake is running ({", ".join(procs)}). Please close it first.')
        if not interactive:
            return False
        if input('Press Enter when Quake is closed (or type Q to quit): ').strip().lower() == 'q':
            return False


# ---------------------------------------------------------------- install / remove

def our_paks(d):
    """[(pak path, marker path)] of this mod's paks in folder d."""
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for f in names:
        if f.lower().endswith('.pak' + MARK):
            out.append((os.path.join(d, f[:-len(MARK)]), os.path.join(d, f)))
    return out


def remove_ours(d):
    gone = []
    for pak, mark in our_paks(d):
        if os.path.exists(pak):
            os.remove(pak)
            gone.append(pak)
        os.remove(mark)
    return gone


def first_free(d):
    n = 0
    while os.path.exists(os.path.join(d, f'pak{n}.pak')):
        n += 1
    return os.path.join(d, f'pak{n}.pak')


def game_folders():
    """Every folder in the game's roots (for uninstall: catches add-ons we no longer see)."""
    out = []
    for root in games.roots():
        for n in sorted(os.listdir(root)):
            if os.path.isdir(os.path.join(root, n)):
                out.append(os.path.join(root, n))
    return out


def install(built, achievements):
    done = []
    for game, src in built.items():
        d = games.game_dir(game)
        remove_ours(d)
        dest = first_free(d)
        with open(dest + MARK, 'w', encoding='utf-8') as f:        # marker first: a pak is never left unmarked
            f.write(f'installed by {NAME} {VERSION}\nachievements: {"on" if achievements else "off"}\n')
        shutil.copyfile(src, dest + '.tmp')
        os.replace(dest + '.tmp', dest)
        if os.path.getsize(dest) != os.path.getsize(src):
            raise RuntimeError(f'copy to {dest} is incomplete')
        done.append((game, dest))
    for game in games.all_games():          # had our pak before, has nothing to change now
        if game not in built:
            for pak in remove_ours(games.game_dir(game)):
                say.quiet(f'removed old {pak}')
    return done


def uninstall():
    gone = []
    for d in game_folders():
        gone += remove_ours(d)
    return gone


def read_marker(mark):
    """(version, achievements on?) from one of our marker files"""
    try:
        lines = open(mark, encoding='utf-8').read().splitlines()
    except OSError:
        return '?', False
    ver = (lines[0] if lines else '').replace(f'installed by {NAME}', '').strip() or '?'
    return ver, 'achievements: on' in lines


def status():
    out = []
    for d in game_folders():
        for pak, mark in our_paks(d):
            ver, ach = read_marker(mark)
            out.append((os.path.basename(d), pak, ver, ach))
    return out


def achievements_now():
    """True if the installed mod has Steam achievements turned on."""
    return any(ach for _, _, _, ach in status())


# ---------------------------------------------------------------- build

def expected_changes():
    p = os.path.join(HERE, 'expected.json')
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def build_paks(outdir, achievements=False):
    import build                         # heavy imports (numpy, OpenCV) only when needed
    t0 = time.time()
    r = build.build(outdir, say=say, achievements=achievements)
    say(f'Built in {time.time() - t0:.0f} s.')
    for line in r['log']:
        say.quiet('changed ' + line)
    for s in r['skipped']:
        say.quiet('skipped ' + s)
    # anything the tested version of each game had that this copy lacks?
    exp, got = expected_changes(), {}
    for line in r['log']:
        got.setdefault(line.split(':', 1)[0], set()).add(line)
    warn = []
    for game in r['paks']:
        # (achievement lines depend on the player's choice, not on the game files)
        missing = sorted(l for l in set(exp.get(game, [])) - got.get(game, set()) if 'achievement' not in l)
        if missing:
            warn.append(f'{title(game)}: {len(missing)} of the {len(exp[game])} expected changes were not found')
            for m in missing:
                say.quiet('not found: ' + m)
    return r, warn


# ---------------------------------------------------------------- UI

def describe():
    found = games.find_rerelease()
    where = next((s for d, s in found if os.path.normcase(d) == os.path.normcase(games.STEAM_RERELEASE or '')), 'given')
    say(f'Quake found ({where}): {games.STEAM_RERELEASE}')
    if games.USER_DIR and os.path.isdir(games.USER_DIR):
        say(f'Add-ons folder:  {games.USER_DIR}')
    say('Games:', ', '.join(title(g) for g in games.all_games()))
    st = status()
    if st:
        say(f'Mod: installed in {len(st)} game folders, Steam achievements '
            + ('ON' if achievements_now() else 'OFF'))
    else:
        say('Mod: not installed')


def ask_for_game_dir():
    say('\nQuake (the 2021 rerelease) was not found automatically.')
    while True:
        p = input('Paste the path of its folder (the one with id1 and QuakeEX.kpf in it),\n'
                  'or press Enter to quit: ').strip().strip('"').strip("'")
        if not p:
            return None
        for d in (p, os.path.join(p, 'rerelease')):
            if games.is_rerelease(d):
                return d
        say('That folder does not have id1\\pak0.pak and QuakeEX.kpf in it.')


def choose_install(interactive):
    found = games.find_rerelease()
    if len(found) > 1 and interactive:
        say('\nQuake is installed more than once:')
        for i, (d, s) in enumerate(found, 1):
            say(f'  {i}  {s}: {d}')
        while True:
            c = input(f'Which one (1-{len(found)})? ').strip()
            if c.isdigit() and 1 <= int(c) <= len(found):
                return found[int(c) - 1][0]
    return found[0][0] if found else None


def do_install(interactive, build_only=None, achievements=None):
    """achievements: True/False, or None to keep the installed mod's setting
    (off for a first install)."""
    if achievements is None:
        achievements = achievements_now()
    if not build_only and not wait_for_quake_closed(interactive):
        return False
    say(f'\nBuilding the mod from your game files (Steam achievements {"ON" if achievements else "OFF"}).')
    say('This takes a few minutes...')
    if build_only:
        os.makedirs(build_only, exist_ok=True)
        r, warn = build_paks(build_only, achievements)
        with open(os.path.join(build_only, 'patch_log.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(r['log']) + '\n')
        for w in warn:
            say('Warning:', w)
        say(f'Built {len(r["paks"])} paks in {build_only} (nothing installed).')
        return True
    with tempfile.TemporaryDirectory(prefix='occult_removal_') as tmp:
        r, warn = build_paks(tmp, achievements)
        if not wait_for_quake_closed(interactive):         # in case it was started meanwhile
            return False
        done = install(r['paks'], achievements)
    say('\nInstalled:')
    for game, dest in done:
        say(f'  {title(game):26} {dest}')
    if warn:
        say('\nWarning - your game files differ from the version this mod was made for')
        say('(probably a game update). Some images may not have been replaced:')
        for w in warn:
            say('  ' + w)
        say('Check for a newer version of the mod.')
    say(f'\nDone: {len(r["log"])} changes.')
    if achievements:
        say('Steam achievements are ON (some of their icons show a pentagram).')
    else:
        say('Steam achievements are OFF (some of their icons show a pentagram). To turn them\n'
            'on, run this again and choose 3.')
    say('Run this again after a game update or after downloading new add-ons.')
    return True


def do_uninstall(interactive):
    if not wait_for_quake_closed(interactive):
        return False
    gone = uninstall()
    for p in gone:
        say('  removed', p)
    say(f'\nUninstalled ({len(gone)} files removed). The game is back to normal.' if gone
        else '\nThe mod was not installed; nothing to remove.')
    return True


def main(argv):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    args = list(argv)
    opts = {}
    for flag in ('--game-dir', '--user-dir', '--build-only', '--achievements'):
        if flag in args:
            i = args.index(flag)
            opts[flag] = args[i + 1]
            del args[i:i + 2]
    yes = '--yes' in args
    args = [a for a in args if a != '--yes']
    command = args[0].lower() if args else None
    achievements = None
    if '--achievements' in opts:
        if opts['--achievements'].lower() not in ('on', 'off'):
            say('--achievements must be on or off')
            return 2
        achievements = opts['--achievements'].lower() == 'on'
    interactive = command is None and not yes
    say(f'{NAME} {VERSION}')
    say('Removes pentagrams, crosses, crucifixions and images of Jesus from Quake\n'
        '(2021 rerelease).\n')
    say.quiet(f'date: {time.strftime("%Y-%m-%d %H:%M:%S")}  python {sys.version.split()[0]}  {sys.platform}')

    if '--game-dir' in opts:
        d = opts['--game-dir']
        d = d if games.is_rerelease(d) else os.path.join(d, 'rerelease')
        if not games.is_rerelease(d):
            say(f'{opts["--game-dir"]} is not a Quake rerelease folder (no id1/pak0.pak and QuakeEX.kpf).')
            return 2
        games.set_roots(d)
    else:
        d = choose_install(interactive)
        if not d and interactive:
            d = ask_for_game_dir()
        if not d:
            say('Quake (2021 rerelease) not found. Use --game-dir to say where it is.')
            return 2
        games.set_roots(d)
    if '--user-dir' in opts:
        games.set_roots(games.STEAM_RERELEASE, opts['--user-dir'])
    describe()

    if interactive:
        on = achievements_now()
        say('\n  1  Install / update the mod\n  2  Uninstall the mod')
        say(f'  3  Steam achievements: {"ON" if on else "OFF"} - turn them {"off" if on else "on"}'
            + (' (reinstalls the mod)' if status() else ' and install the mod'))
        say('  4  Quit\n')
        c = input('Choose 1, 2, 3 or 4: ').strip()
        command = {'1': 'install', '2': 'uninstall', '3': 'install'}.get(c)
        if c == '3':
            achievements = not on
        if not command:
            return 0
    if command in ('install', 'uninstall'):
        say.keep = True
    if command == 'install':
        return 0 if do_install(interactive, opts.get('--build-only'), achievements) else 1
    if command == 'uninstall':
        return 0 if do_uninstall(interactive) else 1
    if command == 'status':
        for g, pak, ver, ach in status():
            say(f'  {g:10} {pak}  ({ver}, achievements {"on" if ach else "off"})')
        return 0
    say(__doc__)
    return 2


if __name__ == '__main__':
    code = 1
    interactive = len(sys.argv) == 1
    try:
        code = main(sys.argv[1:])
    except KeyboardInterrupt:
        say('\nCancelled.')
    except Exception:
        say.keep = True
        say('\nSomething went wrong:\n' + traceback.format_exc())
    log = say.save() if say.keep else None
    if log:
        print(f'\n(log saved to {log})')
    if interactive:
        try:
            input('\nPress Enter to close.')
        except EOFError:
            pass
    sys.exit(code)
