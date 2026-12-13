"""Replacement for progs/mg1_rune4.mdl (Dimension of the Machine's rune 4,
whose mesh and skin are an inverted pentagram glyph).

The new model is the Quake logo extruded to the same thickness, height and
spin axis as the original rune, with a purple-stone skin in the style of the
other five rune models. Everything is generated here; nothing is copied from
the original except its bounding box and the stone colour sampled from it.
"""
import struct
import numpy as np
from PIL import Image, ImageFilter
import art
import quakefmt as qf

GRID = 36            # logo raster resolution across the model's height
SKIN = 128           # skin is SKIN x SKIN; front uses the top-left half-square

# Quake's normal-table indices for the six axis directions (+x -x +y -y +z -z),
# recovered by averaging face normals over every shipped model.
AXIS_NORMAL = {(1, 0, 0): 52, (-1, 0, 0): 143, (0, 1, 0): 32,
               (0, -1, 0): 104, (0, 0, 1): 5, (0, 0, -1): 84}


def _original_box(data):
    h = struct.unpack_from('<4si3f3ff3fiiiiiiiif', data, 0)
    sc, org = np.array(h[2:5]), np.array(h[5:8])
    sw, sh, nv, nt = h[13:17]
    pos = 84 + 4 + sw * sh + nv * 12 + nt * 16 + 4 + 8 + 16
    v = np.frombuffer(data, np.uint8, nv * 4, pos).reshape(nv, 4)
    xyz = v[:, :3] * sc + org
    return xyz.min(0), xyz.max(0), h[19]          # mins, maxs, flags


def _stone_colour(data, pal):
    """Mean colour of the lit faces in the original skin."""
    i, w, h, off = next(qf.mdl_skins(data))
    idx = np.frombuffer(data, np.uint8, w * h, off)
    rgb = np.array(pal, np.float32)[idx]
    lum = rgb @ np.array([0.3, 0.59, 0.11], np.float32)
    lit = rgb[lum > np.percentile(lum, 70)]
    return lit.mean(0)


def _mesh(mask):
    """Front/back run quads plus merged side walls of a boolean raster.
    Returns a list of faces: (normal, [4 corners as (gx, gy, side)])
    where gx is the column edge, gy the row edge and side is +1 front / -1 back."""
    n_rows, n_cols = mask.shape
    faces = []
    for r in range(n_rows):
        c = 0
        while c < n_cols:
            if not mask[r, c]:
                c += 1
                continue
            c0 = c
            while c < n_cols and mask[r, c]:
                c += 1
            for s in (1, -1):
                faces.append(((s, 0, 0), [(c0, r, s), (c, r, s), (c, r + 1, s), (c0, r + 1, s)]))
    pad = np.pad(mask, 1)
    # horizontal walls: between rows r-1 and r, merged along columns
    for r in range(n_rows + 1):
        for up in (True, False):        # wall facing up (+z) or down (-z)
            c = 0
            while c < n_cols:
                inside = pad[r + 1, c + 1] if up else pad[r, c + 1]
                outside = pad[r, c + 1] if up else pad[r + 1, c + 1]
                if inside and not outside:
                    c0 = c
                    while c < n_cols:
                        i2 = pad[r + 1, c + 1] if up else pad[r, c + 1]
                        o2 = pad[r, c + 1] if up else pad[r + 1, c + 1]
                        if not (i2 and not o2):
                            break
                        c += 1
                    faces.append(((0, 0, 1 if up else -1), [(c0, r, 1), (c, r, 1), (c, r, -1), (c0, r, -1)]))
                else:
                    c += 1
    # vertical walls: between columns c-1 and c, merged along rows
    for c in range(n_cols + 1):
        for left in (True, False):      # wall facing -y (left) or +y (right)
            r = 0
            while r < n_rows:
                inside = pad[r + 1, c + 1] if left else pad[r + 1, c]
                outside = pad[r + 1, c] if left else pad[r + 1, c + 1]
                if inside and not outside:
                    r0 = r
                    while r < n_rows:
                        i2 = pad[r + 1, c + 1] if left else pad[r + 1, c]
                        o2 = pad[r + 1, c] if left else pad[r + 1, c + 1]
                        if not (i2 and not o2):
                            break
                        r += 1
                    faces.append(((0, -1 if left else 1, 0), [(c, r0, 1), (c, r, 1), (c, r, -1), (c, r0, -1)]))
                else:
                    r += 1
    return faces


def _skin(mask_img, colour, pal):
    """Stone skin: front face in the top-left 64x64, back (mirrored) top-right."""
    half = SKIN // 2
    n = art._noise(half, 41)
    base = np.clip(colour[None, None, :] * (0.78 + 0.4 * n[..., None]), 0, 255)
    m = mask_img.resize((half, half), Image.LANCZOS)
    # raised stone face: light from the upper left, rim darkened slightly
    blur = np.asarray(m.filter(ImageFilter.GaussianBlur(2.0)), np.float32) / 255
    gy, gx = np.gradient(blur)
    light = 1.0 + 1.6 * (gx + gy)           # brighter where the face rises toward upper-left edges
    rim = 0.82 + 0.18 * blur
    f = base * (light * rim)[..., None]
    face = Image.fromarray(f.clip(0, 255).astype('uint8'))
    skin = Image.new('RGB', (SKIN, SKIN), tuple(int(v * 0.5) for v in colour))
    skin.paste(face, (0, 0))
    skin.paste(face.transpose(Image.FLIP_LEFT_RIGHT), (half, 0))
    return art.to_indices(skin, pal)


def build(original, pal):
    mins, maxs, flags = _original_box(original)
    colour = _stone_colour(original, pal)
    height = maxs[2] - mins[2]
    side = height                                   # logo drawn in a square
    yc = (mins[1] + maxs[1]) / 2
    x_front, x_back = maxs[0], mins[0]
    z_top = maxs[2]

    mask_img = art.logo_mask((GRID * 4, GRID * 4), 0.95)
    mask = np.asarray(mask_img.resize((GRID, GRID), Image.LANCZOS)) > 110
    faces = _mesh(mask)

    half = SKIN // 2
    verts, sts, tris = [], [], []
    for normal, corners in faces:
        base = len(verts)
        for gx, gy, s in corners:
            y = yc + (gx / GRID - 0.5) * side
            z = z_top - gy / GRID * side
            x = x_front if s > 0 else x_back
            verts.append((x, y, z, AXIS_NORMAL[normal]))
            u = min(gx / GRID, 0.999) * (half - 1)
            v = min(gy / GRID, 0.999) * (half - 1)
            if normal == (-1, 0, 0):
                u = half + (half - 1) - u           # back face reads correctly
            sts.append((0, int(round(u)), int(round(v))))
        # Quake winding: front-facing triangles are clockwise seen from outside,
        # i.e. cross(b-a, c-a) points into the model.
        a, b, c, d = range(base, base + 4)
        P = np.array([v[:3] for v in verts[base:base + 4]])
        nrm = np.cross(P[1] - P[0], P[2] - P[0])
        if np.dot(nrm, normal) > 0:
            tris += [(a, c, b), (a, d, c)]
        else:
            tris += [(a, b, c), (a, c, d)]

    V = np.array([v[:3] for v in verts])
    lo, hi = V.min(0), V.max(0)
    scale = (hi - lo) / 255.0
    scale[scale == 0] = 1e-3
    q = np.clip(np.round((V - lo) / scale), 0, 255).astype(np.uint8)
    radius = float(np.linalg.norm(np.maximum(abs(lo), abs(hi))))

    out = bytearray()
    out += struct.pack('<4si3f3ff3fiiiiiiiif', b'IDPO', 6, *scale, *lo, radius, 0, 0, 0,
                       1, SKIN, SKIN, len(verts), len(tris), 1, 0, flags, float(np.mean(hi - lo)) / 8)
    out += struct.pack('<i', 0) + _skin(mask_img, colour, pal)
    for st in sts:
        out += struct.pack('<3i', *st)
    for t in tris:
        out += struct.pack('<4i', 1, *t)
    out += struct.pack('<i', 0)
    out += bytes([*q.min(0), 0, *q.max(0), 0])
    out += b'quakelogo'.ljust(16, b'\0')
    for (x, y, z, n), qq in zip(verts, q):
        out += bytes([*qq, n])
    return bytes(out), len(verts), len(tris)
