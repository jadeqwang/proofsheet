"""HALYS look model: readable parameters -> a colour transform on display-referred RGB (0..1), baked to a 3D LUT.

Every key is optional; an empty dict is the identity. Order (one call of `apply`):

 1. qualifiers with "hue_shift" / "hue_sat"  secondary on the INPUT: rotate / scale the colour of one hue band
 2. "exposure" (stops), "temp" (+ warmer), "tint" (+ magenta), "wb" [r,g,b]   in linear light (input decoded as 2.4 gamma)
 3. "black"   subtract a flare / black level and re-stretch: y = (y - b) / (1 - b)
 4. "gamma"   >1 lifts the mids
 5. "curve"   [[x, y], ...] per-channel monotone (PCHIP) tone curve: toe, pivot, shoulder
 6. "shadows" / "highlights"  {"hue": deg, "amount": a}  zero-luma tint weighted by a soft luma mask (split toning;
              "pivot" sets where the two masks cross, default 0.45)
 7. "sat", "sat_curve" [[luma, mult], ...]   saturation about Rec.709 luma, globally and as a function of luma
 8. qualifiers with "keep"  undo that fraction of the colour moves of steps 2 and 6 (temp/tint/wb/split) inside the
              band, so a cool wash leaves skin, the horizon glow and the corona their warmth

A qualifier: {"hue": centre deg (HSV: 0 red, 30 orange, 60 yellow, 120 green, 240 blue), "width": half-width deg,
"soft": deg of feather, "chroma": [lo, hi] ramp on HSV chroma (max-min), "luma": [lo0, lo1, hi1, hi0] trapezoid,
then "hue_shift" deg, "hue_sat" mult, and/or "keep" 0..1}.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator

LUMA = np.array([0.2126, 0.7152, 0.0722])


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def luma(x):
    return x @ LUMA


def rgb_to_hsv(x):
    mx, mn = x.max(-1), x.min(-1)
    c = mx - mn
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    cc = np.where(c > 1e-9, c, 1.0)
    h = np.where(mx == r, ((g - b) / cc) % 6, np.where(mx == g, (b - r) / cc + 2, (r - g) / cc + 4)) * 60.0
    s = np.where(mx > 1e-9, c / np.where(mx > 1e-9, mx, 1.0), 0.0)
    return np.where(c > 1e-9, h, 0.0), s, mx, c


def hsv_to_rgb(h, s, v):
    h = (h % 360.0) / 60.0
    c = v * s
    xx = c * (1 - np.abs(h % 2 - 1))
    z = np.zeros_like(h)
    i = np.floor(h).astype(int) % 6
    r = np.choose(i, [c, xx, z, z, xx, c])
    g = np.choose(i, [xx, c, c, xx, z, z])
    b = np.choose(i, [z, z, xx, c, c, xx])
    m = v - c
    return np.stack([r + m, g + m, b + m], -1)


def hue_dir(hue):
    """Zero-luma unit RGB direction of a hue (for tints)."""
    d = hsv_to_rgb(np.array(float(hue)), np.array(1.0), np.array(1.0))
    d = d - d @ LUMA
    return d / np.abs(d).max()


def qual_mask(x, q):
    h, _, _, c = rgb_to_hsv(x)
    dh = np.abs((h - q['hue'] + 180.0) % 360.0 - 180.0)
    w, soft = q.get('width', 20.0), q.get('soft', 15.0)
    m = 1.0 - smooth(w, w + soft, dh)
    lo, hi = q.get('chroma', [0.02, 0.08])
    m = m * smooth(lo, hi, c)
    if 'luma' in q:
        a0, a1, b1, b0 = q['luma']
        y = luma(x)
        m = m * smooth(a0, a1, y) * (1.0 - smooth(b1, b0, y))
    return m


def curve_fn(pts):
    pts = np.asarray(pts, float)
    f = PchipInterpolator(pts[:, 0], pts[:, 1], extrapolate=False)
    lo, hi = pts[0], pts[-1]

    def g(v):
        out = f(np.clip(v, lo[0], hi[0]))
        # beyond the end points: continue linearly with the end slope (no clipping inside the LUT domain)
        out = np.where(v < lo[0], lo[1] + (v - lo[0]) * f.derivative()(lo[0]), out)
        return np.where(v > hi[0], hi[1] + (v - hi[0]) * f.derivative()(hi[0]), out)
    return g


def _colour_moves(p):
    return any(k in p for k in ('temp', 'tint', 'wb', 'shadows', 'highlights'))


def _apply(x, p, colour=True):
    # 2. primaries in linear light
    lin = np.clip(x, 0, None) ** 2.4
    gain = np.full(3, 2.0 ** float(p.get('exposure', 0.0)))
    if colour:
        t, n = float(p.get('temp', 0.0)), float(p.get('tint', 0.0))
        wb = np.array([2 ** (t / 2), 2 ** (-n / 2), 2 ** (-t / 2)]) * np.asarray(p.get('wb', [1, 1, 1]), float)
        wb = wb / (wb @ LUMA)                      # white balance moves colour, not exposure
        gain = gain * wb
    y = (lin * gain) ** (1 / 2.4)
    # 3-5. tone
    b = float(p.get('black', 0.0))
    if b:
        y = (y - b) / (1 - b)
    gm = float(p.get('gamma', 1.0))
    if gm != 1.0:
        y = np.sign(y) * np.abs(y) ** (1 / gm)
    if 'curve' in p:
        y = curve_fn(p['curve'])(y)
    # 6. split toning
    if colour:
        L = luma(np.clip(y, 0, 1))[..., None]
        pv = float(p.get('split_pivot', 0.45))
        if 'shadows' in p:
            y = y + p['shadows']['amount'] * hue_dir(p['shadows']['hue']) * (1 - smooth(0.0, pv * 1.6, L)) \
                * smooth(-0.02, 0.06, L)           # no tint at true black: dense, neutral blacks
        if 'highlights' in p:
            y = y + p['highlights']['amount'] * hue_dir(p['highlights']['hue']) * smooth(pv * 0.6, 1.0, L)
    # 7. saturation
    s = float(p.get('sat', 1.0))
    L = luma(y)[..., None]
    if 'sat_curve' in p:
        sc = np.asarray(p['sat_curve'], float)
        s = s * np.interp(np.clip(L, 0, 1), sc[:, 0], sc[:, 1])
    if np.any(np.asarray(s) != 1.0):
        y = L + (y - L) * s
    return y


def apply(x, p):
    """x: (..., 3) display-referred RGB -> graded, clipped to 0..1."""
    x = np.asarray(x, float)
    quals = p.get('qualifiers', [])
    x0 = x
    for q in quals:                                # 1. hue secondaries on the input
        if 'hue_shift' in q or 'hue_sat' in q:
            m = qual_mask(x0, q)[..., None]
            h, s, v, _ = rgb_to_hsv(np.clip(x, 0, 1))
            y_in = luma(x)
            nx = hsv_to_rgb(h + q.get('hue_shift', 0.0), np.clip(s * q.get('hue_sat', 1.0), 0, 1), v)
            ny = luma(nx)                          # keep luma where possible
            nx = nx * (y_in / np.where(ny > 1e-6, ny, 1.0))[..., None] ** q.get('luma_keep', 0.7)
            x = x * (1 - m) + nx * m
    out = _apply(x, p, colour=True)
    keeps = [q for q in quals if 'keep' in q]
    if keeps and _colour_moves(p):
        neutral = _apply(x, p, colour=False)
        m = np.zeros(x.shape[:-1])
        for q in keeps:
            m = np.maximum(m, q['keep'] * qual_mask(x0, q))
        out = out * (1 - m[..., None]) + neutral * m[..., None]
    return np.clip(out, 0.0, 1.0)


def chain(*looks):
    def f(x):
        for p in looks:
            if p:
                x = apply(x, p)
        return x
    return f


def lut_grid(n):
    v = np.linspace(0.0, 1.0, n)
    b, g, r = np.meshgrid(v, v, v, indexing='ij')      # .cube order: red fastest
    return np.stack([r, g, b], -1).reshape(-1, 3)


def write_cube(path, fn, n=33, title=''):
    out = fn(lut_grid(n))
    lines = [f'TITLE "{title}"', f'LUT_3D_SIZE {n}', 'DOMAIN_MIN 0.0 0.0 0.0', 'DOMAIN_MAX 1.0 1.0 1.0']
    lines += [f'{r:.6f} {g:.6f} {b:.6f}' for r, g, b in out]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.partial')
    tmp.write_text('\n'.join(lines) + '\n')
    tmp.replace(path)
