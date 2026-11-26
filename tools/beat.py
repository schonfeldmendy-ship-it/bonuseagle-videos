"""Upbeat background track, synthesized from scratch (royalty-free: we made it).

make_beat(seconds, sr) -> float32 mono array, peak ~0.9.
Pop progression Am-F-C-G at 104 BPM: kick, clap, hats, sub bass,
pumping chord pad and a plucky arpeggio.
"""
import numpy as np
from scipy.signal import butter, lfilter

BPM = 104


def _bp(x, lo, hi, sr, order=2):
    b, a = butter(order, [lo / (sr / 2), hi / (sr / 2)], btype="band")
    return lfilter(b, a, x)


def _lp(x, f, sr, order=2):
    b, a = butter(order, f / (sr / 2), btype="low")
    return lfilter(b, a, x)


def _hp(x, f, sr, order=2):
    b, a = butter(order, f / (sr / 2), btype="high")
    return lfilter(b, a, x)


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def make_beat(seconds, sr=24000, seed=7):
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    beat = 60.0 / BPM
    out_drums = np.zeros(n)
    out_bass = np.zeros(n)
    out_pad = np.zeros(n)
    out_arp = np.zeros(n)

    # one-shot samples
    t = np.arange(int(0.45 * sr)) / sr
    f_k = 45 + 95 * np.exp(-t / 0.035)
    kick = np.sin(2 * np.pi * np.cumsum(f_k) / sr) * np.exp(-t / 0.18)
    kick += 0.3 * np.exp(-t / 0.004) * rng.standard_normal(len(t))  # click
    kick *= 0.95

    tc = np.arange(int(0.3 * sr)) / sr
    clap = _bp(rng.standard_normal(len(tc)), 900, 4200, sr) * np.exp(-tc / 0.09)
    clap += 0.4 * np.sin(2 * np.pi * 190 * tc) * np.exp(-tc / 0.05)
    clap = clap / np.max(np.abs(clap)) * 0.55

    th = np.arange(int(0.06 * sr)) / sr
    hat = _hp(rng.standard_normal(len(th)), 7000, sr) * np.exp(-th / 0.012)
    hat = hat / np.max(np.abs(hat)) * 0.18
    to = np.arange(int(0.25 * sr)) / sr
    ohat = _hp(rng.standard_normal(len(to)), 6500, sr) * np.exp(-to / 0.08)
    ohat = ohat / np.max(np.abs(ohat)) * 0.14

    def put(buf, smp, pos):
        s = int(pos * sr)
        if s >= n:
            return
        e = min(n, s + len(smp))
        buf[s:e] += smp[: e - s]

    chords = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [48, 52, 55]), (55, [55, 59, 62])]  # Am F C G
    bars = int(seconds / (4 * beat)) + 2
    kick_times = []
    for b in range(bars):
        t0 = b * 4 * beat
        root, tri = chords[b % 4]
        intro = b < 2
        # drums
        if not intro:
            for k in (0, 2, 2.5):
                put(out_drums, kick, t0 + k * beat)
                kick_times.append(t0 + k * beat)
            for k in (1, 3):
                put(out_drums, clap, t0 + k * beat)
        for e in range(8):
            swing = 0.03 * beat if e % 2 else 0
            put(out_drums, hat * (0.7 if e % 2 else 1.0), t0 + e * beat / 2 + swing)
        if not intro:
            put(out_drums, ohat, t0 + 1.5 * beat)
            put(out_drums, ohat, t0 + 3.5 * beat)
        # bass: 8ths on root, octave pop on the last
        if not intro:
            for e in range(8):
                m = root - 24 + (12 if e == 7 else 0)
                dur = beat / 2 * 0.9
                tb = np.arange(int(dur * sr)) / sr
                fr = mtof(m)
                tone = np.sin(2 * np.pi * fr * tb) + 0.35 * np.sign(np.sin(2 * np.pi * fr * tb))
                env = np.minimum(1, tb / 0.005) * np.exp(-tb / 0.25)
                put(out_bass, tone * env * 0.45, t0 + e * beat / 2)
        # pad: soft detuned saws, whole bar
        dur = 4 * beat
        tp = np.arange(int(dur * sr)) / sr
        pad = np.zeros(len(tp))
        for m in tri:
            for det in (-0.08, 0.08):
                fr = mtof(m + det)
                pad += 2 * ((tp * fr) % 1) - 1
        env = np.minimum(1, tp / 0.25) * np.minimum(1, (dur - tp) / 0.2)
        put(out_pad, pad * env * 0.06, t0)
        # arp: 16ths over chord tones, two octaves up
        if b >= 2:
            pattern = [0, 1, 2, 1, 0, 2, 1, 2] * 2
            for s in range(16):
                m = tri[pattern[s] % 3] + 24 + (12 if s in (6, 14) else 0)
                da = beat / 4
                ta = np.arange(int(da * 1.6 * sr)) / sr
                fr = mtof(m)
                tone = 2 * np.abs(2 * ((ta * fr) % 1) - 1) - 1  # triangle
                env = np.exp(-ta / 0.09)
                put(out_arp, tone * env * 0.11, t0 + s * da)

    out_pad = _lp(out_pad, 1800, sr)
    out_arp = _lp(out_arp, 5200, sr)
    out_bass = _lp(out_bass, 900, sr)

    # sidechain pump on pad/arp/bass after each kick
    pump = np.ones(n)
    tt = np.arange(int(0.3 * sr)) / sr
    curve = 1 - 0.55 * np.exp(-tt / 0.09)
    for kt in kick_times:
        s = int(kt * sr)
        e = min(n, s + len(curve))
        if s < n:
            pump[s:e] = np.minimum(pump[s:e], curve[: e - s])
    mix = out_drums + (out_bass * 0.9 + out_pad + out_arp) * pump
    # fades
    tline = np.arange(n) / sr
    mix *= np.minimum(1, np.minimum(tline / 1.0, (seconds - tline) / 3.0)).clip(0, 1)
    mix = np.tanh(mix * 1.2)
    return (mix / (np.max(np.abs(mix)) + 1e-9) * 0.9).astype(np.float32)


if __name__ == "__main__":
    import soundfile as sf
    sf.write("tests/beat.wav", make_beat(30), 24000)
    print("ok")
