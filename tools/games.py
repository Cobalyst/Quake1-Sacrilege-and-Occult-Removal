"""Where the rerelease keeps each game's data.

The game folder - "rerelease", the one holding id1/ and QuakeEX.kpf - is found
through Steam's library list, GOG or Epic installs, or given by hand (the
QUAKE_RERELEASE environment variable, or set_roots()).  Add-ons that the game
downloads itself (Quake 64, Honey, Terra, ...) live in the user folder,
Saved Games/Nightdive Studios/Quake (QUAKE_USERDIR overrides it).
"""
import json, os, re
from pak import Pak
import quakefmt as qf

# game folder -> name.  Any other folder with a pak0.pak (an add-on from the
# game's Add-ons menu, or one installed by hand) is handled too, by its folder
# name; only the image fixes apply there, as their game code has no source.
GAMES = {
    'id1': 'Quake',
    'hipnotic': 'Scourge of Armagon',
    'rogue': 'Dissolution of Eternity',
    'dopa': 'Dimension of the Past',
    'mg1': 'Dimension of the Machine',
    'mg3': 'Dawn of the Machine',
    'ctf': 'Capture the Flag',
    'q64': 'Quake 64',
}
KNOWN_ADDONS = {'honey': 'Honey', 'terra': 'Terra'}

MARK = '.sacrilege-and-occult-removal'   # pakN.pak<MARK> sits beside each pak we install
STEAM_APP = '2310'


def title(game):
    return GAMES.get(game) or KNOWN_ADDONS.get(game) or game


# ---------------------------------------------------------------- finding the game

def _reg(hive_name, key, value):
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, hive_name), key) as k:
            return winreg.QueryValueEx(k, value)[0]
    except (ImportError, OSError):
        return None


def _drives():
    if os.name != 'nt':
        return []
    return [f'{c}:\\' for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ' if os.path.exists(f'{c}:\\')]


def steam_libraries():
    if os.name == 'nt':
        roots = [_reg('HKEY_CURRENT_USER', r'Software\Valve\Steam', 'SteamPath'),
                 _reg('HKEY_LOCAL_MACHINE', r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
                 _reg('HKEY_LOCAL_MACHINE', r'SOFTWARE\Valve\Steam', 'InstallPath'),
                 r'C:\Program Files (x86)\Steam']
    else:
        h = os.path.expanduser('~')
        roots = [os.path.join(h, '.steam', 'steam'), os.path.join(h, '.local', 'share', 'Steam'),
                 os.path.join(h, '.var', 'app', 'com.valvesoftware.Steam', '.local', 'share', 'Steam')]
    libs = []
    for r in filter(None, roots):
        libs.append(r)
        try:
            text = open(os.path.join(r, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        libs += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]*)"', text)]
    out, seen = [], set()
    for lib in libs:
        k = os.path.normcase(os.path.normpath(lib))
        if k not in seen and os.path.isdir(lib):
            seen.add(k)
            out.append(os.path.normpath(lib))
    return out


def _gog_paths():
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for base in (r'SOFTWARE\WOW6432Node\GOG.com\Games', r'SOFTWARE\GOG.com\Games'):
        try:
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
        except OSError:
            continue
        with k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                        if 'quake' in str(winreg.QueryValueEx(s, 'gameName')[0]).lower():
                            out.append(winreg.QueryValueEx(s, 'path')[0])
                except OSError:
                    pass
    return out


def _epic_paths():
    out = []
    d = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'Epic', 'EpicGamesLauncher', 'Data', 'Manifests')
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if n.endswith('.item'):
            try:
                m = json.load(open(os.path.join(d, n), encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if 'quake' in str(m.get('DisplayName', '')).lower() and m.get('InstallLocation'):
                out.append(m['InstallLocation'])
    return out


def is_rerelease(d):
    return bool(d) and os.path.isfile(os.path.join(d, 'id1', 'pak0.pak')) \
        and os.path.isfile(os.path.join(d, 'QuakeEX.kpf'))


def find_rerelease():
    """Every rerelease install found on this PC, as [(folder, store), ...]."""
    cands = []
    if os.environ.get('QUAKE_RERELEASE'):
        cands.append((os.environ['QUAKE_RERELEASE'], 'QUAKE_RERELEASE'))
    cands += [(os.path.join(lib, 'steamapps', 'common', 'Quake'), 'Steam') for lib in steam_libraries()]
    cands += [(p, 'GOG') for p in _gog_paths()]
    cands += [(p, 'Epic') for p in _epic_paths()]
    for drv in _drives():
        cands += [(os.path.join(drv, 'GOG Games', 'Quake'), 'GOG'),
                  (os.path.join(drv, 'Program Files (x86)', 'GOG Galaxy', 'Games', 'Quake'), 'GOG'),
                  (os.path.join(drv, 'Program Files', 'Epic Games', 'Quake'), 'Epic'),
                  (os.path.join(drv, 'XboxGames', 'Quake', 'Content'), 'Xbox app')]
    found, seen = [], set()
    for c, store in cands:
        for d in (c, os.path.join(c, 'rerelease')):
            if is_rerelease(d):
                k = os.path.normcase(os.path.realpath(d))
                if k not in seen:
                    seen.add(k)
                    found.append((os.path.normpath(d), store))
    return found


def _saved_games():
    if os.name == 'nt':
        try:
            import ctypes, uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [('a', wintypes.DWORD), ('b', wintypes.WORD), ('c', wintypes.WORD), ('d', ctypes.c_ubyte * 8)]
            u = uuid.UUID('4C5C32FF-BB9D-43b0-B5B4-2D72E54EAAA4')       # FOLDERID_SavedGames
            g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                path = p.value
                ctypes.windll.ole32.CoTaskMemFree(p)
                return path
        except Exception:
            pass
        return os.path.join(os.environ.get('USERPROFILE', ''), 'Saved Games')
    return None


def find_user_dir(rerelease=None):
    if os.environ.get('QUAKE_USERDIR'):
        return os.environ['QUAKE_USERDIR']
    sg = _saved_games()
    if sg:
        return os.path.join(sg, 'Nightdive Studios', 'Quake')
    # Linux / Steam Deck: the game runs under Proton, in its own prefix
    for lib in steam_libraries():
        d = os.path.join(lib, 'steamapps', 'compatdata', STEAM_APP, 'pfx', 'drive_c', 'users', 'steamuser',
                         'Saved Games', 'Nightdive Studios', 'Quake')
        if os.path.isdir(d):
            return d
    return None


_found = find_rerelease()
STEAM_RERELEASE = _found[0][0] if _found else None
USER_DIR = find_user_dir()


def set_roots(rerelease, user_dir=None):
    global STEAM_RERELEASE, USER_DIR
    STEAM_RERELEASE = rerelease
    if user_dir is not None:
        USER_DIR = user_dir


def roots():
    return [r for r in (STEAM_RERELEASE, USER_DIR) if r and os.path.isdir(r)]


# ---------------------------------------------------------------- the games in it

def pak_path(game):
    for root in roots():
        p = os.path.join(root, game, 'pak0.pak')
        if os.path.exists(p):
            return p
    return None


def game_dir(game):
    p = pak_path(game)
    return os.path.dirname(p) if p else None


def all_games():
    """Every game folder with data: the known ones in order, then add-ons."""
    out = [g for g in GAMES if pak_path(g)]
    extra = set()
    for root in roots():
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for n in names:
            if n.lower() not in GAMES and os.path.isfile(os.path.join(root, n, 'pak0.pak')):
                extra.add(n)
    return out + sorted(extra, key=str.lower)


def own_paks(game):
    """The game's own paks in load order (pak0, pak1, ... up to the first gap),
    leaving out any that this mod installed."""
    d = game_dir(game)
    out, n = [], 0
    while d and os.path.isfile(os.path.join(d, f'pak{n}.pak')):
        p = os.path.join(d, f'pak{n}.pak')
        if not os.path.exists(p + MARK):
            out.append(p)
        n += 1
    return out


class GameFiles:
    """A game's files as the engine sees them: a later pak overrides an earlier one."""
    def __init__(self, paths):
        self.paks = [Pak(p) for p in paths]
        self.where = {}
        for i, pk in enumerate(self.paks):
            for n, off, size in pk.entries:
                self.where[n.lower()] = (i, n)

    def names(self):
        return [n for _, n in self.where.values()]

    def read(self, name):
        i, n = self.where[name.lower()]
        return self.paks[i].read(n)

    def iter_files(self):
        for i, pk in enumerate(self.paks):
            with open(pk.path, 'rb') as f:
                for n, off, size in pk.entries:
                    if self.where[n.lower()] == (i, n):
                        f.seek(off)
                        yield n, f.read(size)


def open_paks():
    for g in all_games():
        yield g, GameFiles(own_paks(g))


def id1_palette():
    return qf.load_palette(Pak(pak_path('id1')).read('gfx/palette.lmp'))
