"""Terra's four seals: occult magic circles (demon seals with crosses, a
seven-pointed star and an eye in a triangle) built as level geometry in
maps/bm_sigil1..4_a.bsp (glowing) and _b.bsp (lines of blood), with four
faint copies inside maps/terra3.bsp.

Each seal is rebuilt as a plain shape in the same plane and depth:
    seal 1  yellow trapezoid        seal 2  red Quake logo
    seal 3  blue triangle           seal 4  orange square
The glowing version is the shape's outline (or the whole logo) in a new
full-bright glow texture of that colour; the blood version is a thinner line
of liquid inside it, in a darker shade of the same colour. The copies in
terra3 keep their own texture.

Only the models' faces change. New faces go in the model's own face slots and
the model's face count shrinks to fit them (the slots left over hold copies of
new faces and are never drawn). New vertices, edges, planes, texture mappings
and lightmaps are appended, so the BSP tree, collision, entities and the rest
of the file stay as they are.
"""
import math, struct
import numpy as np

SEALS = {1: ('trapezoid', 'yellow'), 2: ('logo', 'red'), 3: ('triangle', 'blue'), 4: ('square', 'orange')}
SHAPE_NAME = {'trapezoid': 'trapezoid', 'logo': 'Quake logo', 'triangle': 'triangle', 'square': 'square'}

GLOW_WIDTH, LIQUID_WIDTH = 28.0, 12.0      # outline strokes, in map units
LOGO_R, LOGO_INSET = 205.0, 8.0            # logo ring radius; glowing rim around its liquid
GRID = 224.0                               # faces are cut to fit 224 units (lightmap limit is 256)

# full-bright palette ramps (indices 224-254 glow whatever the lighting)
GLOW = {'red': [248, 249, 250, 251], 'yellow': [241, 242, 243, 252],
        'blue': [244, 244, 245, 246], 'orange': [233, 234, 235, 236]}
LIQUID = {'yellow': (215, 175, 30), 'blue': (45, 45, 230), 'orange': (220, 100, 25)}   # red keeps its blood

LUMPS = 15
L_PLANES, L_TEXTURES, L_VERTS, L_TEXINFO, L_FACES, L_LIGHT, L_EDGES, L_SURFEDGES, L_MODELS = 1, 2, 3, 6, 7, 8, 12, 13, 14


# ---------------------------------------------------------------- 2D geometry

def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _area(P):
    return 0.5 * sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P)))


def _ccw(P):
    return list(P) if _area(P) > 0 else list(P)[::-1]


def _dedupe(P, eps=1e-9):
    out = []
    for p in P:
        if not out or abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps:
            out.append(p)
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) <= eps and abs(out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def _clip(P, n, c):
    """The part of convex polygon P where n.p <= c."""
    out = []
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        da = n[0] * a[0] + n[1] * a[1] - c
        db = n[0] * b[0] + n[1] * b[1] - c
        if da <= 0:
            out.append(a)
        if (da < 0 < db) or (db < 0 < da):
            t = da / (da - db)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return _dedupe(out)


def _edge_line(a, b, d=0.0):
    """Outward normal of CCW edge a->b and the offset c of its line n.p = c (moved out by d)."""
    ex, ey = b[0] - a[0], b[1] - a[1]
    L = math.hypot(ex, ey)
    n = (ey / L, -ex / L)
    return n, n[0] * a[0] + n[1] * a[1] + d


def _offset(P, d):
    """Mitred offset of a convex CCW polygon (outward for d > 0)."""
    out = []
    for i in range(len(P)):
        n1, c1 = _edge_line(P[i - 1], P[i], d)
        n2, c2 = _edge_line(P[i], P[(i + 1) % len(P)], d)
        det = n1[0] * n2[1] - n1[1] * n2[0]
        out.append(((c1 * n2[1] - n1[1] * c2) / det, (n1[0] * c2 - c1 * n2[0]) / det))
    return out


def _outline(P, width):
    """A closed convex polygon's outline of the given stroke width, as convex quads."""
    P = _ccw(P)
    o, i_ = _offset(P, width / 2), _offset(P, -width / 2)
    n = len(P)
    return [[o[k], o[(k + 1) % n], i_[(k + 1) % n], i_[k]] for k in range(n)]


def _triangulate(P):
    """Ear-clipping triangulation of a simple CCW polygon (index triples)."""
    idx = list(range(len(P)))
    tris = []
    while len(idx) > 3:
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = P[i0], P[i1], P[i2]
            if _cross(a, b, c) <= 1e-9:
                continue
            if any(_cross(a, b, P[j]) >= 0 and _cross(b, c, P[j]) >= 0 and _cross(c, a, P[j]) >= 0
                   for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append([i0, i1, i2])
            idx.pop(k)
            break
        else:
            raise ValueError('could not triangulate the shape')
    tris.append(idx)
    return tris


def _convex(P, eps=1e-7):
    return all(_cross(P[k - 2], P[k - 1], P[k]) >= -eps for k in range(len(P)))


def _decompose(P):
    """A simple CCW polygon as a few convex pieces (Hertel-Mehlhorn: merge
    the triangles of a triangulation while the result stays convex)."""
    polys = _triangulate(P)
    merged = True
    while merged:
        merged = False
        owner = {}
        for pi, poly in enumerate(polys):
            for k in range(len(poly)):
                owner[(poly[k], poly[(k + 1) % len(poly)])] = pi
        for (a, b), pi in owner.items():
            pj = owner.get((b, a))
            if pj is None:
                continue
            A, B = polys[pi], polys[pj]
            ka, kb = A.index(b), B.index(a)
            ring = A[ka:] + A[:ka]                 # starts at b, ends at a
            ring2 = B[kb:] + B[:kb]                # starts at a, ends at b
            cand = ring[:-1] + ring2[:-1]
            if _convex([P[i] for i in cand]):
                polys[pi] = cand
                del polys[pj]
                merged = True
                break
    return [[P[i] for i in poly] for poly in polys]


def _simplify(P, eps=1e-6):
    """Drop repeated and collinear vertices."""
    P = _dedupe(P)
    changed = True
    while changed and len(P) > 3:
        changed = False
        for k in range(len(P)):
            if abs(_cross(P[k - 1], P[k], P[(k + 1) % len(P)])) <= eps:
                del P[k]
                changed = True
                break
    return P


def _logo_parts(R, slices=240):
    """The Quake logo (as art.logo_mask draws it) at ring radius R as
    overlapping convex parts: ring slices, nail, nail head. Centred on its
    bounding box, y up."""
    cy, r_in, gap = 0.16, 0.78, math.radians(38)
    th = np.linspace(math.pi / 2 + gap, math.pi / 2 - gap + 2 * math.pi, slices + 1)

    def t_in(a):                       # where a ray from the ring's centre meets the inner circle
        dc = math.sin(a) * cy
        return dc + math.sqrt(dc * dc - (cy * cy - r_in * r_in))
    parts = []
    for a, b in zip(th[:-1], th[1:]):
        ta, tb = t_in(a), t_in(b)
        parts.append([(ta * math.cos(a), ta * math.sin(a)), (tb * math.cos(b), tb * math.sin(b)),
                      (math.cos(b), math.sin(b)), (math.cos(a), math.sin(a))])
    parts.append([(-0.085, 0.30), (0.085, 0.30), (0.05, -0.9), (0.0, -1.36), (-0.05, -0.9)])
    parts.append([(-0.30, 0.34), (0.30, 0.34), (0.0, -0.04)])
    mid = (math.cos(gap) - 1.36) / 2   # top of the ring's opening and the nail's tip
    return [[(x * R, (y - mid) * R) for x, y in p] for p in parts]


def _logo_outline(R, inset=0.0, px=4.0):
    """The logo's outline as simple CCW polygons (one per separate part),
    shrunk by `inset` units; drawn at px pixels per unit and traced."""
    import cv2
    parts = _logo_parts(R)
    ext = max(max(abs(x), abs(y)) for p in parts for x, y in p) + 4
    S = int(2 * ext * px) + 8
    m = np.zeros((S, S), np.uint8)
    for p in parts:
        pts = np.array([[round((S / 2 + x * px) * 16), round((S / 2 - y * px) * 16)] for x, y in p], np.int32)
        cv2.fillPoly(m, [pts], 255, lineType=cv2.LINE_8, shift=4)
    if inset:
        r = int(round(inset * px))
        m = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    contours, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    for c, h in zip(contours, hier[0]):
        if h[3] >= 0:
            raise ValueError('logo outline has a hole')
        if cv2.contourArea(c) < (6 * px) ** 2:
            continue
        c = cv2.approxPolyDP(c, 0.6 * px, True)[:, 0, :]
        poly = []
        for x, y in c:                 # drop points closer than a unit to the last one kept
            p = ((x - S / 2) / px, (S / 2 - y) / px)
            if not poly or math.hypot(p[0] - poly[-1][0], p[1] - poly[-1][1]) >= 1.0:
                poly.append(p)
        if math.hypot(poly[0][0] - poly[-1][0], poly[0][1] - poly[-1][1]) < 1.0:
            poly.pop()
        out.append(_simplify(_ccw(poly)))
    return out


def _equilateral(circumradius):
    pts = [(circumradius * math.cos(math.radians(a)), circumradius * math.sin(math.radians(a))) for a in (210, 330, 90)]
    lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
    return [(x, y - (lo + hi) / 2) for x, y in pts]


SHAPES = {
    'trapezoid': [(-205.0, -150.0), (205.0, -150.0), (110.0, 150.0), (-110.0, 150.0)],
    'triangle': _equilateral(232.0),
    'square': [(-185.0, -185.0), (185.0, -185.0), (185.0, 185.0), (-185.0, 185.0)],
}


def pieces_for(shape, liquid):
    """Convex 2D pieces (units, centred on the seal) for one layer of a seal.
    Neighbouring pieces share whole edges and never overlap."""
    if shape == 'logo':
        return [q for poly in _logo_outline(LOGO_R, LOGO_INSET if liquid else 0.0) for q in _decompose(poly)]
    return _outline(SHAPES[shape], LIQUID_WIDTH if liquid else GLOW_WIDTH)


def _cut(P, ax, c):
    """Split convex P at the line p[ax] == c; the crossing points are worked
    out the same way from both sides of a shared edge."""
    lo, hi = [], []
    n = len(P)
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        (lo if a[ax] <= c else hi).append(a)
        if a[ax] == c:
            hi.append(a)
        if (a[ax] < c < b[ax]) or (b[ax] < c < a[ax]):
            p, q = (a, b) if a < b else (b, a)
            t = (c - p[ax]) / (q[ax] - p[ax])
            x = (c, p[1] + t * (q[1] - p[1])) if ax == 0 else (p[0] + t * (q[0] - p[0]), c)
            lo.append(x)
            hi.append(x)
    return [part for part in (_dedupe(lo), _dedupe(hi)) if len(part) >= 3 and abs(_area(part)) > 1e-6]


def _grid_offset(vals, step):
    """Where to put grid lines so they stay clear of every vertex."""
    vals = np.asarray(vals)
    best, where = -1.0, 0.0
    for off in np.arange(0.0, step, 0.25):
        r = np.mod(vals - off, step)
        d = float(np.minimum(r, step - r).min())
        if d > best:
            best, where = d, off
    return where


def _grid(pieces, step=GRID):
    """Cut every piece along shared grid lines so none is more than `step`
    across; neighbours are cut at the same points (no cracks)."""
    for ax in (0, 1):
        off = _grid_offset([p[ax] for P in pieces for p in P], step)
        out = []
        for P in pieces:
            vals = [p[ax] for p in P]
            k = math.floor((min(vals) - off) / step) + 1
            cur = [P]
            while off + k * step < max(vals):
                c = off + k * step
                nxt = []
                for Q in cur:
                    if min(p[ax] for p in Q) < c < max(p[ax] for p in Q):
                        halves = _cut(Q, ax, c)
                        out.extend(h for h in halves if max(p[ax] for p in h) <= c)
                        nxt.extend(h for h in halves if max(p[ax] for p in h) > c)
                    else:
                        nxt.append(Q)
                cur = nxt
                k += 1
            out.extend(cur)
        pieces = out
    return pieces


def _key(p):
    return (round(p[0], 4), round(p[1], 4))


def _boundary(pieces):
    """Edges of the pieces that no other piece shares (the shape's outline)."""
    edges = {}
    for P in pieces:
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            edges[(_key(a), _key(b))] = (a, b)
    return [ab for (ka, kb), ab in edges.items() if (kb, ka) not in edges]


# ---------------------------------------------------------------- BSP file

class Bsp:
    def __init__(self, data):
        self.magic = data[:4]
        self.big = self.magic == b'BSP2'
        if not self.big and struct.unpack_from('<i', data)[0] != 29:
            raise ValueError('not a BSP29/BSP2 file')
        hdr = [struct.unpack_from('<ii', data, 4 + 8 * i) for i in range(LUMPS)]
        end = max(o + l for o, l in hdr)
        if len(data) > (end + 3) & ~3:
            raise ValueError('has extra (BSPX) data')
        self.order = sorted(range(LUMPS), key=lambda i: hdr[i][0])
        self.lump = [bytearray(data[o:o + l]) for o, l in hdr]
        self.FACE = struct.Struct('<iiiii4Bi' if self.big else '<HHiHH4Bi')
        self.EDGE = struct.Struct('<II' if self.big else '<HH')

    def count(self, lump, size):
        return len(self.lump[lump]) // size

    def face(self, i):
        return list(self.FACE.unpack_from(self.lump[L_FACES], i * self.FACE.size))

    def set_face(self, i, f):
        self.FACE.pack_into(self.lump[L_FACES], i * self.FACE.size, *f)

    def model(self, m):
        return struct.unpack_from('<9f7i', self.lump[L_MODELS], m * 64)

    def set_numfaces(self, m, n):
        struct.pack_into('<i', self.lump[L_MODELS], m * 64 + 60, n)

    def nmodels(self):
        return len(self.lump[L_MODELS]) // 64

    def face_points(self, f):
        pts = []
        for k in range(f[3]):
            se = struct.unpack_from('<i', self.lump[L_SURFEDGES], (f[2] + k) * 4)[0]
            v0, v1 = self.EDGE.unpack_from(self.lump[L_EDGES], abs(se) * self.EDGE.size)
            pts.append(struct.unpack_from('<3f', self.lump[L_VERTS], (v0 if se >= 0 else v1) * 12))
        return np.array(pts)

    def plane(self, i):
        return struct.unpack_from('<4fi', self.lump[L_PLANES], i * 20)

    def texinfo(self, i):
        return struct.unpack_from('<8f2i', self.lump[L_TEXINFO], i * 40)

    def texture_name(self, miptex):
        t = self.lump[L_TEXTURES]
        o = struct.unpack_from('<i', t, 4 + 4 * miptex)[0]
        return bytes(t[o:o + 16]).split(b'\0')[0].decode('latin-1')

    def face_texture(self, f):
        return self.texture_name(self.texinfo(f[4])[8])

    def write(self):
        out = bytearray(4 + 8 * LUMPS)
        out[:4] = self.magic
        for i in self.order:
            while len(out) % 4:
                out.append(0)
            struct.pack_into('<ii', out, 4 + 8 * i, len(out), len(self.lump[i]))
            out += self.lump[i]
        return bytes(out)


def _newell(P):
    n = np.zeros(3)
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n += ((a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1]))
    return n


# qbsp's texture projection axes: (normal, s, t)
BASEAXIS = [((0, 0, 1), (1, 0, 0), (0, -1, 0)), ((0, 0, -1), (1, 0, 0), (0, -1, 0)),
            ((1, 0, 0), (0, 1, 0), (0, 0, -1)), ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
            ((0, 1, 0), (1, 0, 0), (0, 0, -1)), ((0, -1, 0), (1, 0, 0), (0, 0, -1))]
NOT_DRAWN = ('skip', 'clip', 'trigger', 'hint', 'hintskip')


def _texaxes(n):
    best = max(range(6), key=lambda i: float(np.dot(n, BASEAXIS[i][0])))   # first best, as qbsp does
    return BASEAXIS[best][1], BASEAXIS[best][2]


def model_frame(bsp, m):
    """(first face, face count, thin axis, depth range, centre) of model m,
    measured over its drawn faces."""
    md = bsp.model(m)
    first, num = md[14], md[15]
    pts = [bsp.face_points(f) for f in (bsp.face(i) for i in range(first, first + num))
           if bsp.face_texture(f).lower() not in NOT_DRAWN]
    if not pts:
        raise ValueError(f'model {m} has no drawn faces')
    pts = np.concatenate(pts)
    lo, hi = pts.min(0), pts.max(0)
    axis = int(np.argmin(hi - lo))
    return first, num, axis, (float(lo[axis]), float(hi[axis])), (lo + hi) / 2


def signature(bsp, m):
    """The model's vertices flattened onto its plane, as a set of points on a 4-unit grid."""
    first, num, axis, _, centre = model_frame(bsp, m)
    h = 1 if axis == 0 else 0
    pts = np.concatenate([bsp.face_points(bsp.face(i)) for i in range(first, first + num)])
    return {(int(round((p[h] - centre[h]) / 4)), int(round((p[2] - centre[2]) / 4))) for p in pts}


def similarity(a, b):
    """How alike two signatures are (0..1), allowing for a mirror image."""
    mirrored = {(-x, y) for x, y in b}
    return max(len(a & s) / max(1, len(a | s)) for s in (b, mirrored))


def _light_level(bsp, lit, faces):
    """Median lightmap value (and .lit colour) over the given faces."""
    light = bsp.lump[L_LIGHT]
    vals, rgb = [], []
    for f in faces:
        if f[9] < 0 or f[5] == 255:
            continue
        vals.append(bytes(light[f[9]:f[9] + 16]))
        if lit is not None:
            rgb.append(np.frombuffer(bytes(lit[8 + 3 * f[9]:8 + 3 * f[9] + 48]), np.uint8).reshape(-1, 3))
    v = int(np.median(np.frombuffer(b''.join(vals), np.uint8))) if vals else 128
    c = tuple(int(x) for x in np.median(np.concatenate(rgb), 0)) if rgb else (v, v, v)
    return v, c


def rebuild(bsp, lit, m, pieces):
    """Replace model m's faces with the 2D convex pieces extruded through its
    depth (bsp is changed in place). Returns (new .lit bytes or None, faces)."""
    if lit is not None and len(lit) != 8 + 3 * len(bsp.lump[L_LIGHT]):
        raise ValueError('.lit file does not match the map')
    first, num, axis, (lo, hi), centre = model_frame(bsp, m)
    h = 1 if axis == 0 else 0
    drawn = [bsp.face(i) for i in range(first, first + num)]
    drawn = [f for f in drawn if bsp.face_texture(f).lower() not in NOT_DRAWN]
    tmpl = max(drawn, key=lambda f: sum(g[4] == f[4] for g in drawn))      # the most used texture mapping
    ti = bsp.texinfo(tmpl[4])
    lightmapped = tmpl[9] >= 0 and tmpl[5] != 255
    # does this file wind faces clockwise or anticlockwise around their normals?
    votes = 0
    for f in drawn[:80]:
        pl = bsp.plane(f[0])
        n = np.array(pl[:3]) * (-1 if f[1] else 1)
        votes += 1 if float(np.dot(_newell(bsp.face_points(f)), n)) > 0 else -1
    wind = votes > 0
    light = _light_level(bsp, lit, drawn) if lightmapped else None

    def to3(u, v, w):
        p = [0.0, 0.0, 0.0]
        p[axis], p[h], p[2] = w, float(centre[h]) + u, float(centre[2]) + v
        return np.array(p)

    def dir3(du, dv, dw=0.0):
        p = [0.0, 0.0, 0.0]
        p[axis], p[h], p[2] = dw, du, dv
        return np.array(p)

    pieces = _grid(pieces)
    polys = [([to3(u, v, hi) for u, v in P], dir3(0, 0, 1)) for P in pieces]
    polys += [([to3(u, v, lo) for u, v in P], dir3(0, 0, -1)) for P in pieces]
    for a, b in _boundary(pieces):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        polys.append(([to3(a[0], a[1], lo), to3(b[0], b[1], lo), to3(b[0], b[1], hi), to3(a[0], a[1], hi)],
                      dir3((b[1] - a[1]) / L, -(b[0] - a[0]) / L)))
    if len(polys) > num:
        raise ValueError(f'model {m}: new shape needs {len(polys)} faces, only {num} slots')

    planes, texinfos, verts = {}, {}, {}
    nplanes, nverts = bsp.count(L_PLANES, 20), bsp.count(L_VERTS, 12)
    ntex, nedges = bsp.count(L_TEXINFO, 40), bsp.count(L_EDGES, bsp.EDGE.size)
    nsurf = bsp.count(L_SURFEDGES, 4)
    lit = bytearray(lit) if lit is not None else None
    records = []
    for pts, n in polys:
        if (float(np.dot(_newell(pts), n)) > 0) != wind:
            pts = pts[::-1]
        # the plane as qbsp stores it: its main axis points the positive way
        ax = int(np.argmax(np.abs(n)))
        pn, side = n.copy(), 0
        if pn[ax] < 0:
            pn, side = -pn, 1
        ptype = ax if abs(abs(n[ax]) - 1) < 1e-9 else 3 + ax
        dist = float(np.dot(pn, pts[0]))
        pk = (tuple(np.round(pn, 6)), round(dist, 4))
        if pk not in planes:
            planes[pk] = nplanes + len(planes)
            bsp.lump[L_PLANES] += struct.pack('<4fi', *pn, dist, ptype)
        tk = _texaxes(n)
        if tk not in texinfos:
            texinfos[tk] = ntex + len(texinfos)
            bsp.lump[L_TEXINFO] += struct.pack('<8f2i', *tk[0], 0.0, *tk[1], 0.0, ti[8], ti[9])
        first_edge = nsurf
        for k in range(len(pts)):
            ids = []
            for p in (pts[k], pts[(k + 1) % len(pts)]):
                vk = tuple(round(float(c), 4) for c in p)
                if vk not in verts:
                    verts[vk] = nverts + len(verts)
                    bsp.lump[L_VERTS] += struct.pack('<3f', *p)
                ids.append(verts[vk])
            bsp.lump[L_EDGES] += bsp.EDGE.pack(*ids)
            bsp.lump[L_SURFEDGES] += struct.pack('<i', nedges)
            nedges += 1
            nsurf += 1
        lightofs, styles = -1, (255, 255, 255, 255)
        if lightmapped:
            size = 1
            for axv in tk:
                vals = [float(np.dot(p, axv)) for p in pts]
                ext = (math.ceil(max(vals) / 16) - math.floor(min(vals) / 16)) * 16
                if ext > 256:
                    raise ValueError(f'model {m}: face too big for a lightmap ({ext})')
                size *= ext // 16 + 2                    # one spare row/column of samples
            lightofs = len(bsp.lump[L_LIGHT])
            bsp.lump[L_LIGHT] += bytes([light[0]]) * size
            if lit is not None:
                lit += bytes(light[1]) * size
            styles = (0, 255, 255, 255)
        records.append([planes[pk], side, first_edge, len(pts), texinfos[tk], *styles, lightofs])
    if not bsp.big and (len(verts) + nverts > 65535 or len(planes) + nplanes > 65535
                        or len(texinfos) + ntex > 65535):
        raise ValueError('map is too full for more geometry')
    # the model now draws only the new faces; the slots after them are left
    # holding copies of them (valid, never drawn)
    for i in range(num):
        bsp.set_face(first + i, records[i % len(records)])
    bsp.set_numfaces(m, len(records))
    return (bytes(lit) if lit is not None else None), len(records)


# ---------------------------------------------------------------- textures

def _miptex(bsp, name):
    t = bsp.lump[L_TEXTURES]
    n = struct.unpack_from('<i', t, 0)[0]
    for o in struct.unpack_from(f'<{n}i', t, 4):
        if o >= 0 and bytes(t[o:o + 16]).split(b'\0')[0].decode('latin-1').lower() == name.lower():
            w, hh = struct.unpack_from('<2I', t, o + 16)
            mips = struct.unpack_from('<4I', t, o + 24)
            return [(o + mips[k], w >> k, hh >> k) for k in range(4)]
    return None


def _noise(h, w, seed):
    """Smooth tileable noise in 0..1."""
    import cv2
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w))
    for sigma, amp in ((min(h, w) / 6, 1.0), (min(h, w) / 16, 0.6), (1.2, 0.3)):
        pad = int(3 * sigma) + 2
        r = np.pad(rng.standard_normal((h, w)), pad, mode='wrap')
        b = cv2.GaussianBlur(r, (0, 0), sigma)[pad:pad + h, pad:pad + w]
        acc += amp * b / b.std()
    return (acc - acc.min()) / (acc.max() - acc.min())


def glow_texture(bsp, name, colour, seed=11):
    """Repaint a texture as a clean full-bright glow of the given colour."""
    mips = _miptex(bsp, name)
    if not mips:
        return False
    ramp = np.array(GLOW[colour], np.uint8)
    o, w, hh = mips[0]
    v = _noise(hh, w, seed)
    for k, (o, w, hh) in enumerate(mips):
        f = 1 << k
        vk = v.reshape(hh, f, w, f).mean((1, 3)) if f > 1 else v
        idx = np.clip((vk * len(ramp)).astype(int), 0, len(ramp) - 1)
        bsp.lump[L_TEXTURES][o:o + w * hh] = ramp[idx].tobytes()
    return True


def liquid_texture(bsp, name, colour, pal):
    """Recolour a liquid texture, keeping its pattern and shading."""
    mips = _miptex(bsp, name)
    if not mips or colour not in LIQUID:
        return False
    P = np.array(pal[:224], float)                   # no full-brights in a liquid
    lum = P @ (0.3, 0.59, 0.11)
    o, w, hh = mips[0]
    used = np.unique(np.frombuffer(bytes(bsp.lump[L_TEXTURES][o:o + w * hh]), np.uint8))
    lo, hi = lum[used].min(), max(lum[used].max(), lum[used].min() + 1)
    lut = np.arange(256, dtype=np.uint8)
    target = np.array(LIQUID[colour], float)
    for i in used:
        want = target * (0.35 + 0.65 * (lum[i] - lo) / (hi - lo))
        lut[i] = int(np.argmin(((P - want) ** 2).sum(1)))
    for o, w, hh in mips:
        px = np.frombuffer(bytes(bsp.lump[L_TEXTURES][o:o + w * hh]), np.uint8)
        bsp.lump[L_TEXTURES][o:o + w * hh] = lut[px].tobytes()
    return True


# ---------------------------------------------------------------- build

def build(read, names, current, pal):
    """Rebuilt seal files for a game, as (files, log lines).

    read(name) gives a file from the game's own paks, names is the set of its
    file names (lower case) and current maps names to already-patched files."""
    seals = {n: (f'maps/bm_sigil{n}_a.bsp', f'maps/bm_sigil{n}_b.bsp') for n in SEALS
             if f'maps/bm_sigil{n}_a.bsp' in names and f'maps/bm_sigil{n}_b.bsp' in names}
    files, log = [], []
    if not seals:
        return files, log
    get = lambda n: current.get(n) or read(n)
    lit_of = lambda n: (n[:-4] + '.lit') if (n[:-4] + '.lit') in names else None
    sigs = {}
    for n, (fa, fb) in sorted(seals.items()):
        shape, colour = SEALS[n]
        for liquid, fname in ((False, fa), (True, fb)):
            bsp = Bsp(get(fname))
            if not liquid:
                sigs[n] = signature(bsp, 0)
            lname = lit_of(fname)
            lit0 = read(lname) if lname else None
            lit, nf = rebuild(bsp, lit0, 0, pieces_for(shape, liquid))
            tex = bsp.face_texture(bsp.face(bsp.model(0)[14]))
            if liquid:
                liquid_texture(bsp, tex, colour, pal)
            else:
                glow_texture(bsp, tex, colour)
            files.append((fname, bsp.write()))
            if lit != lit0:
                files.append((lname, lit))
            log.append(f'{fname}: seal {n} -> {colour} {SHAPE_NAME[shape]} '
                       f'({"liquid" if liquid else "glowing"} version, {nf} faces)')
    # copies of the seals built into other maps (terra3 has four)
    for name in sorted(names):
        if not (name.startswith('maps/') and name.endswith('.bsp')) or name.startswith('maps/bm_sigil'):
            continue
        try:
            bsp = Bsp(get(name))
        except ValueError:
            continue
        hits = {}
        for m in range(1, bsp.nmodels()):
            if not 200 <= bsp.model(m)[15] <= 5000:
                continue
            try:
                first, num, axis, (lo, hi), centre = model_frame(bsp, m)
            except ValueError:
                continue
            if hi - lo > 8:
                continue
            score, n = max((similarity(signature(bsp, m), s), n) for n, s in sigs.items())
            if score >= 0.5:
                hits[m] = n
        if not hits:
            continue
        lname = lit_of(name)
        lit = lit0 = read(lname) if lname else None
        for m, n in sorted(hits.items()):
            shape, colour = SEALS[n]
            lit, nf = rebuild(bsp, lit, m, pieces_for(shape, False))
            log.append(f'{name}#*{m}: copy of seal {n} -> {SHAPE_NAME[shape]} ({nf} faces)')
        files.append((name, bsp.write()))
        if lit != lit0:
            files.append((lname, lit))
    return files, log
