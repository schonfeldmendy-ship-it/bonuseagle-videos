"""Bonus Eagle news video builder.

Usage: python3 make_video.py <spec.py>   (spec defines SLUG, SCENES, THUMB)
Each scene: narration text + a layout. Voice: Kokoro (free, Apache-2.0),
music and whooshes are synthesized here, so nothing is borrowed.
"""
import importlib.util, json, math, os, re, subprocess, sys, wave
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
SR = 24000
HERE = os.path.dirname(os.path.abspath(__file__))
NAVY, NAVY2 = (20, 24, 48), (30, 35, 59)
GOLD, CREAM, MUTED = (201, 164, 93), (246, 241, 230), (170, 176, 196)
RED, GREEN = (232, 98, 86), (88, 196, 132)
SERIF = "/usr/share/fonts/truetype/google-fonts/Lora-Italic-Variable.ttf"
SANS = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
SANS_SB = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
SANS_B = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
SANS_XB = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
_fonts = {}


def font(path, size):
    key = (path, size)
    if key not in _fonts:
        f = ImageFont.truetype(path, size)
        if path == SERIF:
            try:
                f.set_variation_by_name("SemiBold Italic")
            except Exception:
                pass
        _fonts[key] = f
    return _fonts[key]


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ---------- background ----------
def make_bg():
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    r = np.sqrt((x - 0.75) ** 2 + (y - 0.2) ** 2)
    glow = np.clip(1 - r * 1.4, 0, 1) ** 2
    base = np.zeros((H, W, 3), np.float32)
    for i in range(3):
        base[..., i] = NAVY[i] + (NAVY2[i] - NAVY[i]) * y + glow * [38, 30, 12][i]
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, "RGBA")
    for gx in range(0, W, 96):
        d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 7))
    for gy in range(0, H, 96):
        d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 7))
    mark = Image.open(os.path.join(HERE, "bonus-eagle-mark-light.png")).convert("RGBA").resize((88, 89), Image.LANCZOS)
    img.paste(mark, (72, 52), mark)
    d.text((176, 70), "Bonus", font=font(SERIF, 44), fill=CREAM)
    d.text((176 + d.textlength("Bonus ", font=font(SERIF, 44)), 70), "Eagle", font=font(SERIF, 44), fill=GOLD)
    return img


BG = None
BRAND = None
_ts = Image.new("L", (1, H))
_ts.putdata([int(195 * max(0.0, 1 - y_ / 240) ** 1.3) for y_ in range(H)])
TOPSHADE = Image.new("RGBA", (W, H), (8, 10, 24, 0))
TOPSHADE.putalpha(_ts.resize((W, H)))


def make_brand():
    b = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    mark = Image.open(os.path.join(HERE, "bonus-eagle-mark-light.png")).convert("RGBA").resize((88, 89), Image.LANCZOS)
    b.paste(mark, (72, 52), mark)
    d.text((176, 70), "Bonus", font=font(SERIF, 44), fill=CREAM)
    d.text((176 + d.textlength("Bonus ", font=font(SERIF, 44)), 70), "Eagle", font=font(SERIF, 44), fill=GOLD)
    return b


def alpha_text(layer, xy, text, f, fill, a):
    d = ImageDraw.Draw(layer, "RGBA")
    d.text(xy, text, font=f, fill=fill + (int(255 * a),))


_imgcache = {}


def kenburns(name, t, dur, dark, blur=False, seed=0):
    key = (name, blur)
    if key not in _imgcache:
        im = Image.open(os.path.join(HERE, "img", name + ".jpg")).convert("RGB")
        # cover-fit to 2112x1188 (10% headroom for the slow zoom)
        sc_ = max(2112 / im.width, 1188 / im.height)
        im = im.resize((int(im.width * sc_) + 1, int(im.height * sc_) + 1), Image.LANCZOS)
        if blur:
            im = im.filter(ImageFilter.GaussianBlur(18))
        _imgcache[key] = im
    im = _imgcache[key]
    p = t / max(dur, 0.1)
    z = 1.0 + 0.08 * p if seed % 2 == 0 else 1.08 - 0.08 * p
    cw, ch = int(W * 1.1 / z), int(H * 1.1 / z)
    cw, ch = min(cw, im.width), min(ch, im.height)
    pan = (0.3 + 0.4 * p) if seed % 3 else (0.7 - 0.4 * p)
    x = int((im.width - cw) * pan)
    y = int((im.height - ch) * 0.5)
    fr = im.crop((x, y, x + cw, y + ch)).resize((W, H), Image.BILINEAR)
    # darken: left-to-right and bottom gradients so text stays readable
    g = Image.new("L", (W, 1))
    g.putdata([int(255 * (dark[0] + (dark[1] - dark[0]) * (i / W))) for i in range(W)])
    g = g.resize((W, H))
    shade = Image.new("RGB", (W, H), (8, 10, 24))
    fr = Image.composite(shade, fr, g)
    return fr


# ---------- layouts ----------
def draw_scene(sc, t, dur, meta):
    if sc.get("img"):
        if sc["kind"] == "photo" or sc.get("sharp"):
            img = kenburns(sc["img"], t, dur, sc.get("dark", (0.80, 0.25)), seed=sc.get("seed", 0))
        else:
            img = kenburns(sc["img"], t, dur, (0.82, 0.72), blur=True, seed=sc.get("seed", 0))
        img = img.convert("RGBA")
        img.alpha_composite(TOPSHADE)
        img = img.convert("RGB")
        img.paste(BRAND, (0, 0), BRAND)
    else:
        img = BG.copy()
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    kind = sc["kind"]
    a0 = ease(t / 0.6)
    lift = int((1 - a0) * 30)

    if sc.get("kicker"):
        alpha_text(layer, (120, 200 + lift), sc["kicker"].upper(), font(SANS_B, 30), GOLD, a0)

    if kind == "photo":
        f = font(SERIF, sc.get("size", 84))
        lines = wrap(d, sc["headline"], f, sc.get("width", 1050))
        y = sc.get("y", 330)
        for i, ln in enumerate(lines):
            a = ease((t - 0.2 - 0.15 * i) / 0.7)
            alpha_text(layer, (120, y + int((1 - a) * 30)), ln, f, CREAM, a)
            y += int(f.size * 1.2)
        if sc.get("sub"):
            a = ease((t - 0.9) / 0.7)
            alpha_text(layer, (120, y + 24), sc["sub"], font(SANS_SB, 42), GOLD, a)
    elif kind == "title":
        f = font(SERIF, sc.get("size", 92))
        lines = wrap(d, sc["headline"], f, 1180 if sc.get("badge") else 1500)
        y = 290
        for i, ln in enumerate(lines):
            a = ease((t - 0.15 * i) / 0.7)
            alpha_text(layer, (120, y + int((1 - a) * 30)), ln, f, CREAM, a)
            y += 112
        if sc.get("sub"):
            a = ease((t - 0.8) / 0.7)
            alpha_text(layer, (120, y + 30), sc["sub"], font(SANS_SB, 44), GOLD, a)
        if sc.get("badge"):
            a = ease((t - 0.5) / 0.8)
            cx, cy, r = 1580, 560, int(180 * (0.85 + 0.15 * a))
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(14, 17, 36, int(215 * a)), outline=GOLD + (int(255 * a),), width=8)
            fb = font(SANS_XB, 84 if len(sc["badge"]) <= 4 else 64)
            tw = d.textlength(sc["badge"], font=fb)
            alpha_text(layer, (cx - tw / 2, cy - 80), sc["badge"], fb, GOLD, a)
            if sc.get("badge_sub"):
                fs2 = font(SANS_SB, 28)
                for j, ln in enumerate(wrap(d, sc["badge_sub"], fs2, 2 * r - 70)[:2]):
                    tw = d.textlength(ln, font=fs2)
                    alpha_text(layer, (cx - tw / 2, cy + 22 + j * 36), ln, fs2, CREAM, a)
    elif kind == "facts":
        alpha_text(layer, (120, 260 + lift), sc["title"], font(SERIF, 70), CREAM, a0)
        n = len(sc["items"])
        x0, gap = 120, 40
        bw = (W - 240 - gap * (n - 1)) // n
        for i, (big, small) in enumerate(sc["items"]):
            st = 0.5 + i * max(0.6, (dur - 2.5) / max(n, 1))
            a = ease((t - st) / 0.6)
            x = x0 + i * (bw + gap)
            y = 450 + int((1 - a) * 40)
            d.rounded_rectangle([x, y, x + bw, y + 370], 28, fill=(255, 255, 255, int(18 * a)), outline=GOLD + (int(150 * a),), width=3)
            fb = font(SANS_XB, 88 if len(big) <= 9 else 66)
            alpha_text(layer, (x + 40, y + 50), big, fb, GOLD, a)
            for j, ln in enumerate(wrap(d, small, font(SANS, 36), bw - 80)[:3]):
                alpha_text(layer, (x + 40, y + 180 + j * 46), ln, font(SANS, 36), CREAM, a)
    elif kind == "bars":
        alpha_text(layer, (120, 250 + lift), sc["title"], font(SERIF, 66), CREAM, a0)
        mx = max(max(o, n) for _, o, n in sc["rows"])
        rows = sc["rows"]
        y = 380
        for i, (label, old, new) in enumerate(rows):
            st = 0.6 + i * 1.4
            a = ease((t - st) / 0.5)
            g_old = ease((t - st - 0.2) / 0.8)
            g_new = ease((t - st - 0.9) / 1.0)
            alpha_text(layer, (120, y), label, font(SANS_SB, 38), CREAM, a)
            full = 1180
            x = 120
            yo = y + 62
            d.rounded_rectangle([x, yo, x + max(8, int(full * old / mx * g_old)), yo + 54], 12, fill=MUTED + (int(200 * a),))
            if g_old > 0.6:
                alpha_text(layer, (x + int(full * old / mx * g_old) + 20, yo + 4), f"{old:,}", font(SANS_B, 40), MUTED, ease((g_old - 0.6) / 0.4))
            yn = yo + 70
            d.rounded_rectangle([x, yn, x + max(8, int(full * new / mx * g_new)), yn + 54], 12, fill=(RED if new > old else GREEN) + (int(235 * a),))
            if g_new > 0.6:
                pct = (new - old) / old * 100
                alpha_text(layer, (x + int(full * new / mx * g_new) + 20, yn + 4), f"{new:,}  (+{pct:.0f}%)", font(SANS_B, 40), CREAM, ease((g_new - 0.6) / 0.4))
            y += 250
        a = ease((t - 0.6) / 0.6)
        lg = sc.get("legend", ("until Jan 4", "from Jan 5, 2027"))
        fl_ = font(SANS, 30)
        lx_ = W - 80 - max(d.textlength("■ " + x_, font=fl_) for x_ in lg)
        alpha_text(layer, (lx_, 150), "■ " + lg[0], fl_, MUTED, a)
        alpha_text(layer, (lx_, 192), "■ " + lg[1], fl_, RED, a)
    elif kind == "bullets":
        alpha_text(layer, (120, 250 + lift), sc["title"], font(SERIF, 70), CREAM, a0)
        items = sc["items"]
        y = 400
        span = max(1.2, (dur - 1.5) / max(len(items), 1))
        for i, (icon, text) in enumerate(items):
            a = ease((t - 0.5 - i * span) / 0.5)
            yy = y + int((1 - a) * 25)
            col = {"x": RED, "check": GREEN, "dot": GOLD}[icon]
            cx, cy = 150, yy + 32
            d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=col + (int(230 * a),))
            if icon == "check":
                d.line([(cx - 12, cy), (cx - 3, cy + 10), (cx + 14, cy - 10)], fill=NAVY + (int(255 * a),), width=7)
            elif icon == "x":
                d.line([(cx - 10, cy - 10), (cx + 10, cy + 10)], fill=NAVY + (int(255 * a),), width=7)
                d.line([(cx - 10, cy + 10), (cx + 10, cy - 10)], fill=NAVY + (int(255 * a),), width=7)
            lines = wrap(d, text, font(SANS_SB, 44), 1520)
            for j, ln in enumerate(lines):
                alpha_text(layer, (210, yy + j * 56), ln, font(SANS_SB, 44), CREAM, a)
            y += 56 * len(lines) + 50
    elif kind == "timeline":
        alpha_text(layer, (120, 250 + lift), sc["title"], font(SERIF, 66), CREAM, a0)
        pts = sc["points"]
        x0, x1, yl = (200, W - 200, 620) if len(pts) > 2 else (430, W - 430, 620)
        g = ease((t - 0.4) / 1.6)
        d.line([(x0, yl), (x0 + (x1 - x0) * g, yl)], fill=GOLD + (220,), width=6)
        span = max(0.9, (dur - 2) / max(len(pts), 1))
        for i, (date, label, hot) in enumerate(pts):
            x = x0 + (x1 - x0) * (i / max(len(pts) - 1, 1))
            a = ease((t - 0.6 - i * span) / 0.5)
            col = RED if hot else GOLD
            r = 22 if hot else 16
            d.ellipse([x - r, yl - r, x + r, yl + r], fill=col + (int(255 * a),))
            fd = font(SANS_B, 40)
            tw = d.textlength(date, font=fd)
            alpha_text(layer, (x - tw / 2, yl - 110), date, fd, col if hot else CREAM, a)
            fl = font(SANS, 32)
            lw_max = 360 if len(pts) > 2 else 520
            for j, ln in enumerate(wrap(d, label, fl, lw_max)[:4]):
                lw = d.textlength(ln, font=fl)
                alpha_text(layer, (x - lw / 2, yl + 50 + j * 42), ln, fl, MUTED if not hot else CREAM, a)
    elif kind == "big":
        alpha_text(layer, (120, 250 + lift), sc["title"], font(SERIF, 66), CREAM, a0)
        a = ease((t - 0.4) / 0.6)
        fb = font(SANS_XB, 120)
        alpha_text(layer, (120, 400 + int((1 - a) * 30)), sc["big"], fb, GOLD, a)
        for j, ln in enumerate(sc.get("lines", [])):
            aj = ease((t - 1.0 - j * 0.8) / 0.5)
            alpha_text(layer, (120, 590 + j * 64), ln, font(SANS_SB, 46), CREAM, aj)
        if sc.get("cal"):
            ac = ease((t - 0.6) / 0.7)
            x, y = 1500, 330 + int((1 - ac) * 30)
            d.rounded_rectangle([x, y, x + 300, y + 300], 30, fill=CREAM + (int(255 * ac),))
            d.rounded_rectangle([x, y, x + 300, y + 90], 30, fill=RED + (int(255 * ac),))
            d.rectangle([x, y + 60, x + 300, y + 90], fill=RED + (int(255 * ac),))
            mon, day = sc["cal"]
            fm = font(SANS_XB, 50); tw = d.textlength(mon, font=fm)
            alpha_text(layer, (x + 150 - tw / 2, y + 18), mon, fm, (255, 255, 255), ac)
            fdy = font(SANS_XB, 150); tw = d.textlength(day, font=fdy)
            alpha_text(layer, (x + 150 - tw / 2, y + 105), day, fdy, NAVY, ac)
    elif kind == "end":
        mark = Image.open(os.path.join(HERE, "bonus-eagle-mark-light.png")).convert("RGBA").resize((220, 223), Image.LANCZOS)
        a = ease(t / 0.8)
        m2 = mark.copy()
        m2.putalpha(Image.eval(mark.getchannel("A"), lambda v: int(v * a)))
        layer.alpha_composite(m2, (W // 2 - 110, 150))
        for j, (txt, col, ff) in enumerate([("Full details and updates", CREAM, font(SANS_SB, 42)), ("bonuseagle.com", GOLD, font(SERIF, 76))]):
            tw = d.textlength(txt, font=ff)
            alpha_text(layer, (W / 2 - tw / 2, 410 + j * 66), txt, ff, col, ease((t - 0.3 - j * 0.3) / 0.6))
        # LIKE + SUBSCRIBE buttons, with a little "tap" pulse on each
        fb = font(SANS_XB, 44)
        al = ease((t - 1.0) / 0.5)
        pl = 1 + 0.07 * max(0.0, math.sin(math.pi * min(1, max(0, (t - 2.0) / 0.35))))
        bw_, bh_ = int(330 * pl), int(96 * pl)
        lx, ly = W // 2 - 360 - bw_ // 2 + 165, 650 - (bh_ - 96) // 2
        liked = t > 2.2
        d.rounded_rectangle([lx, ly, lx + bw_, ly + bh_], bh_ // 2, fill=((255, 255, 255, int(255 * al)) if liked else (255, 255, 255, int(40 * al))), outline=(255, 255, 255, int(255 * al)), width=4)
        tc = (20, 24, 48) if liked else (255, 255, 255)
        # thumbs-up icon
        ix, iy = lx + 52, ly + bh_ // 2
        d.rounded_rectangle([ix - 22, iy - 8, ix - 10, iy + 26], 3, fill=tc + (int(255 * al),))
        d.rounded_rectangle([ix - 6, iy - 8, ix + 26, iy + 26], 7, fill=tc + (int(255 * al),))
        d.polygon([(ix - 6, iy - 6), (ix + 4, iy - 30), (ix + 14, iy - 28), (ix + 12, iy - 6)], fill=tc + (int(255 * al),))
        tw = d.textlength("LIKE", font=fb)
        alpha_text(layer, (lx + 95 + (bw_ - 95 - tw) / 2 - 10, ly + (bh_ - 54) / 2), "LIKE", fb, tc, al)
        asb = ease((t - 1.3) / 0.5)
        ps = 1 + 0.07 * max(0.0, math.sin(math.pi * min(1, max(0, (t - 3.0) / 0.35))))
        sw, sh = int(400 * ps), int(96 * ps)
        sx, sy = W // 2 + 200 - sw // 2 + 30, 650 - (sh - 96) // 2
        subbed = t > 3.2
        d.rounded_rectangle([sx, sy, sx + sw, sy + sh], sh // 2, fill=((90, 90, 96, int(255 * asb)) if subbed else (204, 0, 0, int(255 * asb))))
        st = "SUBSCRIBED" if subbed else "SUBSCRIBE"
        tw = d.textlength(st, font=fb)
        alpha_text(layer, (sx + (sw - tw) / 2, sy + (sh - 54) / 2), st, fb, (255, 255, 255), asb)

    # bottom: as-of line (top-right), burned-in caption, progress bar
    if kind != "end":
        fa = font(SANS, 26)
        tw = d.textlength(meta["asof"], font=fa)
        alpha_text(layer, (W - 80 - tw, 88), meta["asof"], fa, MUTED, 1.0)
    cap = meta.get("caption")
    if cap:
        fc = font(SANS_B, 50)
        lines = wrap(d, cap, fc, 1500)[:2]
        lh = 64
        top = H - 70 - lh * len(lines) - 20
        for j, ln in enumerate(lines):
            tw = d.textlength(ln, font=fc)
            x = (W - tw) / 2
            yy = top + j * lh
            d.rounded_rectangle([x - 22, yy - 6, x + tw + 22, yy + lh - 4], 12, fill=(0, 0, 0, 165))
            d.text((x, yy), ln, font=fc, fill=(255, 255, 255, 255))
    prog = meta.get("progress", 0)
    d.rectangle([0, H - 8, W, H], fill=(255, 255, 255, 30))
    d.rectangle([0, H - 8, int(W * prog), H], fill=GOLD + (230,))
    img = img.convert("RGBA")
    img.alpha_composite(layer)
    return img.convert("RGB")


# ---------- audio ----------
def synth_music(seconds):
    t = np.arange(int(seconds * SR)) / SR
    out = np.zeros_like(t)
    chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 52, 55, 60], [55, 59, 62, 67]]  # Am F C G
    bar = 4.0
    for k in range(int(seconds / bar) + 1):
        ch = chords[k % 4]
        s0 = int(k * bar * SR)
        n = int(bar * 1.6 * SR)
        tt = np.arange(n) / SR
        env = np.minimum(1, tt / 1.2) * np.exp(-np.maximum(0, tt - bar) / 0.8)
        seg = np.zeros(n)
        for m in ch:
            fr = 440 * 2 ** ((m - 69) / 12)
            seg += np.sin(2 * np.pi * fr * tt) * 0.6 + np.sin(2 * np.pi * fr * 2 * tt + 0.3) * 0.12
        seg *= env / len(ch)
        e = min(len(out), s0 + n)
        out[s0:e] += seg[: e - s0]
        # soft plucks
        for p in range(4):
            ps = s0 + int(p * SR)
            fr = 440 * 2 ** ((ch[p % 4] + 12 - 69) / 12)
            pn = int(0.9 * SR)
            pt = np.arange(pn) / SR
            pl = np.sin(2 * np.pi * fr * pt) * np.exp(-pt / 0.25) * 0.18
            e2 = min(len(out), ps + pn)
            if ps < len(out):
                out[ps:e2] += pl[: e2 - ps]
    # gentle low-pass
    y = np.zeros_like(out)
    a = 0.08
    for i in range(1, len(out)):
        y[i] = y[i - 1] + a * (out[i] - y[i - 1])
    y /= np.max(np.abs(y)) + 1e-9
    fade = np.minimum(1, np.minimum(t / 2.0, (seconds - t) / 3.0))
    return y * fade * 0.07


def whoosh():
    n = int(0.7 * SR)
    rng = np.random.default_rng(3)
    x = rng.standard_normal(n)
    tt = np.arange(n) / SR
    env = np.sin(np.pi * tt / 0.7) ** 2
    y = np.zeros(n)
    for i in range(1, n):
        a = 0.02 + 0.25 * (i / n)
        y[i] = y[i - 1] + a * (x[i] - y[i - 1])
    y = y / (np.max(np.abs(y)) + 1e-9)
    return y * env * 0.05


# ---------- main ----------
def main(spec_path):
    global BG
    spec_mod = importlib.util.spec_from_file_location("spec", spec_path)
    spec = importlib.util.module_from_spec(spec_mod)
    spec_mod.loader.exec_module(spec)
    out = os.path.join(HERE, "out", spec.SLUG)
    os.makedirs(out, exist_ok=True)
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(HERE, "models", "kokoro-v1.0.onnx"), os.path.join(HERE, "models", "voices-v1.0.bin"))
    BG = make_bg()
    global BRAND
    BRAND = make_brand()

    # 1) voice per scene
    voices, durs = [], []
    for i, sc in enumerate(spec.SCENES):
        wav = os.path.join(out, f"v{i:02d}.wav")
        if not os.path.exists(wav) or os.environ.get("REVOICE"):
            s, sr = k.create(sc["say"], voice=spec.VOICE, speed=spec.SPEED, lang="en-us")
            sf.write(wav, s, sr)
        s, sr = sf.read(wav)
        voices.append(s)
        durs.append(len(s) / sr + sc.get("pad", 0.6))
    total = sum(durs) + 0.4
    print("scene seconds:", [round(x, 1) for x in durs], "total", round(total, 1))

    # caption chunks per scene (times relative to scene start; voice starts at +0.4 s)
    def chunks_for(i):
        text = spec.SCENES[i].get("caption", spec.SCENES[i]["say"])
        sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
        pieces = []
        for sent in sents:
            words = sent.split()
            k_ = max(1, math.ceil(len(words) / 7))
            per = math.ceil(len(words) / k_)
            for j in range(0, len(words), per):
                pieces.append((" ".join(words[j:j + per]), j + per >= len(words)))
        weights = [len(p) + (6 if end else 0) for p, end in pieces]
        vd = len(voices[i]) / SR
        tot = sum(weights)
        out_, cur = [], 0.4
        for (p, end), w_ in zip(pieces, weights):
            dd = vd * w_ / tot
            out_.append((cur, cur + dd, p))
            cur += dd
        return out_

    # 2) frames per scene -> mp4
    files = []
    t_acc = 0.0
    for i, sc in enumerate(spec.SCENES):
        f = os.path.join(out, f"s{i:02d}.mp4")
        files.append(f)
        nfr = int(round(durs[i] * FPS))
        if os.path.exists(f) and not os.environ.get("REDRAW"):
            t_acc += durs[i]
            continue
        caps = chunks_for(i)
        tmp = f + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for fr in range(nfr):
            tt = fr / FPS
            cap = next((c for (a, b, c) in caps if a <= tt < b), None)
            meta = {"asof": spec.ASOF, "caption": cap, "progress": (t_acc + tt) / total}
            frame = draw_scene(sc, tt, durs[i], meta)
            edge = min(tt / 0.25, (durs[i] - tt) / 0.25, 1.0)
            if edge < 1.0:
                frame = Image.blend(Image.new("RGB", (W, H), (6, 8, 20)), frame, max(0.0, edge))
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait() == 0:
            os.replace(tmp, f)
        t_acc += durs[i]
        print("scene", i, "done", flush=True)

    # 3) audio mix
    n = int(total * SR)
    mix = np.zeros(n)
    pos = 0.15
    starts = []
    wh = whoosh()
    for i, s in enumerate(voices):
        st = int((pos + 0.25) * SR)
        starts.append(pos + 0.25)
        mix[st:st + len(s)] += s * 0.95
        ws = int(pos * SR)
        mix[ws:ws + len(wh)] += wh[: max(0, min(len(wh), n - ws))]
        pos += durs[i]
    # upbeat bed, ducked under the voice
    from beat import make_beat
    from scipy.signal import lfilter
    music = make_beat(total, SR)[:n]
    voice_only = np.zeros(n)
    pos2 = 0.15
    for i, s_ in enumerate(voices):
        st = int((pos2 + 0.25) * SR)
        voice_only[st:st + len(s_)] += np.abs(s_)
        pos2 += durs[i]
    env = lfilter([1 - 0.9995], [1, -0.9995], (voice_only > 0.02).astype(float))
    env = np.clip(env * 3, 0, 1)
    gain = 0.11 - 0.065 * env
    mix += music * gain
    mix = np.clip(mix, -0.98, 0.98)
    sf.write(os.path.join(out, "mix.wav"), mix, SR)

    # 4) concat + mux
    lst = os.path.join(out, "list.txt")
    with open(lst, "w") as fh:
        for f in files:
            fh.write(f"file '{f}'\n")
    final = os.path.join(out, f"{spec.SLUG}.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", os.path.join(out, "mix.wav"),
                    "-map", "0:v", "-map", "1:a", "-vf", "scale=3840:2160:flags=lanczos,unsharp=5:5:0.4", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", final + ".tmp.mp4"], check=True)
    os.replace(final + ".tmp.mp4", final)

    # 5) captions (SRT): split each scene's text by sentence, time by length
    def ts(x):
        h, r = divmod(x, 3600); m, s = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s - int(s)) * 1000):03d}"
    srt, idx = [], 1
    for i, sc in enumerate(spec.SCENES):
        text = sc.get("caption", sc["say"])
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        vd = len(voices[i]) / SR
        tot = sum(len(p) for p in parts)
        cur = starts[i]
        for p in parts:
            dd = vd * len(p) / tot
            srt.append(f"{idx}\n{ts(cur)} --> {ts(cur + dd)}\n{p}\n")
            idx += 1
            cur += dd
    with open(os.path.join(out, f"{spec.SLUG}.srt"), "w") as fh:
        fh.write("\n".join(srt))
    print("final:", final)


if __name__ == "__main__":
    main(sys.argv[1])
