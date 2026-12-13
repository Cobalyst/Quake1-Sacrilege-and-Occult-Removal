"""Replacement artwork for every censored image.

Each target image is identified by the SHA-1 of its RGB pixels (as in
dump.py), so the same picture is fixed wherever it appears, under any name,
and look-alike images that are fine (e.g. the clean window03) are left alone.

Every replacement is produced at exactly the original size and converted to
the Quake palette without fullbright colours (indices 224-255), so it drops
straight into the original pixel slots.
"""
import hashlib, math, os
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))


def img_hash(img):
    return hashlib.sha1(img.tobytes() + repr(img.size).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- the logo

def logo_mask(size, scale=0.9):
    """Quake logo as an 'L' mask of size (w, h), centred, drawn as vectors."""
    w, h = size
    ss = 4
    W, H = w * ss, h * ss
    m = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(m)
    R = min(W, H) / 2 * scale / 1.25          # ring radius; nail pokes out below
    cx, cy = W / 2, H / 2 - R * 0.12

    def P(x, y):                               # logo units -> pixels (y up)
        return (cx + x * R, cy - y * R)

    # ring, thicker at the bottom, open at the top
    d.ellipse([P(-1, 1), P(1, -1)], fill=255)
    ir = 0.78
    d.ellipse([P(-ir, 0.16 + ir), P(ir, 0.16 - ir)], fill=0)
    gap = math.radians(38)
    top = [P(0, 0)]
    for i in range(21):
        a = -gap + 2 * gap * i / 20
        top.append(P(1.3 * math.sin(a), 1.3 * math.cos(a)))
    d.polygon(top, fill=0)
    # nail: shaft, point, and head
    d.polygon([P(-0.085, 0.30), P(0.085, 0.30), P(0.05, -0.9), P(0, -1.36), P(-0.05, -0.9)], fill=255)
    d.polygon([P(-0.30, 0.34), P(0.30, 0.34), P(0, -0.04)], fill=255)
    return m.resize((w, h), Image.LANCZOS)


# ---------------------------------------------------------------- helpers

def emboss(bg, mask, depth=0.55, tint=None):
    """Carve `mask` into `bg`: lit upper-left edge, shadowed lower-right."""
    bg = bg.convert('RGB')
    blur = mask.filter(ImageFilter.GaussianBlur(max(1, mask.width / 96)))
    hi = ImageChops.subtract(blur, ImageChops.offset(blur, 1, 1))
    lo = ImageChops.subtract(ImageChops.offset(blur, 1, 1), blur)
    out = bg
    if tint:
        face = Image.new('RGB', bg.size, tint)
        out = Image.composite(Image.blend(bg, face, 0.55), bg, mask)
    else:
        dark = out.point(lambda v: int(v * (1 - depth * 0.5)))
        out = Image.composite(dark, out, mask)
    white = Image.new('RGB', bg.size, (255, 240, 210))
    black = Image.new('RGB', bg.size, (0, 0, 0))
    out = Image.composite(white, out, hi.point(lambda v: min(255, v * 2)).point(lambda v: int(v * 0.7)))
    out = Image.composite(black, out, lo.point(lambda v: min(255, v * 3)))
    return out


def paint(bg, mask, colour, alpha=0.85):
    """Paint `mask` onto `bg` like daubed blood/paint."""
    bg = bg.convert('RGB')
    layer = Image.new('RGB', bg.size, colour)
    return Image.composite(layer, bg, mask.point(lambda v: int(v * alpha)))


def red_mask(img, thresh=1.15, grow=2):
    """'L' mask of reddish paint (bright or dark), grown by `grow` pixels."""
    r, g, b = img.convert('RGB').split()
    rg = ImageChops.subtract(r, g.point(lambda v: int(v * thresh)))
    rb = ImageChops.subtract(r, b.point(lambda v: int(v * thresh)))
    m = ImageChops.darker(rg, rb).point(lambda v: 255 if v > 4 else 0)
    m = ImageChops.multiply(m, r.point(lambda v: 255 if v > 18 else 0))
    return m.filter(ImageFilter.MaxFilter(2 * grow + 1)) if grow else m


def find_period(img, mask, limit=64):
    """Shift (dx, dy) under which the unmasked pattern best repeats itself."""
    import numpy as np
    a = np.asarray(img.convert('L'), dtype=np.float32)
    ok = np.asarray(mask) == 0
    best, bs = None, 1e9
    h, w = a.shape
    for dy in range(0, min(limit, h // 2) + 1):
        for dx in range(0, min(limit, w // 2) + 1):
            if dx + dy < 6:
                continue
            b = np.roll(np.roll(a, dy, 0), dx, 1)
            v = ok & np.roll(np.roll(ok, dy, 0), dx, 1)
            if v.sum() < a.size * 0.15:
                continue
            e = float(np.abs(a - b)[v].mean()) * (1 + 0.004 * (dx + dy))
            if e < bs:
                best, bs = (dx, dy), e
    return best


def ring_wipe(img, ring):
    """Smooth an inscription off an elliptical ring band: unwrap the band to
    a strip, take a wide running median along it (keeps the bevels and the
    lighting, drops the carved/painted glyphs), wrap it back with a little
    stone grain. ring: cx, cy, ratio (y/x), r0, r1 (band, in x pixels),
    optional win (degrees), red_r1 (wipe only red paint out to this radius,
    for glyphs that sit on the rim)."""
    import numpy as np
    import cv2
    a = np.asarray(img.convert('RGB')).astype(np.float32)
    h, w = a.shape[:2]
    cx, cy, ratio = ring['cx'], ring['cy'], ring['ratio']
    r0, r1 = ring['r0'], ring['r1']
    r1x = max(r1, ring.get('red_r1', r1))
    n = 1440
    r0x = min(r0, ring.get('red_r0', r0))
    rs = np.arange(r0x - 1, r1x + 1.01, 0.5, dtype=np.float32)
    th = np.arange(n, dtype=np.float32) * (2 * np.pi / n)
    mx = (cx + rs[:, None] * np.cos(th)[None, :]).astype(np.float32)
    my = (cy + rs[:, None] * ratio * np.sin(th)[None, :]).astype(np.float32)
    P = cv2.remap(a, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    k = int(n * ring.get('win', 24) / 360) | 1

    def run_median(Q):
        pad = np.concatenate([Q[:, -(k // 2):], Q, Q[:, :k // 2]], 1)
        win = np.lib.stride_tricks.sliding_window_view(pad, k, axis=1)   # (nr, n, 3, k)
        with np.errstate(all='ignore'):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                return np.nanmedian(win, axis=-1).astype(np.float32)
    S0 = run_median(P)
    # second pass without the glyphs themselves: drop red paint and pixels
    # far from the first estimate (carved grooves), then take the median again
    lum = lambda q: q @ np.array([0.3, 0.59, 0.11], np.float32)
    dev = np.abs(lum(P) - lum(S0))
    bad = dev > max(10.0, 2.0 * float(np.median(dev)))
    if 'red_r1' in ring:
        bad |= (P[..., 0] > P[..., 1] * 1.35) & (P[..., 0] > P[..., 2] * 1.35) & (P[..., 0] > 45)
    Q = P.copy(); Q[bad] = np.nan
    S = run_median(Q)
    S = np.where(np.isnan(S), S0, S)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xs - cx, (ys - cy) / ratio
    rho = np.sqrt(dx * dx + dy * dy)
    ang = np.mod(np.arctan2(dy, dx), 2 * np.pi)
    ri = (rho - rs[0]) / 0.5
    ti = ang / (2 * np.pi / n)
    back = cv2.remap(S, ti.astype(np.float32), ri.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    # where to replace: the whole band, plus red paint out to red_r1
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    wt = np.clip(np.minimum(rho - (r0 - 0.5), (r1 + 0.5) - rho), 0, 1)
    if 'red_r1' in ring:
        red = (R > G * 1.35) & (R > B * 1.35) & (R > 45)
        red = np.asarray(Image.fromarray((red * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3))) > 0
        wt = np.maximum(wt, (red & (rho >= r0x - 0.5) & (rho <= ring['red_r1'])).astype(np.float32))
    # stone grain from neighbour differences inside the band
    band = (rho > r0) & (rho < r1)
    dif = np.abs(np.diff(a, axis=1)).mean(2)
    sigma = float(np.median(dif[band[:, 1:]])) * 1.48 / np.sqrt(2) * ring.get('grain', 0.45)
    rng = np.random.default_rng(11)
    back = back + rng.normal(0, sigma, (h, w, 1)).astype(np.float32)
    out = a * (1 - wt[..., None]) + back * wt[..., None]
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def figure_mask(img, cx, cy, r_max, lum=118, ratio=0.36, weak_lum=78, weak_ratio=0.33, close=11, grow=7):
    """'uint8' 0/1 mask of a pale, greyish carving sitting in a round
    medallion: the biggest bright blob within r_max, grown into the shaded
    parts of the same stone that touch it, gaps between feathers closed,
    holes filled, and the dark outline/shadow taken in by `grow`."""
    import numpy as np
    import cv2
    a = np.asarray(img.convert('RGB'), np.float32)
    R, B = a[..., 0], a[..., 2]
    h, w = R.shape
    ys, xs = np.mgrid[0:h, 0:w]
    rho = np.hypot(xs - cx, ys - cy)
    rat = (R - B) / np.maximum(R, 1)
    lum_ = a.mean(2)
    core = ((lum_ > lum) & (rat < ratio) & (rho < r_max)).astype('uint8')
    _, lab, st, _ = cv2.connectedComponentsWithStats(core, 8)
    big = lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    weak = ((lum_ > weak_lum) & (rat < weak_ratio) & (rho < r_max)).astype('uint8') | big
    _, lab2 = cv2.connectedComponents(weak, connectivity=8)
    keep = np.unique(lab2[big])
    m = np.isin(lab2, keep[keep > 0]).astype('uint8')
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close, close)))
    ff = m.copy()
    cv2.floodFill(ff, None, (0, 0), 1)
    m = m | (1 - ff)
    return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (grow, grow)))


def polar_fill(img, mask, cx, cy, r_out, n=1440, sigma_deg=12.0, period=None):
    """Rebuild the masked pixels of a round medallion made of rings.  In
    polar form every radius is one row: its lighting is the row's clean
    pixels smoothed along the angle (a wider window where the gap is wide),
    and its grain/beads are copied from a clean spot of the same row (or the
    nearest row that has one), turned by a whole number of bead `period`s
    (in steps of 360/n degrees) so the beads stay in step."""
    import numpy as np
    import cv2
    a = np.asarray(img.convert('RGB'), np.float32)
    h, w = a.shape[:2]
    rs = np.arange(0, r_out + 1.01, 0.5, dtype=np.float32)
    th = np.arange(n, dtype=np.float32) * (2 * np.pi / n)
    mx = (cx + rs[:, None] * np.cos(th)[None, :]).astype(np.float32)
    my = (cy - rs[:, None] * np.sin(th)[None, :]).astype(np.float32)
    P = cv2.remap(a, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    M = cv2.remap(mask.astype(np.float32), mx, my, cv2.INTER_LINEAR) > 0.01
    ok = ~M
    okf = ok.astype(np.float32)

    def gauss(deg):
        s = deg / 360 * n
        return np.exp(-0.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2).astype(np.float32)

    def smooth(k):                  # circular, normalised: clean pixels only
        pad = len(k) // 2

        def circ(x):
            x = np.concatenate([x[:, -pad:], x, x[:, :pad]], 1)
            return cv2.filter2D(x, -1, k[None, :], borderType=cv2.BORDER_CONSTANT)[:, pad:-pad]
        den = circ(okf)
        return np.stack([circ(P[..., c] * okf) for c in range(3)], -1) / np.maximum(den, 1e-6)[..., None], den
    k1 = gauss(sigma_deg)
    L1, d1 = smooth(k1)
    L2, d2 = smooth(gauss(40.0))
    wt = np.clip(d1 / (0.15 * k1.sum()), 0, 1)[..., None]
    L = wt * L1 + (1 - wt) * L2
    med = np.array([np.median(P[i][ok[i]], 0) if ok[i].any() else np.zeros(3) for i in range(len(rs))], np.float32)
    L = np.where((d2 < 1e-3)[..., None], med[:, None, :], L)
    frac = ok.mean(1)
    good = np.nonzero(frac > 0.2)[0]
    for i in np.nonzero(frac <= 0.2)[0]:          # the very centre: borrow a nearby row
        L[i] = L[good[np.argmin(np.abs(good - i))]]
    H = P - L
    per = period or 1
    cands = []
    for deg in (90, -90, 180, 45, -45, 135, -135, 60, -60, 120, -120, 30, -30, 150, -150, 20, -20, 160, -160):
        s = int(round(deg / 360 * n / per)) * per
        if s and s not in cands:
            cands.append(s)
    F = P.copy()
    for i in range(len(rs)):
        need = M[i].copy()
        if not need.any():
            continue
        for j in [i] + [j for d in range(1, 41) for j in (i + d, i - d) if 0 <= j < len(rs)]:
            if frac[j] <= 0.2:
                continue
            for s in cands:
                take = need & np.roll(ok[j], -s)
                if take.any():
                    F[i, take] = L[i, take] + np.roll(H[j], -s, axis=0)[take]
                    need &= ~take
                if not need.any():
                    break
            if not need.any():
                break
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xs - cx, -(ys - cy)
    rho = np.sqrt(dx * dx + dy * dy)
    ang = np.mod(np.arctan2(dy, dx), 2 * np.pi)
    back = cv2.remap(F, (ang / (2 * np.pi) * n).astype(np.float32), (rho / 0.5).astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    alpha = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 0.8)
    alpha = np.where(rho <= r_out, alpha, 0)[..., None]
    out = a * (1 - alpha) + back * alpha
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def sculpt(bg, mask, colour, height=1.6, light=(-0.5, -0.62, 0.6), shadow=(2, 3), shade_dark=0.65, seed=4):
    """Raised carving of `mask` ('L' image) in `colour`, lit from the upper
    left, casting a soft shadow down and to the right."""
    import numpy as np
    import cv2
    b = np.asarray(bg.convert('RGB'), np.float32)
    m = np.asarray(mask, np.float32) / 255
    sh = np.roll(np.roll(cv2.GaussianBlur(m, (0, 0), 1.6), shadow[1], 0), shadow[0], 1)
    b = b * (1 - shade_dark * sh[..., None])
    z = cv2.GaussianBlur(m, (0, 0), height) * 6.0
    gy, gx = np.gradient(z)
    nrm = np.stack([-gx, -gy, np.ones_like(z)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    l = np.array(light, np.float32)
    l /= np.linalg.norm(l)
    lam = np.clip(-nrm[..., 0] * l[0] - nrm[..., 1] * l[1] + nrm[..., 2] * l[2], 0, None)
    shade = 0.35 + 0.65 * lam / l[2]
    grain = cv2.GaussianBlur(np.random.default_rng(seed).normal(0, 5.0, m.shape).astype(np.float32), (0, 0), 0.6) * 1.6
    face = np.array(colour, np.float32)[None, None, :] * shade[..., None] + grain[..., None]
    out = b * (1 - m[..., None]) + face * m[..., None]
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def blood_mask(img, ratio=2.2):
    """Pure-red blood strokes, plus the thinned/smeared reddish blood right
    next to them (dark only, so bright copper trim is never included)."""
    import numpy as np
    a = np.asarray(img.convert('RGB')).astype(np.float32)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    core = (R > G * ratio) & (R > B * ratio) & (R > 30)

    def grow(x, n):
        return np.asarray(Image.fromarray((x * 255).astype('uint8')).filter(ImageFilter.MaxFilter(2 * n + 1))) > 0
    tinted = (R > G * 1.55) & (R > B * 1.9) & (R < 75)
    return grow(core | (grow(core, 3) & tinted), 1)


def deblood(img, ratio=2.2, reach=80, win=7, box=None):
    """Wipe blood paint off a door and rebuild what was under it, working
    in from the edges: each pixel is copied from the spot straight above or
    below it (or in the mirror half) whose surroundings best match.
    box (x0, y0, x1, y1), or a list of them, limits the wipe to those areas; pixels are still
    only ever copied from blood-free spots."""
    import numpy as np
    import cv2
    a = np.asarray(img.convert('RGB')).astype(np.float32)
    h, w = a.shape[:2]
    m = blood_mask(img, ratio)
    orig_known = ~m
    if box:
        inside = np.zeros_like(m)
        for x0, y0, x1, y1 in (box if isinstance(box[0], (list, tuple)) else [box]):
            inside[y0:y1, x0:x1] = True
        m &= inside
    known = ~m
    ys, xs = np.mgrid[0:h, 0:w]
    cands = [(mi, dy) for mi in (False, True) for dy in range(-reach, reach + 1) if mi or dy]
    need = win * 2
    for _ in range(200):
        todo = ~known
        if not todo.any():
            break
        kf = known.astype(np.float32)
        nb = cv2.boxFilter(kf, -1, (win, win), normalize=False, borderType=cv2.BORDER_CONSTANT)
        front = todo & (nb >= need)
        if not front.any():
            front = todo & (nb >= nb[todo].max() * 0.8) & (nb > 0)
        if not front.any():
            break
        best_err = np.full((h, w), np.inf, np.float32)
        best_src = np.zeros((h, w, 2), np.int32)
        for mirror, dy in cands:
            sx = w - 1 - xs if mirror else xs
            sy = ys + dy
            inb = (sy >= 0) & (sy < h)
            syc = sy.clip(0, h - 1)
            both = (known & known[syc, sx] & inb).astype(np.float32)
            diff = np.abs(a - a[syc, sx]).sum(2) * both
            num = cv2.boxFilter(diff, -1, (win, win), normalize=False, borderType=cv2.BORDER_CONSTANT)
            cnt = cv2.boxFilter(both, -1, (win, win), normalize=False, borderType=cv2.BORDER_CONSTANT)
            err = np.where(cnt >= 4, num / np.maximum(cnt, 1), np.inf) * (1 + 0.002 * abs(dy))
            take = front & orig_known[syc, sx] & inb & (err < best_err)
            best_err[take] = err[take]
            best_src[take] = np.stack([syc, sx], -1)[take]
        fill = front & np.isfinite(best_err)
        if not fill.any():
            break
        a[fill] = a[best_src[fill][:, 0], best_src[fill][:, 1]]
        known |= fill
    res = Image.fromarray(a.clip(0, 255).astype('uint8'))
    if (~known).any():
        res = _diffuse(res, ~known)
    return res


def remove_red(img, period=None, thresh=1.7):
    """Erase painted strokes: mask reddish pixels and refill each from the
    nearest repeat of the underlying pattern. A second, looser pass catches
    the faint edges left around the strokes."""
    img = img.convert('RGB')
    first = red_mask(img, thresh)
    out = _refill(img, first, period)
    near = first.filter(ImageFilter.MaxFilter(7))
    second = ImageChops.multiply(red_mask(out, 1.45, 1), near)
    return _refill(out, ImageChops.lighter(second, first), period)


def _refill(img, mask, period):
    import numpy as np
    dx, dy = period or find_period(img, mask) or (16, 16)
    a = np.asarray(img).copy()
    m = np.asarray(mask) > 0
    h, w = m.shape
    shifts = sorted({(i * dx, i * dy) for i in range(-6, 7) if i} |
                    {(i * dx, j * dy) for i in range(-4, 5) for j in range(-4, 5) if i or j},
                    key=lambda s: abs(s[0]) + abs(s[1]))
    todo = m.copy()
    for sx, sy in shifts:
        if not todo.any():
            break
        src_ok = np.roll(np.roll(~m, sy, 0), sx, 1)
        src = np.roll(np.roll(a, sy, 0), sx, 1)
        take = todo & src_ok
        a[take] = src[take]
        todo &= ~take
    if todo.any():                      # nothing clean lines up: blur fill
        blur = np.asarray(img.filter(ImageFilter.GaussianBlur(6)))
        a[todo] = blur[todo]
    return Image.fromarray(a)


def darken(img, f):
    return img.convert('RGB').point(lambda v: int(v * f))


# ---------------------------------------------------------------- button art

_BUTTON = None


def _noise(size, seed, octaves=((4, 1.0), (8, 0.5), (16, 0.3), (32, 0.2), (64, 0.15))):
    """Smooth multi-scale value noise in 0..1 (deterministic)."""
    import numpy as np
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), np.float32)
    tot = 0.0
    for cells, amp in octaves:
        g = rng.random((cells, cells)).astype(np.float32)
        im = Image.fromarray((g * 255).astype('uint8')).resize((size, size), Image.BICUBIC)
        acc += np.asarray(im, dtype=np.float32) / 255 * amp
        tot += amp
    acc /= tot
    return (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)


def button_art():
    """64x64 stone floor button with a raised Quake logo, generated from
    scratch (no third-party artwork): noise stone, bevelled rim, and the
    vector logo from logo_mask() lit as a raised rusty-metal inlay."""
    global _BUTTON
    if _BUTTON is not None:
        return _BUTTON
    import numpy as np
    S = 256                                   # draw large, shrink at the end
    n = _noise(S, 11)
    fine = _noise(S, 12, ((64, 1.0), (128, 0.8)))
    stone = np.array([44, 38, 34], np.float32)
    a = stone[None, None, :] * (0.65 + 0.55 * n[..., None]) + (fine[..., None] - 0.5) * 22
    a[..., 2] += 4                            # a faint cool cast like old stone

    # bevelled rim: darker border, lit top-left inner edge, shaded bottom-right
    yy, xx = np.mgrid[0:S, 0:S]
    edge = np.minimum.reduce([xx, yy, S - 1 - xx, S - 1 - yy]).astype(np.float32)
    rim = edge < 16
    a[rim] *= 0.55
    hi = (edge >= 16) & (edge < 22)
    lit = hi & ((xx < S - 22) & (yy < S - 22)) & ((xx < 22) | (yy < 22))
    a[lit] *= 1.35
    a[hi & ~lit] *= 0.7

    # raised logo
    m = np.asarray(logo_mask((S, S), 0.82), dtype=np.float32) / 255
    halo = np.asarray(logo_mask((S, S), 0.82).filter(ImageFilter.MaxFilter(13)), dtype=np.float32) / 255
    a *= (1 - 0.55 * halo[..., None])                         # dark groove around it
    metal = np.array([138, 60, 32], np.float32)
    mn = _noise(S, 13, ((16, 1.0), (48, 0.6), (128, 0.5)))
    logo = metal[None, None, :] * (0.7 + 0.5 * mn[..., None])
    blur = np.asarray(logo_mask((S, S), 0.82).filter(ImageFilter.GaussianBlur(4)), dtype=np.float32) / 255
    gy, gx = np.gradient(blur)
    shade = np.clip(1 + (-gx - gy) * 18, 0.55, 1.5)           # light from the top-left
    logo *= shade[..., None]
    a = a * (1 - m[..., None]) + logo * m[..., None]

    img = Image.fromarray(a.clip(0, 255).astype('uint8'))
    _BUTTON = img.resize((64, 64), Image.LANCZOS)
    return _BUTTON


def button(size, state='on'):
    img = button_art().resize(size, Image.LANCZOS)
    if state == 'off':
        img = darken(img, 0.6)
    elif state == 'lit':
        img = img.point(lambda v: min(255, int(v * 1.25)))
    return img


# ---------------------------------------------------------------- recipes

def retile(img, light=52, light_sat=0.45, cell=16, seed=3):
    """Strip paint (pale circles/glyphs, red strokes) off a floor of square
    tiles whose grout runs along each cell's top and left edge.  Every cell
    with paint on it becomes the average tile (grout and bevel, taken from
    the unpainted pixels of all cells) plus the stone grain of a clean cell,
    turned or flipped at random so no two neighbours repeat."""
    import numpy as np
    a = np.asarray(img.convert('RGB'), np.float32)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    pm = ((a.mean(2) > light) & ((R - B) / np.maximum(R, 1) < light_sat)) | ((R > G * 1.5) & (R > B * 1.4) & (R > 35))
    pm = np.asarray(Image.fromarray((pm * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3))) > 0
    h, w = pm.shape
    ny, nx = h // cell, w // cell
    cells = a[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell, 3).transpose(0, 2, 1, 3, 4)
    cm = pm[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell).transpose(0, 2, 1, 3)
    flat, fm = cells.reshape(-1, cell, cell, 3), cm.reshape(-1, cell, cell)
    base = np.zeros((cell, cell, 3), np.float32)
    for y in range(cell):
        for x in range(cell):
            ok = ~fm[:, y, x]
            base[y, x] = np.median(flat[ok, y, x] if ok.any() else flat[:, y, x], 0)
    frac = cm.mean((2, 3))
    clean = [(j, i) for j in range(ny) for i in range(nx) if frac[j, i] < 0.01]
    rng = np.random.default_rng(seed)
    out = a.copy()
    used = {}
    for j in range(ny):
        for i in range(nx):
            if frac[j, i] < 0.01:
                continue
            while True:
                pick = (clean[rng.integers(len(clean))], int(rng.integers(4)), int(rng.integers(2)))
                if pick not in (used.get((j - 1, i)), used.get((j, i - 1))) or len(clean) < 2:
                    break
            used[(j, i)] = pick
            (dj, di), k, fl = pick
            res = cells[dj, di] - base
            inner = np.rot90(res[1:, 1:], k)
            new = base.copy()
            new[0, :] += res[0, :]
            new[1:, 0] += res[1:, 0]
            new[1:, 1:] += inner[:, ::-1] if fl else inner
            out[j * cell:(j + 1) * cell, i * cell:(i + 1) * cell] = new
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def residual_fill(P, m, sigma=3.0, seed=7):
    """Fill the masked pixels of float array P: the smoothed surround, plus
    grain borrowed pixel by pixel from the clean area."""
    import numpy as np, cv2
    clean = (~m).astype(np.float32)
    B = cv2.GaussianBlur(P * clean[..., None], (0, 0), sigma) / \
        np.maximum(cv2.GaussianBlur(clean, (0, 0), sigma), 1e-3)[..., None]
    ys, xs = np.nonzero(~m)
    pick = np.random.default_rng(seed).integers(len(ys), size=int(m.sum()))
    out = P.copy()
    out[m] = B[m] + (P - B)[ys[pick], xs[pick]]
    return out


def strip_strokes(img, box, th=7.0, k=21, grow=1):
    """Dark strokes painted on a flat, noisy panel (inside box) taken off.
    Returns (clean image, the strokes' colour)."""
    import numpy as np, cv2
    a = np.asarray(img.convert('RGB'), np.float32).copy()
    x0, y0, x1, y1 = box
    P = a[y0:y1, x0:x1]
    V = cv2.GaussianBlur(P.max(2), (0, 0), 1.0)
    D = cv2.medianBlur(np.ascontiguousarray(V.clip(0, 255).astype(np.uint8)), k).astype(np.float32) - V
    colour = np.median(P[D > 2 * th], 0)
    m = cv2.dilate((D > th).astype(np.uint8), np.ones((2 * grow + 1,) * 2, np.uint8)) > 0
    a[y0:y1, x0:x1] = residual_fill(P, m)
    return Image.fromarray(a.clip(0, 255).astype('uint8')), tuple(int(v) for v in colour)


def niche_logo(img, cx, half, spring, apex, bottom, band, logo, logo_cy, seed=3):
    """A figure carved in a round-arched niche: the whole niche redone as plain
    recessed stone, a Quake logo raised from it in the figure's own stone,
    and the carved ornaments on the pedestal's front smoothed away."""
    import numpy as np, cv2
    a = np.asarray(img.convert('RGB'), np.float32).copy()
    h, w = a.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    u = np.clip(np.abs(xs - cx) / half, 0, 1)
    top = np.where(np.abs(xs - cx) <= half, spring - (spring - apex) * np.sqrt(1 - u ** 2), 1e9)
    inside = (ys >= top) & (ys < bottom) & (np.abs(xs - cx) <= half)
    rows = np.arange(h)
    lx, rx = int(cx - half), int(cx + half)
    left = np.array([np.median(a[max(0, y - 6):y + 7, max(0, lx - 5):lx - 1].reshape(-1, 3), 0) for y in rows])
    right = np.array([np.median(a[max(0, y - 6):y + 7, rx + 2:rx + 6].reshape(-1, 3), 0) for y in rows])
    t = np.clip((xs - (cx - half)) / (2 * half), 0, 1)[..., None]
    base = left[:, None, :] * (1 - t) + right[:, None, :] * t
    depth = 0.78 + 0.22 * np.sqrt(np.clip(1 - u ** 2, 0, 1)) * np.clip((ys - top) / 24, 0, 1)
    figure = a[inside]
    stone = np.median(figure[figure.mean(1) > np.median(figure.mean(1))], 0)
    base = (base * 0.5 + stone * 0.41) * depth[..., None]
    hp = a - cv2.GaussianBlur(a, (0, 0), 1.5)
    iy, ix = np.nonzero(inside)
    pick = np.random.default_rng(seed).integers(len(iy), size=len(iy))
    grain = np.zeros_like(a)
    grain[iy, ix] = hp[iy[pick], ix[pick]] * 0.8
    al = cv2.GaussianBlur(inside.astype(np.float32), (0, 0), 0.8)[..., None]
    out = a * (1 - al) + (base + grain) * al
    x0, y0, x1, y1 = band
    seg = out[y0:y1, x0:x1]
    out[y0:y1, x0:x1] = np.median(seg, 1, keepdims=True) + 0.35 * (seg - cv2.GaussianBlur(seg, (0, 0), 1.2))
    bg = Image.fromarray(out.clip(0, 255).astype('uint8'))
    lm = Image.new('L', (w, h), 0)
    lm.paste(logo_mask((logo, logo), 1.0), (int(round(cx - logo / 2)), int(round(logo_cy - logo / 2))))
    return sculpt(bg, lm, stone * 1.06, 1.6, shadow=(2, 3), shade_dark=0.7)


def bricks_over(a, box, brick, shifts=(32, -32, 64, -64), vshift=16):
    """Fill box of float array a with the wall's own bricks: from the same
    course phase vshift rows away, else a whole brick period sideways."""
    x0, y0, x1, y1 = box
    out = a.copy()
    h, w = a.shape[:2]
    for y in range(y0, y1):
        for x in range(x0, x1):
            for sy, sx in [(y - vshift, x), (y + vshift, x)] + [(y, x + s) for s in shifts]:
                if 0 <= sy < h and 0 <= sx < w and brick[sy, sx] and not (x0 <= sx < x1 and y0 <= sy < y1):
                    out[y, x] = a[sy, sx]
                    break
    return out


def bridge(a, box, seed=9):
    """Each row of box becomes a straight blend of the pixels just left and
    right of it, plus grain, so nothing upright survives there."""
    import numpy as np
    x0, y0, x1, y1 = box
    rng = np.random.default_rng(seed)
    for y in range(y0, y1):
        t = np.linspace(0, 1, x1 - x0)[:, None]
        noise = rng.normal(0, 1, (x1 - x0, 1)) * a[y, x0 - 6:x0].std(0)[None, :] * 0.6
        a[y, x0:x1] = a[y, x0 - 1] * (1 - t) + a[y, x1] * t + noise
    return a


def shrine(img, t):
    """A gothic shrine: the cross on top replaced by the brick wall behind it,
    its relief panels replaced by copies of its own plain panel, and a Quake
    logo raised in its bronze on one of them."""
    import numpy as np
    a = np.asarray(img.convert('RGB'), np.float32).copy()
    brick = (a[..., 0] - a[..., 2] > 10) & (a.mean(2) < 120)
    brick[t['wall_rows']:] = False
    a = bricks_over(a, t['bricks'], brick)
    a = bridge(a, t['bridge'])
    x0, y0, x1, y1 = t['logo_panel']
    bronze = np.median(np.concatenate([a[y0 - 4:y0 - 1, x0:x1].reshape(-1, 3), a[y1 + 1:y1 + 4, x0:x1].reshape(-1, 3)]), 0)
    sx0, sy0, sx1, sy1 = t['plain']
    src = Image.fromarray(a[sy0:sy1, sx0:sx1].clip(0, 255).astype('uint8'))
    for px0, py0, px1, py1 in t['panels']:
        a[py0:py1, px0:px1] = np.asarray(src.resize((px1 - px0, py1 - py0), Image.LANCZOS), np.float32)
    out = Image.fromarray(a.clip(0, 255).astype('uint8'))
    lx, ly, ls = t['logo']
    lm = Image.new('L', out.size, 0)
    lm.paste(logo_mask((ls, ls), 1.0), (lx, ly))
    return sculpt(out, lm, bronze * 1.25, 1.2, shadow=(1, 2), shade_dark=0.7)


def painted_polygon(bg, pts, colour, alpha=0.93):
    """Paint a polygon onto a surface: the paint takes on the surface's light
    and dark (grout lines and grain show through) like paint on stone."""
    import numpy as np
    w, h = bg.size
    ss = 4
    m = Image.new('L', (w * ss, h * ss), 0)
    ImageDraw.Draw(m).polygon([(x * ss, y * ss) for x, y in pts], fill=255)
    m = np.asarray(m.resize((w, h), Image.LANCZOS), np.float32)[..., None] / 255 * alpha
    b = np.asarray(bg.convert('RGB'), np.float32)
    lum = b.mean(2)
    shade = np.clip(lum / np.median(lum), 0.55, 1.35)[..., None]
    out = b * (1 - m) + np.array(colour, np.float32) * shade * m
    return Image.fromarray(out.clip(0, 255).astype('uint8'))


def plate_fill(img, cx, cy, r_in, src, seed=5):
    """Cover a round hatch, inside its rim, with one even field of its own
    raised bumps: `src` is a clean box of whole bump rows; mirrored sideways
    it repeats without seams, and it is laid in bands that are each slid
    sideways by a random amount so the repeat does not show."""
    import numpy as np
    a = np.asarray(img.convert('RGB'), np.float32)
    h, w = a.shape[:2]
    x0, y0, x1, y1 = src
    p = a[y0:y1, x0:x1]
    strip = np.concatenate([p, p[:, ::-1]], 1)
    ph, pw = strip.shape[:2]
    fill = np.zeros_like(a)
    rng = np.random.default_rng(seed)
    for by in range(0, h, ph):
        rows = np.arange(by, min(h, by + ph))
        fill[rows] = strip[(rows - by)[:, None], ((np.arange(w) + int(rng.integers(pw))) % pw)[None, :]]
    ys, xs = np.mgrid[0:h, 0:w]
    m = np.clip((r_in - np.hypot(xs - cx, ys - cy)) / 1.5 + 0.5, 0, 1)[..., None]
    return Image.fromarray((a * (1 - m) + fill * m).clip(0, 255).astype('uint8'))


def _refill_with(img, m, px, py):
    import numpy as np
    a = np.asarray(img).copy()
    todo = m.copy()
    shifts = sorted(((i * px, j * py) for i in range(-6, 7) for j in range(-6, 7) if i or j),
                    key=lambda s: abs(s[0]) + abs(s[1]))
    for sx, sy in shifts:
        if not todo.any():
            break
        ok = ~np.roll(np.roll(m, sy, 0), sx, 1)
        src = np.roll(np.roll(a, sy, 0), sx, 1)
        take = todo & ok
        a[take] = src[take]
        todo &= ~take
    if todo.any():
        blur = np.asarray(img.filter(ImageFilter.GaussianBlur(6)))
        a[todo] = blur[todo]
    return Image.fromarray(a)


def erase_paint(img, discs, thresh=1.2, median=(11, 7)):
    """Wipe painted symbols off the stone blocks inside (cx, cy, r) discs:
    a median filter removes the thin strokes but keeps the blocks' large
    bevel shading; any paint left after that is diffused away."""
    import numpy as np
    img = img.convert('RGB')
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w]
    inside = np.zeros((h, w), bool)
    for cx, cy, r in discs:
        inside |= (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    smooth = img.filter(ImageFilter.MedianFilter(median[0])).filter(ImageFilter.MedianFilter(median[1]))
    soft = Image.fromarray((inside * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(1.5))
    out = Image.composite(smooth, img, soft)
    m = (np.asarray(red_mask(out, thresh, 1)) > 0) & inside
    if m.any():
        out = _diffuse(out, m)
    # fine stone grain so the wiped faces are not flat
    rng = np.random.default_rng(7)
    a = np.asarray(out, dtype=np.float32)
    noise = rng.normal(0, 5, (h, w))[..., None]
    a = np.where(inside[..., None], a + noise, a)
    return Image.fromarray(a.clip(0, 255).astype('uint8'))


def _diffuse(img, m):
    import numpy as np
    h, w = m.shape
    a = np.asarray(img, dtype=np.float32).copy()
    known = ~m
    a[m] = 0
    for _ in range(200):
        if known.all():
            break
        acc = np.zeros_like(a); cnt = np.zeros((h, w), np.float32)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            acc += np.roll(np.roll(a, dy, 0), dx, 1) * k[..., None]
            cnt += k
        new = (~known) & (cnt > 0)
        a[new] = acc[new] / cnt[new][:, None]
        known |= new
    return Image.fromarray(a.clip(0, 255).astype('uint8'))


def glyph_swap(img, boxes, dark=0.62, scale=0.95):
    """Swap a painted/carved glyph for the Quake logo in the same ink.
    Each box [x0, y0, x1, y1] holds one glyph: pixels darker than `dark` x the
    box's median brightness are the glyph; they are refilled from the stone
    around them and a Quake logo the size of the box is drawn in their colour."""
    import numpy as np
    img = img.convert('RGB')
    a = np.asarray(img, np.float32).copy()
    h, w = a.shape[:2]
    lum = a @ np.array([0.3, 0.59, 0.11], np.float32)
    rng = np.random.default_rng(7)
    for x0, y0, x1, y1 in boxes:
        import cv2
        sub = lum[y0:y1, x0:x1]
        bg = np.median(sub)
        X0, Y0, X1, Y1 = max(0, x0 - 6), max(0, y0 - 6), min(w, x1 + 6), min(h, y1 + 6)
        g = np.zeros((h, w), bool)
        g[y0:y1, x0:x1] = sub < dark * bg
        # plus small stroke tips poking out of the box (never whole neighbours)
        dm = (lum[Y0:Y1, X0:X1] < dark * bg)
        dm &= ~g[Y0:Y1, X0:X1]
        n, lab, stats, cent = cv2.connectedComponentsWithStats(dm.astype('uint8'), connectivity=8)
        near = np.asarray(Image.fromarray((g * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3)))[Y0:Y1, X0:X1] > 0
        for k in range(1, n):
            comp = lab == k
            if stats[k][4] <= 14 and (comp & near).any():
                g[Y0:Y1, X0:X1] |= comp
        ink = a[g].mean(0)
        grow = np.asarray(Image.fromarray((g * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3))) > 0
        box = np.zeros((h, w), bool); box[Y0:Y1, X0:X1] = True
        grow &= box
        stone = a[box & ~grow]
        filled = np.asarray(_diffuse(Image.fromarray(a.clip(0, 255).astype('uint8')), grow), np.float32)
        # grain from pixel-to-pixel differences, so folds/shading don't count
        dif = np.abs(np.diff(a[Y0:Y1, X0:X1], axis=1)).mean(2)
        sigma = np.median(dif[~grow[Y0:Y1, X0 + 1:X1]]) * 1.48 / np.sqrt(2)
        noise = rng.normal(0, sigma, (h, w, 1))
        a[grow] = (filled + noise)[grow]
        bw, bh = x1 - x0, y1 - y0
        lm = logo_mask((bw * 4, bh * 4), scale).resize((bw, bh), Image.LANCZOS)
        lm = np.asarray(lm) > 100
        reg = a[y0:y1, x0:x1]
        reg[lm] = ink * (0.9 + 0.2 * rng.random((lm.sum(), 1)))
    return Image.fromarray(a.clip(0, 255).astype('uint8'))


BULL_HORNS = [[(47, 24), (30, 22), (14, 27), (12, 40), (24, 46), (40, 42), (47, 38)],
              [(79, 24), (96, 22), (112, 27), (114, 40), (102, 46), (86, 42), (79, 38)]]
BULL_FACE = (46, 21, 81, 89)


def replace_bull(img, ref, skull, bloody, box=(42, 21, 84, 72), geom=None):
    """Swap the arch's horned animal skull for a human skull.

    img: texture to edit; ref: the original (for the bone colour);
    skull: a front-facing human skull picture; bloody: add blood running
    down the new skull, for the bloody arch variants."""
    import numpy as np, cv2
    img = img.convert('RGB'); ref = ref.convert('RGB')
    w, h = img.size
    # geom = (scale, ox, oy): the same arch drawn at another size/place
    if geom:
        sc, ox, oy = geom
        P = lambda x, y: (ox + x * sc, oy + y * sc)
    else:
        P = lambda x, y: (x, y)
    R = lambda b: tuple(int(round(v)) for v in P(*b[:2]) + P(*b[2:]))
    horns = [[P(*p) for p in poly] for poly in BULL_HORNS]
    face_box, box = R(BULL_FACE), R(box)
    m = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(m)
    for poly in horns:
        d.polygon(poly, fill=255)
    d.rectangle(face_box, fill=255)
    m = m.filter(ImageFilter.MaxFilter(3))
    arr = np.asarray(img).copy()
    mask = np.asarray(m) > 0
    rng = np.random.default_rng(3)
    # rebuild what was behind the horns row by row: each masked run is
    # filled by mirroring the pixels just left of it into its left half
    # and those just right of it into its right half, which carries the
    # arch's horizontal bone rail straight through
    filled = arr.copy()
    for y in range(h):
        row = mask[y]
        x = 0
        while x < w:
            if not row[x]:
                x += 1
                continue
            x0 = x
            while x < w and row[x]:
                x += 1
            x1 = x
            mid = (x0 + x1) // 2
            for xx in range(x0, mid):
                filled[y, xx] = arr[y, max(0, x0 - 1 - (xx - x0))]
            for xx in range(mid, x1):
                filled[y, xx] = arr[y, min(w - 1, x1 + (x1 - 1 - xx))]
    seam = cv2.inpaint(filled, np.zeros((h, w), np.uint8), 1, cv2.INPAINT_TELEA)
    out = Image.fromarray(filled)

    # bone colour from the old skull's face, ignoring any blood on it
    plain_face = np.asarray(ref.crop(R((52, 28, 74, 60))), dtype=np.float32).reshape(-1, 3)
    redish = (plain_face[:, 0] > plain_face[:, 1] * 1.35) & (plain_face[:, 0] > plain_face[:, 2] * 1.35)
    bone = plain_face[~redish].mean(0) if (~redish).sum() > 40 else np.array([190, 160, 150], np.float32)

    bw, bh = box[2] - box[0], box[3] - box[1]
    sk = skull.convert('RGB').resize((bw, bh), Image.LANCZOS)
    L = np.asarray(sk.convert('L'), dtype=np.float32)
    sat = np.asarray(sk.convert('HSV'), dtype=np.float32)[..., 1]
    L = np.where(sat > 60, L * 0.25, L)              # dark sockets, no glowing eyes
    ref_l = np.percentile(L, 85) or 1
    tone = (L / ref_l).clip(0, 1.1)[..., None] * (bone * np.array([0.92, 0.82, 0.80], np.float32))[None, None, :]
    if bloody:
        # blood pooled on the crown and running down in uneven drips
        b = np.zeros((bh, bw), np.float32)
        for _ in range(9):
            x = float(rng.integers(3, bw - 3))
            length = int(rng.integers(bh // 4, int(bh * 0.9)))
            wid = float(rng.uniform(1.0, 2.6))
            for y in range(length):
                x += rng.normal(0, 0.35)
                ww = wid * (1 - 0.6 * y / length)
                lo, hi = int(round(x - ww)), int(round(x + ww)) + 1
                b[y, max(0, lo):min(bw, hi)] = 1
            b[length - 2:length + 1, max(0, int(x) - 1):int(x) + 2] = 1      # drop at the end
        crown = np.zeros((bh, bw), np.float32)
        yy, xx = np.mgrid[0:bh, 0:bw]
        crown[(yy < bh * 0.22 + 3 * np.sin(xx / 3.0)) ] = 1
        b = np.maximum(b, crown)
        b *= (rng.uniform(0.85, 1.0, (bh, bw)))
        b = np.asarray(Image.fromarray((b * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(0.6)),
                       dtype=np.float32)[..., None] / 255
        blood_col = np.array([105, 6, 4], np.float32) * (0.55 + 0.45 * (L / ref_l).clip(0, 1))[..., None]
        tone = tone * (1 - b * 0.95) + blood_col * b * 0.95
    sk = Image.fromarray(tone.clip(0, 255).astype('uint8'))
    sm = Image.new('L', (bw, bh), 0)
    ImageDraw.Draw(sm).ellipse([0, 0, bw - 1, bh - 1], fill=255)
    lm = Image.fromarray((L > 24).astype('uint8') * 255).filter(ImageFilter.MaxFilter(3))
    sm = ImageChops.multiply(sm, lm).filter(ImageFilter.GaussianBlur(0.6))
    out.paste(sk, box[:2], sm)
    return out


def uncross(img, thresh=110):
    """Turn a glowing cross into a plain vertical bar: find the bright
    vertical stem, then erase the bright arms (and their glow edge) on
    either side of it, refilling each column from the plate just above and
    below the arm."""
    import numpy as np
    img = img.convert('RGB')
    a = np.asarray(img).copy()
    h, w = a.shape[:2]
    lum = a.astype(np.float32) @ np.array([0.3, 0.59, 0.11], np.float32)
    bright = lum > thresh
    cols = bright.sum(0)
    stem = cols >= max(cols.max() * 0.6, 3)
    # keep the stem's own glow edge
    stem = np.convolve(stem.astype(int), [1, 1, 1], 'same') > 0
    arm = bright & ~stem[None, :]
    arm = np.asarray(Image.fromarray((arm * 255).astype('uint8')).filter(ImageFilter.MaxFilter(5))) > 0
    # reach the dim glow at the arm tips: grow sideways only, so the fill
    # never starts inside the frame above or below
    glow = lum > thresh * 0.6
    for _ in range(3):
        side = np.zeros_like(arm)
        side[:, 1:] |= arm[:, :-1]
        side[:, :-1] |= arm[:, 1:]
        arm |= side & glow
    arm &= ~stem[None, :]
    rows = np.where(arm.any(1))[0]
    if len(rows) == 0:
        return img
    y0, y1 = rows.min(), rows.max() + 1
    for x in range(w):
        col = arm[:, x]
        if not col.any():
            continue
        ys = np.where(col)[0]
        top, bot = ys.min(), ys.max() + 1
        mid = (top + bot) // 2
        for y in range(top, bot):
            if y < mid:
                a[y, x] = a[max(0, top - 1 - (y - top)), x]
            else:
                a[y, x] = a[min(h - 1, bot + (bot - 1 - y)), x]
    return Image.fromarray(a)


def tiled_from(img, box):
    """Fill an image of img.size by mirror-tiling the patch `box`."""
    patch = img.crop(box)
    pw, ph = patch.size
    tile = Image.new('RGB', (pw * 2, ph * 2))
    tile.paste(patch, (0, 0))
    tile.paste(ImageOps.mirror(patch), (pw, 0))
    tile.paste(ImageOps.flip(patch), (0, ph))
    tile.paste(ImageOps.flip(ImageOps.mirror(patch)), (pw, ph))
    out = Image.new('RGB', img.size)
    for y in range(0, img.height, ph * 2):
        for x in range(0, img.width, pw * 2):
            out.paste(tile, (x, y))
    return out


INDEX_RECIPES = {'hbar'}


def apply_indices(t, px, w, h):
    """Recipes that edit palette indices directly (no colour matching, so
    fullbright colours survive). px: w*h index bytes. Returns new bytes."""
    import numpy as np
    a = np.frombuffer(px, np.uint8).reshape(h, w).copy()
    r = t['recipe']
    if r == 'hbar':
        # take the horizontal bar out of a cross-shaped window frame: refill
        # its rows by mirroring the rows just above/below, leaving the
        # vertical bar columns alone
        y0, y1 = t['rows']
        keep = np.zeros(w, bool)
        for x0, x1 in t['keep']:
            keep[x0:x1 + 1] = True
        mid = (y0 + y1) / 2
        for y in range(y0, y1 + 1):
            src = (y0 - 1 - (y - y0)) if y < mid else (y1 + 1 + (y1 - y))
            a[y, ~keep] = a[src, ~keep]
        return a.tobytes()
    raise ValueError(r)


def _targets():
    import json, os
    return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'targets.json')))


def apply(t, img, lookup):
    """Return the replacement RGB image for target entry `t`."""
    w, h = img.size
    r = t['recipe']
    if r == 'follow':
        # a low-res copy (Quake 64) of an image fixed elsewhere: carry that
        # fix over, shrunk to this size, as a change to this image's pixels
        import numpy as np
        big0 = lookup(t['source']).convert('RGB')
        big1 = apply(_targets()[t['source']], big0, lookup).convert('RGB')
        d = (np.asarray(big1.resize((w, h), Image.BOX), np.float32)
             - np.asarray(big0.resize((w, h), Image.BOX), np.float32))
        out = np.asarray(img.convert('RGB'), np.float32) + d
        return Image.fromarray(out.clip(0, 255).astype('uint8'))
    if r == 'button':
        return button((w, h), t.get('state', 'on'))
    if r == 'deblood':
        clean = deblood(img, t.get('ratio', 2.2), box=t.get('box'))
        if 'colour' not in t:
            return clean
        return paint(clean, logo_mask((w, h), 0.8), tuple(t['colour']), t.get('alpha', 0.85))
    if r == 'repaint':
        clean = remove_red(img)
        return paint(clean, logo_mask((w, h), 0.8), tuple(t['colour']), t.get('alpha', 0.85))
    if r == 'floor_shape':
        # paint taken off a tiled floor, then one painted shape in its place
        return painted_polygon(retile(img, cell=t.get('cell', 16)), [tuple(p) for p in t['shape']],
                               tuple(t['colour']), t.get('alpha', 0.93))
    if r == 'sub':
        # an image padded out around a smaller original (Honey's recoloured
        # "_rs" copies): fix the original's area with that image's recipe
        x0, y0, x1, y1 = t['box']
        out = img.convert('RGB').copy()
        inner = apply(dict(t['inner'], name=t['name']), out.crop((x0, y0, x1, y1)), lookup)
        out.paste(inner.convert('RGB').resize((x1 - x0, y1 - y0)), (x0, y0))
        return out
    if r == 'strokes_logo':
        # dark lines (circle, star) painted on a flat panel: taken off, and the
        # Quake logo painted in the same colour
        clean, col = strip_strokes(img, t['box'])
        x0, y0, x1, y1 = t['box']
        lm = Image.new('L', (w, h), 0)
        lm.paste(logo_mask((x1 - x0, y1 - y0), t.get('logo', 0.86)), (x0, y0))
        return paint(clean, lm, col, t.get('alpha', 0.85))
    if r == 'niche':
        return niche_logo(img, t['cx'], t['half'], t['spring'], t['apex'], t['bottom'], t['band'],
                          t['logo'], t['logo_cy'])
    if r == 'shrine':
        return shrine(img, t)
    if r == 'copy':
        return lookup(t['source'])
    if r == 'copy_logo':
        return paint(lookup(t['source']), logo_mask((w, h), 0.75), (28, 18, 10), 0.7)
    if r == 'hatch':
        # the whole plate inside the rim redone as plain bumps, logo carved in
        plate = plate_fill(img, t['cx'], t['cy'], t['r_in'], t['src'])
        return emboss(plate, logo_mask((w, h), t.get('logo', 0.75)))
    if r == 'ops':
        # a short list of edits applied in order:
        #   ['clone', sx, sy, bw, bh, dx, dy, feather]
        #   ['flat', poly, sample_box]  (plain stone in the sampled colour/grain)
        #   ['logo', cx, cy, size, depth]  (carved Quake logo)
        import numpy as np
        out = img.convert('RGB')
        rng = np.random.default_rng(9)
        for op in t['ops']:
            k = op[0]
            if k == 'clone':
                sx, sy, bw, bh, dx, dy = op[1:7]
                f = op[7] if len(op) > 7 else 0
                patch = out.crop((sx, sy, sx + bw, sy + bh))
                m = Image.new('L', (bw, bh), 0)
                ImageDraw.Draw(m).rectangle([f, f, bw - 1 - f, bh - 1 - f], fill=255)
                if f:
                    m = m.filter(ImageFilter.GaussianBlur(f * 0.8))
                out.paste(patch, (dx, dy), m)
            elif k == 'flat':
                poly, sb = op[1], op[2]
                a = np.asarray(out, np.float32).copy()
                if isinstance(sb[0], list):          # explicit [colour, grain]
                    col, sigma = np.array(sb[0], np.float32), float(sb[1])
                else:
                    samp = a[sb[1]:sb[3], sb[0]:sb[2]]
                    col = np.median(samp.reshape(-1, 3), 0)
                    dif = np.abs(np.diff(samp, axis=1)).mean(2)
                    sigma = float(np.median(dif)) * 1.48 / np.sqrt(2)
                m = Image.new('L', (w, h), 0)
                ImageDraw.Draw(m).polygon([tuple(p) for p in poly], fill=255)
                fill = col[None, None, :] + rng.normal(0, sigma, (h, w, 1))
                soft = np.asarray(m.filter(ImageFilter.GaussianBlur(0.8)), np.float32)[..., None] / 255
                a = a * (1 - soft) + fill * soft
                out = Image.fromarray(a.clip(0, 255).astype('uint8'))
            elif k == 'logo':
                cx, cy, sz = op[1:4]
                depth = op[4] if len(op) > 4 else 0.55
                m = Image.new('L', (w, h), 0)
                m.paste(logo_mask((sz, sz), 1.0), (int(cx - sz / 2), int(cy - sz / 2)))
                out = emboss(out, m, depth=depth)
        return out
    if r == 'flatfill':
        import numpy as np
        out = img.convert('RGB')
        a = np.asarray(out, dtype=np.float32).copy()
        rng = np.random.default_rng(5)
        for poly in t['polys']:
            m = Image.new('L', (w, h), 0)
            ImageDraw.Draw(m).polygon([tuple(p) for p in poly], fill=255)
            mk = np.asarray(m) > 0
            col = np.median(a[mk], axis=0)
            ys = np.where(mk.any(1))[0]
            shade = np.linspace(1.08, 0.9, h)[:, None, None]        # lit from above
            fill = col[None, None, :] * shade + rng.normal(0, 6, (h, w, 1))
            soft = np.asarray(m.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32)[..., None] / 255
            a = a * (1 - soft) + fill * soft
        return Image.fromarray(a.clip(0, 255).astype('uint8'))
    if r == 'transplant':
        out = img.convert('RGB')
        for sx, sy, dx, dy, rad, ang in t['moves']:
            big = rad * 2 + 8
            patch = img.convert('RGB').crop((sx - big // 2, sy - big // 2, sx + big // 2, sy + big // 2))
            patch = patch.rotate(ang, resample=Image.BICUBIC)
            m = Image.new('L', patch.size, 0)
            c = big // 2
            ImageDraw.Draw(m).ellipse([c - rad, c - rad, c + rad, c + rad], fill=255)
            m = m.filter(ImageFilter.GaussianBlur(1.0))
            out.paste(patch, (dx - c, dy - c), m)
        return out
    if r == 'glyph_swap':
        return glyph_swap(img, t['boxes'], t.get('dark', 0.62), t.get('scale', 0.95))
    if r == 'uncross':
        return uncross(img, t.get('thresh', 110))
    if r == 'clone':
        out = (lookup(t['source']) if t.get('source') else img).convert('RGB')
        for box in t['boxes']:
            sx, sy, bw, bh, dx, dy = box[:6]
            patch = out.crop((sx, sy, sx + bw, sy + bh))
            m = Image.new('L', (bw, bh), 0)
            if len(box) > 6 and box[6] == 'round':
                ImageDraw.Draw(m).ellipse([0, 0, bw - 1, bh - 1], fill=255)
                m = m.filter(ImageFilter.GaussianBlur(0.7))
            else:
                ImageDraw.Draw(m).rectangle([0, 1, bw - 1, bh - 2], fill=255)
                if t.get('feather'):
                    f = t['feather']
                    m = Image.new('L', (bw, bh), 0)
                    ImageDraw.Draw(m).rectangle([f, f, bw - 1 - f, bh - 1 - f], fill=255)
                    m = m.filter(ImageFilter.GaussianBlur(f * 0.8))
            out.paste(patch, (dx, dy), m)
        if t.get('ring'):
            out = ring_wipe(out, t['ring'])
        if t.get('logos'):
            # carve a Quake logo where an emblem was taken out: [cx, cy, size]
            m = Image.new('L', (w, h), 0)
            for cx, cy, sz in t['logos']:
                m.paste(logo_mask((sz, sz), 1.0), (int(cx - sz / 2), int(cy - sz / 2)))
            out = emboss(out, m, depth=t.get('depth', 0.55))
        return out
    if r == 'erase_paint':
        discs = [tuple(d) for d in t['discs']]
        if t.get('source'):
            # bloody variant of a plain texture: take the plain one's wiped
            # blocks, keep this one's blood everywhere else
            clean = erase_paint(lookup(t['source']), discs, t.get('thresh', 1.2))
            mask = Image.new('L', (w, h), 0)
            dm = ImageDraw.Draw(mask)
            for cx, cy, rr in discs:
                dm.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
            mixed = Image.composite(clean, img.convert('RGB'), mask.filter(ImageFilter.GaussianBlur(1.2)))
            if t.get('skull'):
                mixed = replace_bull(mixed, img, lookup(t['skull']), bloody=True, geom=t.get('bull'))
            return mixed
        out = erase_paint(img, discs, t.get('thresh', 1.2), tuple(t.get('median', (11, 7))))
        if t.get('skull'):
            out = replace_bull(out, img, lookup(t['skull']), bloody=False, geom=t.get('bull'))
        return out
    if r == 'patches':
        out = lookup(t['source']).convert('RGB') if t.get('source') else img.convert('RGB')
        if t.get('red'):
            out = remove_red(out)
        m = Image.new('L', (w, h), 0)
        for cx, cy, rad, logo in t['patches']:
            box = (int(cx - rad), int(cy - rad), int(cx + rad), int(cy + rad))
            # erase: pull in the surroundings with a strong median, feathered
            region = out.crop((box[0] - 6, box[1] - 6, box[2] + 6, box[3] + 6))
            smooth = region.filter(ImageFilter.MedianFilter(2 * (rad // 2) + 1)).filter(ImageFilter.GaussianBlur(1.2))
            feather = Image.new('L', region.size, 0)
            ImageDraw.Draw(feather).ellipse([4, 4, region.width - 4, region.height - 4], fill=255)
            feather = feather.filter(ImageFilter.GaussianBlur(2))
            out.paste(Image.composite(smooth, region, feather), (box[0] - 6, box[1] - 6))
            if logo:
                m.paste(logo_mask((2 * rad, 2 * rad), 1.0), box[:2])
        return emboss(out, m) if m.getbbox() else out
    if r == 'door_emblem':
        out = img.convert('RGB')
        cx, cy, s = w // 2, int(h * 0.57), max(10, w // 9)
        box = (cx - s, cy - s, cx + s, cy + s)
        smooth = out.crop(box).filter(ImageFilter.MedianFilter(7))
        out.paste(smooth, box[:2])
        m = Image.new('L', (w, h), 0)
        m.paste(logo_mask((2 * s, 2 * s), 1.0), box[:2])
        return emboss(out, m)
    if r == 'crucifix':
        bg = tiled_from(img.convert('RGB'), (0, int(h * 0.62), int(w * 0.22), h))
        return emboss(bg, logo_mask((w, h), 0.95), depth=0.7)
    if r == 'icon':
        bg = Image.new('RGB', (w, h), (20, 22, 20))
        return paint(bg, logo_mask((w, h), 1.0), (60, 200, 60), 1.0)
    if r == 'medallion':
        # a pale figure carved into a round medallion: take it out, rebuild
        # the rings behind it, and raise a Quake logo of the same stone
        import numpy as np
        cx, cy = t['cx'], t['cy']
        mask = figure_mask(img, cx, cy, t['r_max'])
        a = np.asarray(img.convert('RGB'), np.float32)
        colour = np.median(a[(mask > 0) & (a.mean(2) > 118)], 0) * t.get('bright', 1.03)
        clean = polar_fill(img, mask, cx, cy, t['r_out'], period=t.get('period'))
        sz = t['logo']
        lm = Image.new('L', (w, h), 0)
        lm.paste(logo_mask((sz, sz), 1.0), (int(round(cx - sz / 2)), int(round(cy - sz / 2))))
        return sculpt(clean, lm, colour, t.get('height', 1.6), shadow=tuple(t.get('shadow', (2, 3))),
                      shade_dark=t.get('shade_dark', 0.65))
    raise ValueError(r)


# ---------------------------------------------------------------- palette

def to_indices(img, palette):
    """RGB image -> bytes of Quake palette indices, avoiding fullbrights."""
    pal_img = Image.new('P', (1, 1))
    flat = []
    for i in range(256):
        flat.extend(palette[min(i, 223)])       # 224-255 duplicated away
    pal_img.putpalette(flat)
    q = img.convert('RGB').quantize(palette=pal_img, dither=Image.Dither.NONE)
    return q.tobytes()
