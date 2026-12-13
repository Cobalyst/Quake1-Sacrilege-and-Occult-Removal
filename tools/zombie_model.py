"""Crucified zombies: arms raised straight up instead of spread out.

The zombies hung on walls (monster_zombie with the Crucified flag: a
decoration that moans and twitches, in every episode and expansion) play the
cruc_* frames of progs/zombie.mdl, and of the enhanced model
(progs/zombie.md5mesh + .md5anim) when that is switched on. Their spread arms
make the cross. Here each arm is turned about its shoulder, in the plane of
the wall, until it points straight up (its small twitch is kept), and the tops
of the shoulders follow a little. An arm that already hangs down (the end of
Dissolution of Eternity's escape from the wall) is left alone, and every other
frame of the model is unchanged.

The enhanced model has a skeleton, so its arm bones are turned. The classic
model only stores vertex positions per frame: each vertex borrows the bone
weights of the nearest enhanced-model vertices in the same frames and moves
with the turned bones.
"""
import re, struct
import numpy as np

MDL, MESH, ANIM = 'progs/zombie.mdl', 'progs/zombie.md5mesh', 'progs/zombie.md5anim'
TARGET = 86.0       # degrees above horizontal: straight up, leaning out a touch
MEAN = 31.0         # the arms' usual angle in the original frames
TWITCH = 0.5        # how much of each frame's own arm movement is kept
SHOULDER = 0.35     # how far the tops of the shoulders turn with the arm
# per side: upper arm, lower arm, hand, collar (shoulder top) bones, and
# which way about +X raises that arm
SIDES = {'R': ('upper_arm_R', 'lower_arm_R', 'hand_R', 'collar_R', -1.0),
         'L': ('upper_arm_L', 'lower_arm_L', 'hand_L', 'collar_L', 1.0)}
NUM = r'(-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)'


# ---------------------------------------------------------------- quaternions (x, y, z, w)

def _qfull(xyz):
    xyz = np.asarray(xyz, float)
    w = -np.sqrt(np.maximum(1.0 - (xyz ** 2).sum(-1), 0))        # MD5 stores w <= 0
    return np.concatenate([xyz, w[..., None]], -1)


def _qmul(a, b):
    av, aw, bv, bw = a[..., :3], a[..., 3:], b[..., :3], b[..., 3:]
    return np.concatenate([aw * bv + bw * av + np.cross(av, bv), aw * bw - (av * bv).sum(-1, keepdims=True)], -1)


def _qconj(q):
    return np.concatenate([-q[..., :3], q[..., 3:]], -1)


def _qrot(q, v):
    u, w = q[..., :3], q[..., 3:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def _qx(deg):
    a = np.radians(deg) / 2
    return np.array([np.sin(a), 0.0, 0.0, np.cos(a)])


def _rot_x(deg):
    a = np.radians(deg)
    return np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])


# ---------------------------------------------------------------- MD5

def _block(text, head):
    i = text.index(head)
    return text[text.index('{', i) + 1:text.index('}', i)]


class Md5Mesh:
    def __init__(self, data):
        text = data.decode('latin-1')
        self.names, self.parents = [], []
        for m in re.finditer(r'"([^"]+)"\s+(-?\d+)\s+\(', _block(text, 'joints')):
            self.names.append(m.group(1))
            self.parents.append(int(m.group(2)))
        meshes = re.findall(r'mesh\s*\{', text)
        if len(meshes) != 1:
            raise ValueError(f'{len(meshes)} meshes in the enhanced zombie (expected 1)')
        verts = re.findall(r'vert\s+\d+\s+\(\s*' + NUM + r'\s+' + NUM + r'\s*\)\s+(\d+)\s+(\d+)', text)
        weights = re.findall(r'weight\s+\d+\s+(\d+)\s+' + NUM + r'\s+\(\s*' + r'\s+'.join([NUM] * 3) + r'\s*\)', text)
        if not verts or not weights:
            raise ValueError('enhanced zombie mesh not understood')
        self.wjoint = np.array([int(w[0]) for w in weights])
        self.wbias = np.array([float(w[1]) for w in weights])
        self.wpos = np.array([[float(c) for c in w[2:5]] for w in weights])
        self.wvert = np.zeros(len(weights), int)
        for i, (_, _, start, count) in enumerate(verts):
            self.wvert[int(start):int(start) + int(count)] = i
        self.nverts = len(verts)

    def skin(self, gp, gq):
        p = gp[self.wjoint] + _qrot(gq[self.wjoint], self.wpos)
        out = np.zeros((self.nverts, 3))
        np.add.at(out, self.wvert, p * self.wbias[:, None])
        return out

    def weights(self):
        """vertex x joint matrix of skinning weights"""
        w = np.zeros((self.nverts, len(self.names)))
        np.add.at(w, (self.wvert, self.wjoint), self.wbias)
        return w


class Md5Anim:
    def __init__(self, data):
        self.text = data.decode('latin-1')
        self.hier = [(n, int(p), int(f), int(s)) for n, p, f, s in
                     re.findall(r'"([^"]+)"\s+(-?\d+)\s+(\d+)\s+(\d+)', _block(self.text, 'hierarchy'))]
        self.base = np.array([float(x) for x in re.findall(NUM, _block(self.text, 'baseframe'))]).reshape(-1, 6)
        self.frames = {int(m.group(1)): np.array([float(x) for x in re.findall(NUM, m.group(2))])
                       for m in re.finditer(r'frame\s+(\d+)\s*\{([^}]*)\}', self.text)}
        self.nframes = int(re.search(r'numFrames\s+(\d+)', self.text).group(1))
        if len(self.base) != len(self.hier) or len(self.frames) != self.nframes:
            raise ValueError('enhanced zombie animation not understood')
        self.names = [h[0] for h in self.hier]

    def local(self, f):
        out = self.base.copy()
        comps = self.frames[f]
        for j, (_, _, flags, start) in enumerate(self.hier):
            k = 0
            for c in range(6):
                if flags & (1 << c):
                    out[j, c] = comps[start + k]
                    k += 1
        return out

    def globals(self, loc):
        gp, gq = np.zeros((len(self.hier), 3)), np.zeros((len(self.hier), 4))
        for j, (_, p, _, _) in enumerate(self.hier):
            lq = _qfull(loc[j, 3:])
            if p < 0:
                gp[j], gq[j] = loc[j, :3], lq
            else:
                gp[j] = gp[p] + _qrot(gq[p], loc[j, :3])
                gq[j] = _qmul(gq[p], lq)
        return gp, gq

    def write(self, new_local, bounds):
        """new_local: {frame: per-joint local (pos, quat xyz)}; bounds: {frame: (mins, maxs)}"""
        text = self.text
        nl = '\r\n' if '\r\n' in text else '\n'

        def frame_text(f):
            loc, rows = new_local[f], []
            for j, (_, _, flags, _) in enumerate(self.hier):
                rows.append(' '.join(f'{loc[j, c]:.10f}' for c in range(6) if flags & (1 << c)))
            return f'frame {f} {{{nl}' + ''.join(f'  {r}{nl}' for r in rows if r) + '}'

        def sub_frame(m):
            f = int(m.group(1))
            return frame_text(f) if f in new_local else m.group(0)
        text = re.sub(r'frame\s+(\d+)\s*\{[^}]*\}', sub_frame, text)
        i = text.index('bounds')
        a, b = text.index('{', i) + 1, text.index('}', i)
        lines = text[a:b].split('\n')
        rows = [k for k, line in enumerate(lines) if line.strip()]
        if len(rows) != self.nframes:
            raise ValueError('enhanced zombie bounds not understood')
        for f, (lo, hi) in bounds.items():
            end = '\r' if lines[rows[f]].endswith('\r') else ''
            lines[rows[f]] = ('  ( ' + ' '.join(f'{v:.10f}' for v in lo) + ' ) ( '
                              + ' '.join(f'{v:.10f}' for v in hi) + ' )' + end)
        return (text[:a] + '\n'.join(lines) + text[b:]).encode('latin-1')


# ---------------------------------------------------------------- MDL

class Mdl:
    HEADER = struct.Struct('<4si3f3ff3fiiiiiiiif')

    def __init__(self, data):
        if data[:4] != b'IDPO' or struct.unpack_from('<i', data, 4)[0] != 6:
            raise ValueError('not a Quake model')
        self.data = bytearray(data)
        h = self.HEADER.unpack_from(data, 0)
        self.scale, self.origin, self.radius = np.array(h[2:5]), np.array(h[5:8]), h[8]
        nskins, sw, sh, self.nv, self.nt, nframes = h[12:18]
        o = self.HEADER.size
        for _ in range(nskins):
            if struct.unpack_from('<i', data, o)[0] == 0:
                o += 4 + sw * sh
            else:
                k = struct.unpack_from('<i', data, o + 4)[0]
                o += 8 + 4 * k + k * sw * sh
        o += self.nv * 12
        self.tris = np.array(struct.unpack_from(f'<{self.nt * 4}i', data, o)).reshape(-1, 4)[:, 1:]
        o += self.nt * 16
        self.frames, self.groups = [], []     # frames: (name, bbox offset); groups: (bbox offset, [frame ids])
        for _ in range(nframes):
            kind = struct.unpack_from('<i', data, o)[0]
            o += 4
            if kind == 0:
                self.frames.append((data[o + 8:o + 24].split(b'\0')[0].decode('latin-1'), o))
                o += 24 + self.nv * 4
            else:
                k = struct.unpack_from('<i', data, o)[0]
                group = (o + 4, list(range(len(self.frames), len(self.frames) + k)))
                o += 12 + 4 * k
                for _ in range(k):
                    self.frames.append((data[o + 8:o + 24].split(b'\0')[0].decode('latin-1'), o))
                    o += 24 + self.nv * 4
                self.groups.append(group)
        if o != len(data):
            raise ValueError('model size does not add up')
        self.names = [f[0] for f in self.frames]

    def raw(self, i):
        o = self.frames[i][1] + 24
        return np.frombuffer(bytes(self.data[o:o + self.nv * 4]), np.uint8).reshape(-1, 4)

    def verts(self, i):
        return self.raw(i)[:, :3] * self.scale + self.origin

    def normal_table(self):
        """Direction of each light-normal index, estimated from this model's
        own frames (the average surface normal of the vertices that use it).
        Missing indices are NaN."""
        acc, cnt, sign = np.zeros((256, 3)), np.zeros(256), 0.0
        for i in range(len(self.frames)):
            v = self.verts(i)
            fn = np.cross(v[self.tris[:, 1]] - v[self.tris[:, 0]], v[self.tris[:, 2]] - v[self.tris[:, 0]])
            vn = np.zeros_like(v)
            for k in range(3):
                np.add.at(vn, self.tris[:, k], fn)
            vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
            if not sign:            # which winding points out of the body
                sign = 1.0 if (vn * (v - v.mean(0))).sum() > 0 else -1.0
            idx = self.raw(i)[:, 3]
            np.add.at(acc, idx, vn * sign)
            np.add.at(cnt, idx, 1)
        with np.errstate(invalid='ignore', divide='ignore'):
            t = acc / np.linalg.norm(acc, axis=1, keepdims=True)
        t[cnt < 3] = np.nan
        return t

    def write(self, new):
        """new: {frame: (positions (nv,3), normal indices (nv,))}. Axes whose
        range the new positions fit keep their scale, so the frames that did
        not change stay byte for byte the same; an axis that has to grow is
        re-stored for every frame."""
        frames = [new[i][0] if i in new else self.verts(i) for i in range(len(self.frames))]
        lo = np.minimum(np.min([f.min(0) for f in frames], 0), self.origin)
        hi = np.max([f.max(0) for f in frames], 0)
        scale, origin = self.scale.copy(), self.origin.copy()
        for a in range(3):
            if lo[a] < origin[a] - 1e-6 or hi[a] > origin[a] + 255 * scale[a] + 1e-6:
                origin[a] = lo[a]
                scale[a] = (hi[a] - lo[a]) / 255
        out = bytearray(self.data)
        struct.pack_into('<3f3f', out, 8, *scale, *origin)
        radius = max(self.radius, float(np.sqrt((np.concatenate(frames) ** 2).sum(1)).max()))
        struct.pack_into('<f', out, 32, radius)
        q_all = []
        for i, f in enumerate(frames):
            raw = self.raw(i).copy()
            raw[:, :3] = np.clip(np.round((f - origin) / scale), 0, 255).astype(np.uint8)
            if i in new:
                raw[:, 3] = new[i][1]
            o = self.frames[i][1]
            out[o + 24:o + 24 + self.nv * 4] = raw.tobytes()
            out[o:o + 3] = raw[:, :3].min(0).tobytes()
            out[o + 4:o + 7] = raw[:, :3].max(0).tobytes()
            q_all.append(raw[:, :3])
        for o, ids in self.groups:
            out[o:o + 3] = np.min([q_all[i].min(0) for i in ids], 0).astype(np.uint8).tobytes()
            out[o + 4:o + 7] = np.max([q_all[i].max(0) for i in ids], 0).astype(np.uint8).tobytes()
        return bytes(out)


# ---------------------------------------------------------------- the pose

def _smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _turn(elevation):
    """Degrees to raise an arm whose shoulder-to-hand line is `elevation`
    degrees above horizontal: arms held out go to straight up (keeping part of
    their twitch); arms hanging down stay."""
    up = TARGET + TWITCH * (elevation - MEAN)
    return _smoothstep(-40.0, 20.0, elevation) * (up - elevation)


def _elevation(shoulder, hand):
    d = hand - shoulder
    return float(np.degrees(np.arctan2(d[2], abs(d[1]))))


def _kabsch(a, b):
    """rotation r and offset t with r @ a + t ~ b"""
    ca, cb = a.mean(0), b.mean(0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1, 1, d]) @ u.T
    return r, cb - r @ ca


def _joints(anim):
    try:
        ids = {n: anim.names.index(n) for s in SIDES.values() for n in s[:4]}
        ids['chest'] = anim.names.index('chest')
    except ValueError as e:
        raise ValueError(f'enhanced zombie skeleton not as expected ({e})')
    for s in SIDES.values():
        if anim.hier[ids[s[0]]][1] != ids['chest'] or anim.hier[ids[s[3]]][1] != ids['chest']:
            raise ValueError('enhanced zombie skeleton not as expected (arm parents)')
    return ids


def cruc_frames(mdl):
    return [i for i, n in enumerate(mdl.names) if n.lower().startswith('cruc')]


def raise_md5(anim, frames):
    """New local joint poses and bounds for the given frames."""
    ids = _joints(anim)
    new_local = {}
    for f in frames:
        loc = anim.local(f)
        gp, gq = anim.globals(loc)
        for upper, _, hand, collar, sign in SIDES.values():
            turn = _turn(_elevation(gp[ids[upper]], gp[ids[hand]]))
            for name, part in ((upper, 1.0), (collar, SHOULDER)):
                j = ids[name]
                g = _qmul(_qx(sign * turn * part), gq[j])
                q = _qmul(_qconj(gq[ids['chest']]), g)
                q /= np.linalg.norm(q)
                loc[j, 3:] = (-q if q[3] > 0 else q)[:3]
        new_local[f] = loc
    return new_local


def raise_mdl(mdl, mesh, anim, frames):
    """New positions and normal indices for the model's crucified frames.
    The enhanced model's frames with the same numbers must show the same pose:
    the first six (the hanging loop every game uses) are checked."""
    ids = _joints(anim)
    if mesh.names != anim.names:
        raise ValueError('enhanced zombie mesh and animation do not match')
    loop = [f for f in frames[:6] if f < anim.nframes]
    if len(loop) < 6:
        raise ValueError('crucified frames not found in the enhanced zombie')
    w5 = mesh.weights()
    weights, refs = np.zeros((mdl.nv, w5.shape[1])), {}
    for f in loop:
        gp, gq = anim.globals(anim.local(f))
        v5, vm = mesh.skin(gp, gq), mdl.verts(f)
        d = np.sqrt(((vm[:, None, :] - v5[None, :, :]) ** 2).sum(-1))
        if np.median(d.min(1)) > 1.5:
            raise ValueError(f'classic and enhanced zombie differ in frame {f}')
        near = np.argsort(d, 1)[:, :4]
        k = 1 / (np.take_along_axis(d, near, 1) + 0.25)
        weights += (w5[near] * (k / k.sum(1, keepdims=True))[..., None]).sum(1)
        refs[f] = gp
    weights /= len(loop)
    ref_frame = loop[0]
    ref_v, ref_j = mdl.verts(ref_frame), refs[ref_frame]
    table = mdl.normal_table()
    known = ~np.isnan(table[:, 0])
    chest = weights[:, ids['chest']] > 0.5
    new = {}
    for f in frames:
        v = mdl.verts(f)
        nidx = mdl.raw(f)[:, 3].copy()
        rc, tc = _kabsch(ref_v[chest], v[chest])
        moved, turns = v.copy(), []        # turns: (vertex weights, rotation) per moved bone
        for upper, lower, hand, collar, sign in SIDES.values():
            sel_up, sel_hand = weights[:, ids[upper]] > 0.5, weights[:, ids[hand]] > 0.5
            if sel_up.sum() < 3 or sel_hand.sum() < 3:
                raise ValueError('zombie arms not found')
            r, t = _kabsch(ref_v[sel_up], v[sel_up])
            shoulder = r @ ref_j[ids[upper]] + t
            neck = rc @ ref_j[ids[collar]] + tc
            turn = _turn(_elevation(shoulder, v[sel_hand].mean(0)))
            for w, pivot, rot in ((weights[:, [ids[upper], ids[lower], ids[hand]]].sum(1), shoulder,
                                   _rot_x(sign * turn)),
                                  (weights[:, ids[collar]], neck, _rot_x(sign * turn * SHOULDER))):
                moved += w[:, None] * ((v - pivot) @ rot.T + pivot - v)
                turns.append((w, rot))
        # light normals of the vertices that moved: turn them the same way
        total = sum(w for w, _ in turns)
        for i in np.nonzero(total > 0.01)[0]:
            n0 = table[nidx[i]]
            if np.isnan(n0[0]):
                continue
            n = n0 * (1 - total[i]) + sum(w[i] * (rot @ n0) for w, rot in turns)
            n /= np.linalg.norm(n) or 1
            nidx[i] = int(np.argmax(np.where(known, np.nan_to_num(table @ n, nan=-2.0), -2.0)))
        new[f] = (moved, nidx)
    return new


def build(read, names, current, id1_read):
    """read/names: this game's own files; current: files already changed for
    it ({lower name: data}); id1_read: reads Quake's own files (the enhanced
    zombie lives there). Returns ([(name, data)], [log lines])."""
    files, log = [], []
    if MDL not in names and ANIM not in names:
        return files, log
    mesh = Md5Mesh(id1_read(MESH))
    anim = Md5Anim(read(ANIM) if ANIM in names else id1_read(ANIM))
    if MDL in names:
        mdl = Mdl(current.get(MDL) or read(MDL))
        frames = cruc_frames(mdl)
        if frames:
            files.append((MDL, mdl.write(raise_mdl(mdl, mesh, anim, frames))))
            log.append(f'{MDL}: crucified zombie, arms raised above the head ({len(frames)} frames)')
    if ANIM in names:
        ref = Mdl(id1_read(MDL))
        frames = [f for f in cruc_frames(ref) if f < anim.nframes]
        if not frames:
            raise ValueError('crucified frames not found')
        new_local = raise_md5(anim, frames)
        bounds = {}
        for f, loc in new_local.items():
            v = mesh.skin(*anim.globals(loc))
            bounds[f] = (v.min(0), v.max(0))
        files.append((ANIM, anim.write(new_local, bounds)))
        log.append(f'{ANIM}: crucified zombie, arms raised above the head ({len(frames)} frames)')
    return files, log
