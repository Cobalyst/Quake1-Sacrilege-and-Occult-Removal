"""Parsers/writers for the Quake image-bearing formats the rerelease ships.

Everything here works on bytes so the same code serves both the dumper
(read-only survey) and the patcher (in-place pixel replacement).
"""
import struct

BSP_LUMP_TEXTURES = 2


# ---------------------------------------------------------------- palette

def load_palette(data):
    """palette.lmp -> list of 256 (r, g, b)."""
    return [tuple(data[i * 3:i * 3 + 3]) for i in range(256)]


# ---------------------------------------------------------------- BSP

def bsp_kind(data):
    magic = data[:4]
    if magic == b' 46Q':
        return 'q64'
    v = struct.unpack_from('<i', data)[0]
    if v == 29:
        return 'bsp29'
    if magic in (b'BSP2', b'2PSB'):
        return magic.decode()
    return None


def bsp_textures(data):
    """Yield dicts describing each texture in a BSP's miptex lump.

    Keys: name, width, height, kind, and 'mips': list of (offset, w, h) giving
    the absolute offsets of the pixel data inside `data` (one entry per mip
    level; Quake 64 textures have a single level).
    """
    kind = bsp_kind(data)
    if kind is None:
        raise ValueError('unknown BSP format')
    lofs, llen = struct.unpack_from('<ii', data, 4 + BSP_LUMP_TEXTURES * 8)
    if llen == 0:
        return
    count = struct.unpack_from('<i', data, lofs)[0]
    offs = struct.unpack_from('<%di' % count, data, lofs + 4)
    for o in offs:
        if o < 0:
            continue
        base = lofs + o
        name = data[base:base + 16].split(b'\0')[0].decode('latin-1')
        if kind == 'q64':
            w, h, shift = struct.unpack_from('<3I', data, base + 16)
            pix = struct.unpack_from('<I', data, base + 28)[0]
            mips = [(base + pix, w, h)]
        else:
            w, h = struct.unpack_from('<2I', data, base + 16)
            m = struct.unpack_from('<4I', data, base + 24)
            if m[0] == 0:          # external (wad-referenced) texture
                continue
            mips = [(base + m[i], w >> i, h >> i) for i in range(4)]
        yield {'name': name, 'width': w, 'height': h, 'kind': kind, 'mips': mips}


# ---------------------------------------------------------------- WAD2

WAD_PALETTE, WAD_QPIC, WAD_MIPTEX, WAD_CONPIC = 0x40, 0x42, 0x44, 0x45


def wad_lumps(data):
    """Yield (name, type, compression, offset, disksize) for a WAD2."""
    if data[:4] not in (b'WAD2', b'WAD3'):
        raise ValueError('not a WAD2')
    n, diroff = struct.unpack_from('<ii', data, 4)
    for i in range(n):
        fo, ds, sz, t, c, _pad, name = struct.unpack_from('<iiibbh16s', data, diroff + i * 32)
        yield name.split(b'\0')[0].decode('latin-1'), t & 0xff, c, fo, ds


def wad_images(data):
    """Yield (name, width, height, pixel_offset, mips) for viewable lumps.

    mips is a list of (offset, w, h) to patch; for qpics it is one level.
    """
    for name, t, comp, fo, ds in wad_lumps(data):
        if comp:
            continue
        if t == WAD_QPIC:
            w, h = struct.unpack_from('<ii', data, fo)
            if 0 < w <= 4096 and 0 < h <= 4096 and 8 + w * h <= ds:
                yield name, w, h, [(fo + 8, w, h)]
        elif t == WAD_MIPTEX:
            w, h = struct.unpack_from('<2I', data, fo + 16)
            m = struct.unpack_from('<4I', data, fo + 24)
            if 0 < w <= 4096 and 0 < h <= 4096 and m[0]:
                yield name, w, h, [(fo + m[i], w >> i, h >> i) for i in range(4)]
        elif name.upper() == 'CONCHARS' and ds == 128 * 128:
            yield name, 128, 128, [(fo, 128, 128)]


# ---------------------------------------------------------------- LMP

def lmp_image(data):
    """A raw qpic: int32 width, int32 height, w*h palette indices."""
    if len(data) < 8:
        return None
    w, h = struct.unpack_from('<ii', data)
    if 0 < w <= 4096 and 0 < h <= 4096 and len(data) == 8 + w * h:
        return w, h, [(8, w, h)]
    return None


# ---------------------------------------------------------------- MDL

def mdl_skins(data):
    """Yield (index, w, h, offset) for each skin image in an IDPO model."""
    if data[:4] != b'IDPO':
        return
    (ident, version, sx, sy, sz, ox, oy, oz, radius, ex, ey, ez,
     numskins, skinw, skinh) = struct.unpack_from('<4si3f3ff3fiii', data)
    pos = 84
    n = 0
    size = skinw * skinh
    for _ in range(numskins):
        group = struct.unpack_from('<i', data, pos)[0]
        pos += 4
        if group == 0:
            yield n, skinw, skinh, pos
            pos += size
            n += 1
        else:
            count = struct.unpack_from('<i', data, pos)[0]
            pos += 4 + 4 * count
            for _ in range(count):
                yield n, skinw, skinh, pos
                pos += size
                n += 1


# ---------------------------------------------------------------- SPR

def spr_frames(data):
    """Yield (index, w, h, offset) for each single frame of an IDSP sprite."""
    if data[:4] != b'IDSP':
        return
    version = struct.unpack_from('<i', data, 4)[0]
    nframes = struct.unpack_from('<i', data, 24)[0]
    pos = 36 if version == 1 else 40
    if version == 32:          # sprite32 (rgba) - skip
        return
    n = 0
    for _ in range(nframes):
        group = struct.unpack_from('<i', data, pos)[0]
        pos += 4
        frames = 1
        if group:
            frames = struct.unpack_from('<i', data, pos)[0]
            pos += 4 + 4 * frames
        for _ in range(frames):
            ox, oy, w, h = struct.unpack_from('<iiii', data, pos)
            pos += 16
            yield n, w, h, pos
            pos += w * h
            n += 1
