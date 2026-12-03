"""Turns composer events into a stereo WAV file. Needs only numpy.

Pipeline: add every note into one long mono buffer on disk, run it through a
soft low-pass plus a gentle reverb (one combined kernel, block by block),
normalise, fade in and out, and write 16-bit stereo. Level checks come back as a
small dict so you can see how loud and how even the result is.
"""
import wave
from pathlib import Path

import numpy as np

SR = 44100
TARGET_PEAK = 0.7  # about -3 dBFS
_t_cache = {}


def tvec(n):
    arr = _t_cache.get(n)
    if arr is None:
        if len(_t_cache) > 40:
            _t_cache.clear()
        arr = np.arange(n, dtype=np.float64) / SR
        _t_cache[n] = arr
    return arr


def partials(f, parts, vel):
    """Bell-like tone: sine partials, each (ratio, amount, decay seconds)."""
    n = int(max(p[2] for p in parts) * SR) + 1
    out = np.zeros(n)
    for ratio, amt, decay in parts:
        fr = f * ratio
        if fr > 9000:
            continue
        m = int(decay * SR)
        t = tvec(m)
        a0 = vel * amt
        env = a0 * (1e-4 / a0) ** (np.maximum(t - 0.006, 0) / (decay - 0.006))
        att = t < 0.006
        env[att] = a0 * t[att] / 0.006
        out[:m] += np.sin(2 * np.pi * fr * t) * env
    return out


def pluck(f, vel, dur, cut):
    """Plucked tone: triangle-wave harmonics that fade faster the higher they are."""
    m = int(dur * SR)
    t = tvec(m)
    env = vel * (1e-4 / vel) ** (t / dur) * np.minimum(t / 0.008, 1.0)
    out = np.zeros(m)
    for k in (1, 3, 5, 7, 9):
        if k > cut or f * k > 6000:
            break
        sign = -1.0 if ((k - 1) // 2) % 2 else 1.0
        out += sign * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (k - 1) * 1.1) / (k * k)
    return out * env * (8 / np.pi ** 2)


def pad(ev):
    """Warm chord bed: two slightly detuned sines per tone, slow fade in and out."""
    dur = ev["dur"]
    n = int((dur + 4.0) * SR)
    t = tvec(n)
    env_shape = np.minimum(t / 1.6, 1.0) * np.where(t < dur, 1.0, np.exp(-(t - dur) / 0.7))
    out = np.zeros(n)
    for f, amp in ev["tones"]:
        lo, hi = f * 2 ** (-5 / 1200), f * 2 ** (5 / 1200)
        out += (np.sin(2 * np.pi * lo * t) + np.sin(2 * np.pi * hi * t)) * (amp * 0.5)
    return out * env_shape


def voice(ev):
    kind = ev["kind"]
    if kind == "pluck":
        return pluck(ev["freq"], ev["vel"], ev["dur"], ev["cut"])
    f, v, style = ev["freq"], ev["vel"], ev["style"]
    if style == "musicbox":
        return partials(f, [(1, 1, 2.4), (2, 0.22, 1.0), (4.02, 0.08, 0.3)], v * 0.22)
    if style == "bells":
        return partials(f, [(1, 1, 3.4), (2.76, 0.3, 1.4), (5.4, 0.08, 0.5)], v * 0.2)
    if style == "harp":
        return pluck(f, v * 0.22, 2.6, 5)
    a = pluck(f, v * 0.22, 2.0, 3.2)  # felt piano
    b = partials(f, [(2, 0.25, 0.9)], v * 0.1)
    a[:len(b)] += b
    return a


def lowpass_fir(fc_hz, taps=255):
    n = np.arange(taps) - (taps - 1) / 2
    fc = fc_hz / SR
    h = 2 * fc * np.sinc(2 * fc * n) * np.hamming(taps)
    return h / h.sum()


def make_kernels(seed, rev_seconds=2.8, wet=0.55):
    """One kernel per ear: soft low-pass plus a gentle noise-based reverb tail."""
    rng = np.random.default_rng(seed)
    h = lowpass_fir(4200)
    kernels = []
    for _ in range(2):
        length = int(SR * rev_seconds)
        noise = np.convolve(rng.uniform(-1, 1, length), np.ones(3) / 3, mode="same")
        ir = noise * (1 - np.arange(length) / length) ** 3
        ir /= np.sqrt(np.sum(ir ** 2))
        wet_k = np.convolve(h, ir) * wet
        k = wet_k.copy()
        k[:len(h)] += h
        kernels.append(k)
    return kernels


def convolve_blocks(dry, n, kernels, workdir):
    k_len = len(kernels[0])
    block = SR * 5
    nfft = 1 << int(np.ceil(np.log2(block + k_len - 1)))
    kf = [np.fft.rfft(k, nfft) for k in kernels]
    outs = [np.memmap(Path(workdir) / f"out{c}.f32", dtype="float32", mode="w+", shape=(n + k_len,))
            for c in range(2)]
    for i in range(0, n, block):
        x = dry[i:i + block].astype(np.float64)
        spec = np.fft.rfft(x, nfft)
        for c in range(2):
            y = np.fft.irfft(spec * kf[c], nfft)[:len(x) + k_len - 1]
            outs[c][i:i + len(y)] += y.astype(np.float32)
    return outs


def finalize(outs, n_final, wav_path, fade_in=2.0, fade_out=6.0):
    chunk = SR * 10
    peak = 0.0
    for c in outs:
        for i in range(0, n_final, chunk):
            peak = max(peak, float(np.abs(c[i:min(n_final, i + chunk)]).max()))
    gain = TARGET_PEAK / peak if peak > 0 else 1.0
    fi, fo = int(fade_in * SR), int(fade_out * SR)
    rms_windows = []
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        for i in range(0, n_final, chunk):
            j = min(n_final, i + chunk)
            left = outs[0][i:j].astype(np.float64) * gain
            right = outs[1][i:j].astype(np.float64) * gain
            idx = np.arange(i, j)
            env = np.minimum(np.minimum(1.0, idx / fi), np.clip((n_final - idx) / fo, 0, 1))
            left *= env
            right *= env
            usable = (j - i) // SR * SR
            if usable:
                power = (left[:usable] ** 2 + right[:usable] ** 2) / 2
                rms_windows.append(np.sqrt(power.reshape(-1, SR).mean(axis=1)))
            inter = np.empty((j - i) * 2, dtype=np.int16)
            inter[0::2] = np.clip(left * 32767, -32768, 32767).astype(np.int16)
            inter[1::2] = np.clip(right * 32767, -32768, 32767).astype(np.int16)
            w.writeframes(inter.tobytes())
    rms = np.concatenate(rms_windows) if rms_windows else np.zeros(1)
    db = 20 * np.log10(rms + 1e-9)
    mid = db[3:-8] if len(db) > 14 else db
    rise = float(np.max(np.diff(mid))) if len(mid) > 1 else 0.0
    qa = {
        "peak_dbfs": round(20 * np.log10(TARGET_PEAK), 1),
        "median_level_dbfs": round(float(np.median(mid)), 1),
        "loudest_second_dbfs": round(float(np.max(mid)), 1),
        "biggest_jump_db": round(rise, 1),
        "warnings": [],
    }
    if rise > 10:
        qa["warnings"].append("A section gets much louder within one second. Listen before publishing.")
    if qa["loudest_second_dbfs"] - qa["median_level_dbfs"] > 12:
        qa["warnings"].append("Loudness is uneven. Listen before publishing.")
    return qa


def render(events, total_seconds, wav_path, workdir, seed=0, progress=True):
    workdir = Path(workdir)
    n_dry = int((total_seconds + 8) * SR)
    dry = np.memmap(workdir / "dry.f32", dtype="float32", mode="w+", shape=(n_dry,))
    ordered = sorted(events, key=lambda e: e["t"])
    last_pct = -1
    for idx, ev in enumerate(ordered):
        i = int(ev["t"] * SR)
        sig = pad(ev) if ev["kind"] == "pad" else voice(ev)
        j = min(n_dry, i + len(sig))
        if j > i:
            dry[i:j] += sig[:j - i].astype(np.float32)
        pct = int(100 * idx / max(1, len(ordered)))
        if progress and pct != last_pct and pct % 10 == 0:
            print(f"  notes {pct}%", flush=True)
            last_pct = pct
    dry.flush()
    if progress:
        print("  adding reverb", flush=True)
    outs = convolve_blocks(dry, n_dry, make_kernels(seed), workdir)
    n_final = int((total_seconds + 7) * SR)
    if progress:
        print("  writing audio", flush=True)
    return finalize(outs, n_final, wav_path)
