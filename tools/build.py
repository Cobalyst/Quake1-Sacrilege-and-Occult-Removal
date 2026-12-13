"""Build the Quake 1 Sacrilege and Occult Removal override paks.

usage: py -3.12 build.py [OUTDIR]        (default: ../build)

For every installed game this writes OUTDIR/<game>/pak1.pak containing only
the files that change:
  * every map whose embedded textures include a censored image, with the
    pixels replaced in place (same sizes, so nothing else in the map moves)
  * gfx.wad with the pentagram HUD icons replaced
  * id1 only: the red "Quad" invulnerability model and renamed item text
  * the crucified zombies' wall-hanging frames, arms raised (zombie_model.py)
  * progs.dat compiled from ../src, if a build exists in ../build/progs
"""
import contextlib, io, json, os, struct, sys
import numpy as np
from PIL import Image
import art
import patch_q64
import rune_model
import seal_model
import zombie_model
import quakefmt as qf
from progsinfo import Progs
from games import GAMES, id1_palette, open_paks, title
from pak import Pak, write_pak

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
TARGETS = json.load(open(os.path.join(HERE, 'targets.json'), encoding='utf-8'))
# compiled QuakeC: bundled beside this file in a release, build/progs when developing
PROGS_DIR = next((d for d in (os.path.join(HERE, 'progs'), os.path.join(ROOT, 'build', 'progs'))
                  if os.path.isdir(d)), None)

# progs build -> which game folders use it
PROGS = {
    'quakec': ['id1'],
    'quakec_hipnotic': ['hipnotic'],
    'quakec_rogue': ['rogue'],
    'quakec_mg1': ['mg1', 'dopa'],     # Dimension of the Past shares mg1's code
    'quakec_mg3': ['mg3'],
    'quakec_ctf': ['ctf'],
}
# no source: binary-patched by patch_q64.py (Quake 64, and two add-ons from the
# game's Add-ons menu whose code was checked to have the same shape)
PATCHED_PROGS = ('q64', 'honey', 'terra')


class MissingSource(Exception):
    """A recipe needs an image from a game that is not installed."""

LOC = {
    'english': 'Invulnerability',
    'french': "l'Invulnérabilité",
    'german': 'die Unverwundbarkeit',
    'italian': "l'Invulnerabilità",
    'russian': 'Неуязвимость',
    'spanish': 'la Invulnerabilidad',
}


# 'Protection is almost burned out' (shown 3 seconds before it ends)
FADE = {
    'english': 'Invulnerability nearly depleted',
    'french': 'Invulnérabilité presque épuisée',
    'german': 'Unverwundbarkeit ist beinahe erschöpft',
    'italian': "L'invulnerabilità sta per terminare",
    'russian': 'Неуязвимость почти иссякла',
    'spanish': 'La invulnerabilidad casi se ha consumido',
}


class Patcher:
    def __init__(self):
        self.pal = id1_palette()
        self.flat = [c for rgb in self.pal for c in rgb]
        self.images = {}        # hash -> RGB image, for 'copy' recipes
        self.cache = {}         # (hash, w, h) -> bytes
        self.log = []
        self.skipped = []

    def lookup(self, h):
        if h not in self.images:
            raise MissingSource(h)
        return self.images[h]

    def rgb(self, data, off, w, h):
        img = Image.frombytes('P', (w, h), bytes(data[off:off + w * h]))
        img.putpalette(self.flat)
        return img.convert('RGB')

    def replacement(self, h, src, size):
        key = (h, size)
        if key not in self.cache:
            new = art.apply(TARGETS[h], src, self.lookup)
            if new.size != size:
                new = new.resize(size, Image.LANCZOS)
            self.cache[key] = art.to_indices(new, self.pal)
        return self.cache[key]

    def patch_mips(self, buf, mips, what):
        """mips: [(offset, w, h), ...]; level 0 decides. Returns True if patched."""
        off, w, h = mips[0]
        src = self.rgb(buf, off, w, h)
        hsh = art.img_hash(src)
        self.images.setdefault(hsh, src)
        if hsh not in TARGETS:
            return False
        cutout = what.split('#')[-1].startswith('{')     # index 255 = see-through
        before = [bytes(buf[mo:mo + mw * mh]) for mo, mw, mh in mips]

        def keep_holes(i, data):
            if not cutout:
                return data
            return bytes(255 if o == 255 else n for o, n in zip(before[i], data))

        t = TARGETS[hsh]
        if t['recipe'] in art.INDEX_RECIPES:
            # works on the palette indices themselves (keeps fullbrights)
            full = art.apply_indices(t, bytes(buf[off:off + w * h]), w, h)
        else:
            try:
                full = self.replacement(hsh, src, (w, h))
            except MissingSource:
                self.skipped.append(f'{what}: {t["name"]} (needs an image from a game that is not installed)')
                return False
        buf[off:off + w * h] = keep_holes(0, full)
        big = Image.frombytes('P', (w, h), full)
        big.putpalette(self.flat)
        big = big.convert('RGB')
        for i, (moff, mw, mh) in enumerate(mips[1:], 1):
            if mw and mh:
                small = big.resize((mw, mh), Image.LANCZOS)
                buf[moff:moff + mw * mh] = keep_holes(i, art.to_indices(small, self.pal))
        self.log.append(f'{what}: {TARGETS[hsh]["name"]} ({TARGETS[hsh]["recipe"]})')
        return True

    def bsp(self, data, what):
        buf = bytearray(data)
        hit = False
        for t in qf.bsp_textures(data):
            hit |= self.patch_mips(buf, t['mips'], f'{what}#{t["name"]}')
        return bytes(buf) if hit else None

    def mdl(self, data, what):
        buf = bytearray(data)
        hit = False
        for n, w, h, off in qf.mdl_skins(data):
            hit |= self.patch_mips(buf, [(off, w, h)], f'{what}#skin{n}')
        return bytes(buf) if hit else None

    def wad(self, data, what):
        buf = bytearray(data)
        hit = False
        for name, w, h, mips in qf.wad_images(data):
            hit |= self.patch_mips(buf, mips, f'{what}#{name}')
        return bytes(buf) if hit else None


# ---------------------------------------------------------------- the model

# glowing ("fullbright") reds in the Quake palette, dark to bright; these
# ignore level lighting, like parts of the original Pentagram skin
GLOW_REDS = [224, 225, 247, 248, 249, 250, 251]


def recolour_red(indices, pal, w, h):
    """Repaint the blue Quad skin in the palette's glowing reds, keeping its
    shading: each pixel's brightness picks a step on the red ramp."""
    lum = [sum(pal[i][k] * f for k, f in enumerate((0.3, 0.59, 0.11))) for i in range(256)]
    used = [lum[i] for i in indices]
    lo, hi = min(used), max(used)
    span = (hi - lo) or 1
    n = len(GLOW_REDS) - 1
    return bytes(GLOW_REDS[min(n, int((lum[i] - lo) / span * n * 1.15 + 0.5))] for i in indices)


def invuln_model(id1, pal):
    """progs/invulner.* rebuilt from the Quad Damage model, coloured red."""
    out = []
    mdl = bytearray(id1.read('progs/quaddama.mdl'))
    for i, w, h, off in list(qf.mdl_skins(bytes(mdl))):
        mdl[off:off + w * h] = recolour_red(mdl[off:off + w * h], pal, w, h)
    out.append(('progs/invulner.mdl', bytes(mdl)))
    names = id1.names()
    if 'progs/quaddama_00_00.lmp' in names:
        lmp = bytearray(id1.read('progs/quaddama_00_00.lmp'))
        w, h = struct.unpack_from('<ii', lmp)
        lmp[8:8 + w * h] = recolour_red(lmp[8:8 + w * h], pal, w, h)
        out.append(('progs/invulner_00_00.lmp', bytes(lmp)))
    if 'progs/quaddama.md5mesh' in names:
        mesh = id1.read('progs/quaddama.md5mesh').replace(b'shader "quaddama"', b'shader "invulner"')
        out.append(('progs/invulner.md5mesh', mesh))
    if 'progs/quaddama.md5anim' in names:
        out.append(('progs/invulner.md5anim', id1.read('progs/quaddama.md5anim')))
    return out


def localization(id1):
    out = []
    for n in id1.names():
        if not n.startswith('localization/loc_') or n.endswith('_mod.txt'):
            continue
        lang = n[len('localization/loc_'):-4]
        if lang not in LOC:
            continue
        text = id1.read(n).decode('utf-8')
        lines = []
        for line in text.splitlines(keepends=True):
            key = line.split('=')[0].strip()
            eol = line[len(line.rstrip('\r\n')):]
            if key == 'qc_pentagram_of_protection':
                line = f'qc_pentagram_of_protection = "{LOC[lang]}"{eol}'
            elif key == 'qc_protection_fade':
                line = f'qc_protection_fade = "{FADE[lang]}\\n"{eol}'
            lines.append(line)
        out.append((n, ''.join(lines).encode('utf-8')))
    return out


# ---------------------------------------------------------------- main

# ---------------------------------------------------------------- rune HUD icon

# A 7x10 Quake logo in the sigil icons' own orange ramp (97..103 dark..light),
# lit from the upper left like the original rune strokes.  '.' = background.
SIGIL_LOGO = [
    'L.....D',
    'L.HHH.D',
    'L..M..D',
    '.L.M.D.',
    '.LLMDD.',
    '..LMD..',
    '...M...',
    '...D...',
]
SIGIL_SHADE = {'H': 103, 'L': 102, 'M': 101, 'D': 99}


def sigil_logo_wad(wad, lump='SB_SIGIL4'):
    """Return gfx.wad bytes with one rune icon redrawn as a Quake logo.
    The glyph pixels (orange ramp) are cleared to the icon's dark stone first;
    the frame rows/column are kept as they are."""
    buf = bytearray(wad)
    for name, w, h, mips in qf.wad_images(wad):
        if name.upper() != lump:
            continue
        off = mips[0][0]
        px = bytearray(buf[off:off + w * h])
        dark = [17, 18, 174, 18]
        for y in range(2, h - 2):
            for x in range(w - 1):
                i = y * w + x
                if 96 <= px[i] <= 111 or px[i] < 16:
                    px[i] = dark[(x + y) % 4]
        top = 4
        for r, row in enumerate(SIGIL_LOGO):
            for c, ch in enumerate(row):
                if ch != '.':
                    px[(top + r) * w + c] = SIGIL_SHADE[ch]
        buf[off:off + w * h] = px
        return bytes(buf)
    raise KeyError(lump)


def achievement_switch(progs, on):
    """Set the compiled game code's achievements_on switch (see
    achievement_switch.py): 0 = Steam achievements off, 1 = on."""
    p = Progs(progs)
    ofs = [g['ofs'] for g in p.globaldefs() if g['name'] == 'achievements_on']
    if len(ofs) != 1:
        raise RuntimeError('the compiled game code has no achievements switch')
    data = bytearray(progs)
    struct.pack_into('<f', data, p.ofs['globals'][0] + ofs[0] * 4, 1.0 if on else 0.0)
    return bytes(data)


def build(outdir, say=print, achievements=False):
    """Write OUTDIR/<game>/pak1.pak for every game that has something to change.
    achievements: leave Steam achievements on (off by default: some of their
    icons show a pentagram).
    Returns {'log': [...], 'paks': {game: path}, 'unused': [...], 'skipped': [...]}."""
    p = Patcher()
    paks = list(open_paks())
    if not paks or paks[0][0] != 'id1':
        raise RuntimeError('Quake itself (id1/pak0.pak) was not found')
    say('Reading the game files...')
    # first pass: remember every image so 'copy' recipes can find their source
    for game, pak in paks:
        for name, data in pak.iter_files():
            if name.lower().endswith('.bsp') and not name.startswith('archive/'):
                for t in qf.bsp_textures(data):
                    off, w, h = t['mips'][0]
                    img = p.rgb(data, off, w, h)
                    p.images.setdefault(art.img_hash(img), img)

    written, id1_read = {}, None
    for game, pak in paks:
        say(f'  {title(game)}...')
        n0 = len(p.log)
        files = []
        for name, data in pak.iter_files():
            low = name.lower()
            if low.startswith('archive/'):
                continue
            new = None
            if low.endswith('.bsp'):
                new = p.bsp(data, f'{game}:{name}')
            elif low == 'gfx.wad':
                new = p.wad(data, f'{game}:{name}')
            elif low.endswith('.mdl'):
                new = p.mdl(data, f'{game}:{name}')
            if new is not None:
                files.append((name, new))
        if game == 'id1':
            id1_read = pak.read
            files += invuln_model(pak, p.pal)
            files += localization(pak)
            id1_wad = dict(files).get('gfx.wad') or pak.read('gfx.wad')
        names = {n.lower() for n in pak.names()}
        if game == 'hipnotic' and 'hipdemo4.dem' in names:
            # an attract-mode demo has the old pickup message recorded in it;
            # same-length swap so no message sizes change
            dem = pak.read('hipdemo4.dem')
            for old_txt, new_txt in ((b'Pentagram of Protection', b'Invulnerability'),
                                     (b'Protection is almost burned out', b'Invulnerability nearly depleted')):
                assert len(new_txt) <= len(old_txt)
                if old_txt in dem:
                    dem = dem.replace(old_txt, new_txt.ljust(len(old_txt)))
                    p.log.append(f'hipnotic:hipdemo4.dem: {new_txt.decode()} (text)')
            files.append(('hipdemo4.dem', dem))
        if game in ('mg1', 'mg3') and 'progs/mg1_rune4.mdl' in names:
            # Dimension of the Machine's 4th rune is a pentagram glyph: swap the
            # pickup model for a stone Quake logo, and (for these games only,
            # via their own gfx.wad) the rune's HUD icon too
            mdl, nv, nt = rune_model.build(pak.read('progs/mg1_rune4.mdl'), p.pal)
            files.append(('progs/mg1_rune4.mdl', mdl))
            files.append(('gfx.wad', sigil_logo_wad(id1_wad)))
            p.log.append(f'{game}:progs/mg1_rune4.mdl: Quake logo rune ({nv} verts, {nt} tris)')
            p.log.append(f'{game}:gfx.wad#SB_SIGIL4: Quake logo rune icon')
        if game in PATCHED_PROGS and 'progs.dat' in names:
            # no QuakeC source for these: patch the game's own compiled code
            # (patch_q64 refuses anything not shaped the way it expects)
            try:
                info = {}
                with contextlib.redirect_stdout(io.StringIO()):
                    files.append(('progs.dat', patch_q64.build(pak.read('progs.dat'), info, achievements)))
                p.log.append(f'{game}:progs.dat: invulnerability code (patched)')
                if info['achievements'] and not achievements:
                    p.log.append(f'{game}:progs.dat: {info["achievements"]} achievement triggers removed (patched)')
            except (Exception, SystemExit) as e:
                p.skipped.append(f'{game}:progs.dat: invulnerability code not patched ({e})')
        # Terra's four occult seals are level geometry: rebuild them as plain
        # shapes (the seal models and the copies built into its levels)
        try:
            new, lines = seal_model.build(pak.read, names, {n.lower(): d for n, d in files}, p.pal)
            case = {n.lower(): n for n in pak.names()}
            files += [(case.get(n, n), d) for n, d in new]
            p.log += [f'{game}:{line}' for line in lines]
        except (ValueError, KeyError, struct.error) as e:
            p.skipped.append(f'{game}: seals not rebuilt ({e})')
        # the crucified zombies hung on walls everywhere: arms raised above the
        # head instead of spread out (the classic and the enhanced model)
        try:
            new, lines = zombie_model.build(pak.read, names, {n.lower(): d for n, d in files}, id1_read)
            case = {n.lower(): n for n in pak.names()}
            files += [(case.get(n, n), d) for n, d in new]
            p.log += [f'{game}:{line}' for line in lines]
        except (ValueError, KeyError, IndexError, struct.error, np.linalg.LinAlgError) as e:
            p.skipped.append(f'{game}: crucified zombies not changed ({e})')
        for src, games in PROGS.items():
            dat = os.path.join(PROGS_DIR or '', src, 'progs.dat')
            if game in games:
                if not os.path.exists(dat):
                    raise RuntimeError(f'missing compiled game code: {dat}')
                files.append(('progs.dat', achievement_switch(open(dat, 'rb').read(), achievements)))
        if not files:
            continue
        # one entry per name; a hand-built file (added later) wins
        files = list({n.lower(): (n, dat) for n, dat in files}.values())
        d = os.path.join(outdir, game)
        os.makedirs(d, exist_ok=True)
        written[game] = os.path.join(d, 'pak1.pak')
        write_pak(written[game], files)
        say(f'    {len(p.log) - n0} changes in {len(files)} files')

    seen = {l.split(': ')[1].split(' (')[0] for l in p.log}
    unused = sorted({t['name'] for t in TARGETS.values()} - seen)
    return {'log': p.log, 'paks': written, 'unused': unused, 'skipped': p.skipped}


def main(outdir):
    r = build(outdir)
    with open(os.path.join(outdir, 'patch_log.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(r['log']) + '\n')
    for s in r['skipped']:
        print('skipped', s)
    print(len(r['log']), 'changes; targets never found:', r['unused'] or 'none')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build', 'paks'))
