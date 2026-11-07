#!/usr/bin/env python3
"""
build_audio.py: TTS + timeline + musik + SFX untuk satu episode Shorts/Reels.

  python3 build_audio.py episodes/part1.json --voice-dir models/vits-piper-id_ID-news_tts-medium

Output (build/<episode>/):
  timeline.json / timeline.js : waktu scene, cue, kata, halaman caption (dibaca video.html)
  lines/*.wav                  : voice per kalimat (untuk QA pelafalan)
  voice.wav                    : narasi saja (sudah di-EQ + kompres)
  mix.wav                      : final mix 48 kHz, -14 LUFS (standar Shorts/Reels/TikTok)
  captions.srt                 : subtitle per kalimat (upload terpisah ke YouTube)

Semua musik dan SFX disintesis dari nol (numpy), jadi tidak ada aset berhak cipta.
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

SR = 44100
ROOT = Path(__file__).resolve().parent
STRIP = '.,!?:;…"\'()'
BREAK_RE = re.compile(r'[,.!?:;…]$')
RNG = np.random.default_rng(1337)


# ─────────────────────────────── teks & timing kata ───────────────────────────────
def core(tok):
    return tok.strip(STRIP)


def syllables(word):
    """Perkiraan jumlah suku kata Bahasa Indonesia = jumlah gugus vokal."""
    return max(1, len(re.findall(r'[aiueoéèê]+', word.lower())))


def tokenize(line, lex):
    toks = []
    for raw in line.split():
        c = core(raw)
        spoken_core = lex.get(c, c)
        lead = raw[: len(raw) - len(raw.lstrip(STRIP))]
        trail = raw[len(raw.rstrip(STRIP)):]
        toks.append(dict(
            text=raw, core=c, spoken=lead + spoken_core + trail,
            w=syllables(spoken_core), brk=bool(BREAK_RE.search(raw)),
        ))
    return toks


def trim(x, rel_db=-40, pad=0.03):
    a = np.abs(x)
    thr = a.max() * 10 ** (rel_db / 20)
    idx = np.flatnonzero(a > thr)
    s, e = max(0, idx[0] - int(pad * SR)), min(len(x), idx[-1] + int(pad * SR))
    y = x[s:e].astype(np.float32).copy()
    f = int(0.006 * SR)
    y[:f] *= np.linspace(0, 1, f)
    y[-f:] *= np.linspace(1, 0, f)
    return y


def find_gaps(x, min_gap=0.07):
    """Jeda hening di dalam kalimat (dipakai untuk menyelaraskan koma/titik)."""
    hop = int(0.01 * SR)
    n = len(x) // hop
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)
    thr = max(np.percentile(rms, 95) * 0.06, 1e-4)
    sil = rms < thr
    gaps, i = [], 0
    while i < n:
        if sil[i]:
            j = i
            while j < n and sil[j]:
                j += 1
            if i > 2 and j < n - 2 and (j - i) * 0.01 >= min_gap:
                gaps.append((i * 0.01, j * 0.01))
            i = j
        else:
            i += 1
    return gaps


def align(toks, dur, gaps):
    """Estimasi (start, end) tiap kata: tanda baca dipetakan ke jeda nyata,
    lalu durasi tiap segmen dibagi proporsional jumlah suku kata."""
    n = len(toks)
    W = [t['w'] for t in toks]
    total = float(sum(W))
    cum = np.cumsum(W)
    brk = [i for i in range(n - 1) if toks[i]['brk']]
    bounds, used, prev = [], set(), 0.0
    for i in brk:
        expect = dur * cum[i] / total
        cands = [(g1 - g0, k) for k, (g0, g1) in enumerate(gaps)
                 if k not in used and abs((g0 + g1) / 2 - expect) < 0.22 * dur and g0 > prev + 0.05]
        if cands:
            _, k = max(cands)
            used.add(k)
            bounds.append(gaps[k])
        else:
            e = max(expect, prev + 0.05)
            bounds.append((e, e))
        prev = bounds[-1][1]
    segs, a, s = [], 0, 0.0
    for bi, i in enumerate(brk):
        segs.append((a, i, s, bounds[bi][0]))
        a, s = i + 1, bounds[bi][1]
    segs.append((a, n - 1, s, dur))
    out = [None] * n
    for a, b, s, e in segs:
        ws = W[a: b + 1]
        tot = float(sum(ws))
        c = s
        for k, wv in enumerate(ws):
            d = (e - s) * wv / tot
            out[a + k] = (c, c + d)
            c += d
    return out


# ─────────────────────────────── TTS (Piper, offline) ───────────────────────────────
class TTS:
    def __init__(self, voice_dir, cfg, cache):
        from piper import PiperVoice, SynthesisConfig
        onnx = next(Path(voice_dir).glob('*.onnx'))
        self.voice = PiperVoice.load(str(onnx), config_path=str(onnx) + '.json')
        self.syn = SynthesisConfig(length_scale=cfg['length_scale'], noise_scale=cfg['noise_scale'],
                                   noise_w_scale=cfg['noise_w_scale'])
        self.key = json.dumps([onnx.name, cfg['length_scale'], cfg['noise_scale'], cfg['noise_w_scale']])
        self.cache = cache
        cache.mkdir(parents=True, exist_ok=True)

    def say(self, text):
        h = hashlib.sha1((self.key + text).encode()).hexdigest()[:16]
        p = self.cache / f'{h}.wav'
        if not p.exists():
            parts, sr = [], 22050
            for ch in self.voice.synthesize(text, syn_config=self.syn):
                sr = ch.sample_rate
                parts += [ch.audio_float_array, np.zeros(int(0.12 * sr), np.float32)]
            sf.write(p, np.concatenate(parts[:-1]), sr)
        x, sr = sf.read(p, dtype='float32')
        if sr != SR:
            g = math.gcd(SR, sr)
            x = signal.resample_poly(x, SR // g, sr // g).astype(np.float32)
        return trim(x)


# ─────────────────────────────── rekaman suara sendiri ───────────────────────────────
TAKE_EXT = {'.wav', '.m4a', '.mp3', '.ogg', '.opus', '.flac', '.aac'}


def load_take(path):
    """Decode rekaman (format apa pun yang dikenal ffmpeg, mis. m4a dari perekam HP) → mono 44.1 kHz.
    highpass membuang dengung AC/kipas, afftdn meredam desis latar ringan."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(path), '-ac', '1', '-ar', str(SR),
                        '-af', 'highpass=f=70,afftdn=nf=-25', '-f', 'f32le', '-'], capture_output=True)
    if r.returncode or not r.stdout:
        sys.exit(f'gagal membaca rekaman {path}: {r.stderr.decode(errors="ignore")[-400:]}')
    x = np.frombuffer(r.stdout, np.float32).copy()
    x = trim(x, rel_db=-32, pad=0.05)          # ambang lebih tinggi: noise floor mic HP > TTS
    return (x / (np.abs(x).max() + 1e-9) * 0.9).astype(np.float32)


def write_teleprompter(path, ep_name, manifest):
    rows = '\n'.join(f"| `{m['file'][:-4]}` | {m['text']} | {m['dur']:.1f} s | {m['source']} |" for m in manifest)
    path.write_text(f"""# Naskah rekaman suara: {ep_name}

Rekam **satu file per baris**, beri nama persis seperti kolom *File* (ekstensi bebas: .m4a/.wav/.mp3).
Simpan semuanya di satu folder, lalu jalankan:
`python3 build_audio.py episodes/{ep_name}.json --takes takes/{ep_name}`

Tips: ruangan kecil berisi kain (lemari baju) meredam gema · jarak HP ±15 cm, agak menyamping dari mulut ·
bicara 10–20% lebih cepat dari ngobrol biasa · rekam 2–3 kali, simpan yang paling berenergi.
Durasi TTS hanya acuan; timing caption, animasi, dan SFX menyesuaikan durasi rekamanmu otomatis.

| File | Ucapkan | Durasi TTS | Sumber saat ini |
|---|---|---|---|
{rows}
""", encoding='utf-8')


# ─────────────────────────────── sintesis SFX ───────────────────────────────
def tt(d):
    return np.arange(int(d * SR)) / SR


def noise(d):
    return RNG.standard_normal(int(d * SR))


def filt(x, kind, f):
    sos = signal.butter(4, f, btype=kind, fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def chirp_sine(f0, f1, d, curve='exp'):
    t = tt(d)
    f = f0 * (f1 / f0) ** (t / d) if curve == 'exp' else f0 + (f1 - f0) * t / d
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def sfx_thud():
    t = tt(0.4)
    x = chirp_sine(110, 40, 0.4) * np.exp(-t / 0.16)
    c = filt(noise(0.4), 'lowpass', 1800) * np.exp(-t / 0.012) * 0.6
    return np.tanh((x + c) * 1.6) * 0.9


def sfx_stamp():
    t = tt(0.4)
    b = filt(noise(0.4), 'bandpass', [700, 3500]) * np.exp(-t / 0.05) * 0.7
    return np.tanh(sfx_thud() + b)


def sfx_pop(f=700):
    t = tt(0.12)
    return chirp_sine(f, f * 1.9, 0.12) * np.exp(-t / 0.035) * 0.8


def sfx_pop3():
    out = np.zeros(int(0.5 * SR))
    for k, f in enumerate([600, 760, 960]):
        p = sfx_pop(f)
        i = int(k * 0.12 * SR)
        out[i:i + len(p)] += p
    return out


def sfx_whoosh(d=0.5):
    t = tt(d)
    bell = lambda c, w: np.exp(-((t - c) / w) ** 2)
    x = (filt(noise(d), 'lowpass', 700) * bell(d * 0.35, d * 0.25)
         + filt(noise(d), 'bandpass', [900, 2500]) * bell(d * 0.55, d * 0.2) * 0.7
         + filt(noise(d), 'highpass', 3500) * bell(d * 0.7, d * 0.15) * 0.5)
    return x / (np.abs(x).max() + 1e-9) * 0.7


def sfx_swipe():
    return sfx_whoosh(0.3)


def sfx_type(d):
    out = np.zeros(int((d + 0.1) * SR))
    t = 0.0
    while t < d:
        k = filt(noise(0.012), 'highpass', 2500) * np.exp(-tt(0.012) / 0.003) * RNG.uniform(0.25, 0.6)
        i = int(t * SR)
        out[i:i + len(k)] += k
        t += RNG.uniform(0.045, 0.1) + (0.18 if RNG.random() < 0.08 else 0)
    return out


def sfx_blip(k=0):
    f = 520 * 1.26 ** int(k)
    t = tt(0.1)
    return np.tanh(np.sin(2 * np.pi * f * t) * 2.5) * np.exp(-t / 0.03) * 0.45


def sfx_error():
    out = np.zeros(int(0.5 * SR))
    for s in (0.0, 0.22):
        t = tt(0.17)
        x = (np.sign(np.sin(2 * np.pi * 150 * t)) + np.sign(np.sin(2 * np.pi * 157 * t))) * 0.5
        x = filt(x, 'lowpass', 2200) * np.minimum(1, (0.17 - t) / 0.02)
        i = int(s * SR)
        out[i:i + len(x)] += x * 0.7
    return out


def sfx_alarm(d=1.1):
    t = tt(d)
    f = np.where((t * 2.8) % 1 < 0.5, 880, 660)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.tanh(np.sin(ph) * 3) * 0.25 * np.minimum(1, (d - t) / 0.15) * np.minimum(1, t / 0.02)


def sfx_scan():
    t = tt(0.8)
    return chirp_sine(500, 1600, 0.8) * (0.6 + 0.4 * np.sin(2 * np.pi * 18 * t)) * np.sin(np.pi * t / 0.8) * 0.3


def sfx_lock():
    out = np.zeros(int(0.35 * SR))
    for s, (a, b) in ((0.0, (3200, 4700)), (0.07, (2200, 3100))):
        t = tt(0.06)
        x = (np.sin(2 * np.pi * a * t) + np.sin(2 * np.pi * b * t)) * np.exp(-t / 0.012) * 0.45
        i = int(s * SR)
        out[i:i + len(x)] += x
    t = tt(0.2)
    th = np.sin(2 * np.pi * 120 * t) * np.exp(-t / 0.05) * 0.6
    i = int(0.07 * SR)
    out[i:i + len(th)] += th
    return out


def sfx_zap():
    t = tt(0.25)
    x = chirp_sine(1400, 140, 0.25) * np.exp(-t / 0.09) * 0.6
    x += filt(noise(0.25), 'highpass', 1500) * np.exp(-t / 0.03) * 0.35
    return x


def sfx_ding():
    t = tt(0.7)
    return (np.sin(2 * np.pi * 1318.5 * t) + 0.6 * np.sin(2 * np.pi * 1975.5 * t)) * np.exp(-t / 0.18) * 0.4


def tri(f, t):
    return 2 * np.abs(2 * ((f * t) % 1) - 1) - 1


def sfx_levelup():
    out = np.zeros(int(0.9 * SR))
    for k, m in enumerate([72, 76, 79, 84]):
        t = tt(0.35)
        f = 440 * 2 ** ((m - 69) / 12)
        x = (tri(f, t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)) * np.exp(-t / 0.12) * 0.45
        i = int(k * 0.065 * SR)
        out[i:i + len(x)] += x
    t = tt(0.9)
    out += np.sin(2 * np.pi * 2093 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 14 * t)) * np.exp(-t / 0.3) * 0.08
    return out


def sfx_glitch():
    out = np.zeros(int(0.3 * SR))
    for s in (0.0, 0.07, 0.12, 0.2):
        d = RNG.uniform(0.02, 0.05)
        x = np.round(noise(d) * 2) / 2 * 0.3
        x += np.sign(np.sin(2 * np.pi * RNG.uniform(200, 1800) * tt(d))) * 0.2
        i = int(s * SR)
        out[i:i + len(x)] += x[: len(out) - i]
    return out


def sfx_rumble():
    t = tt(1.1)
    env = np.sin(np.pi * np.clip(t / 1.1, 0, 1)) ** 0.7
    x = filt(noise(1.1), 'lowpass', 260) * 2.2 + np.sin(2 * np.pi * 48 * t) * 0.5
    return np.tanh(x * env) * 0.8


def sfx_powerdown():
    d = 1.1
    t = tt(d)
    f = 420 * (25 / 420) ** (t / d)
    ph = np.cumsum(f) / SR
    x = sum(np.sin(2 * np.pi * k * ph) / k for k in range(1, 8))
    return filt(x, 'lowpass', 1800) * np.exp(-t / 0.5) * 0.55


def sfx_hit():
    t = tt(1.6)
    k = sfx_thud()
    crash = filt(noise(1.6), 'highpass', 4000) * np.exp(-t / 0.45) * 0.35
    sub = np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.6) * 0.5
    out = crash + sub
    out[: len(k)] += k
    return np.tanh(out)


SFX = {
    'thud': (sfx_thud, 0.55), 'stamp': (sfx_stamp, 0.6), 'pop': (sfx_pop, 0.45), 'pop3': (sfx_pop3, 0.45),
    'whoosh': (sfx_whoosh, 0.45), 'swipe': (sfx_swipe, 0.45), 'type': (sfx_type, 0.5), 'blip': (sfx_blip, 0.55),
    'error': (sfx_error, 0.5), 'alarm': (sfx_alarm, 0.45), 'scan': (sfx_scan, 0.5), 'lock': (sfx_lock, 0.55),
    'zap': (sfx_zap, 0.5), 'ding': (sfx_ding, 0.5), 'levelup': (sfx_levelup, 0.6), 'glitch': (sfx_glitch, 0.45),
    'rumble': (sfx_rumble, 0.6), 'powerdown': (sfx_powerdown, 0.7), 'hit': (sfx_hit, 0.75),
}
IMPACT = {'thud': 16, 'stamp': 20, 'error': 22, 'hit': 30, 'powerdown': 10, 'rumble': 9, 'lock': 5}


def render_sfx(name):
    base, _, arg = name.partition(':')
    fn, gain = SFX[base]
    x = fn(float(arg)) if arg else fn()
    return np.asarray(x, np.float32) * gain


# ─────────────────────────────── musik prosedural ───────────────────────────────
def mhz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def place(buf, x, t0, gain=1.0, pan=0.0):
    i = int(round(t0 * SR))
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), len(buf) - i)
    if n <= 0:
        return
    if buf.ndim == 1:
        buf[i:i + n] += x[:n] * gain
    else:
        l, r = math.cos((pan + 1) * math.pi / 4) * 1.4142, math.sin((pan + 1) * math.pi / 4) * 1.4142
        buf[i:i + n, 0] += x[:n] * gain * l
        buf[i:i + n, 1] += x[:n] * gain * r


def saw_add(f, t, h=10):
    return sum(np.sin(2 * np.pi * k * f * t) / k for k in range(1, h + 1) if k * f < SR / 2.2)


def build_music(T, bpm, problem_env, master_env):
    beat = 60.0 / bpm
    bar = 4 * beat
    s16 = beat / 4
    N = int(T * SR) + SR
    drums, bass, arp, pad = (np.zeros((N, 2), np.float32) for _ in range(4))
    t = tt(0.45)
    kick = np.tanh(chirp_sine(150, 45, 0.45) * np.exp(-t / 0.17) * 1.8)
    t = tt(0.25)
    snare = filt(noise(0.25), 'bandpass', [1500, 6500]) * np.exp(-t / 0.06) * 0.55 + np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.05) * 0.35
    t = tt(0.05)
    hat = filt(noise(0.05), 'highpass', 7500) * np.exp(-t / 0.012)
    prog = [([57, 60, 64], 33), ([53, 57, 60], 29), ([48, 52, 55], 36), ([55, 59, 62], 31)]  # Am F C G
    arp_pat = [0, 1, 2, 3, 2, 1, 0, 1, 0, 2, 3, 2, 1, 2, 0, 3]
    nbars = int(T / bar) + 2
    for b in range(nbars):
        tb = b * bar
        chord, broot = prog[b % 4]
        for q in range(4):
            tq = tb + q * beat
            if q in (0, 2) or (q == 3 and b % 2 == 1):
                place(drums, kick, tq + (beat / 2 if q == 3 else 0), 0.9)
            if q in (1, 3):
                place(drums, snare, tq, 0.55)
        for e in range(8):
            place(drums, hat, tb + e * beat / 2 + beat / 4, 0.32 if e % 2 else 0.22, pan=0.25)
        tn = tt(beat / 2 * 0.95)
        for e in range(8):
            f = mhz(broot + (12 if e in (3, 7) else 0))
            env = np.minimum(1, tn / 0.004) * (0.55 + 0.45 * np.exp(-tn / 0.09)) * np.minimum(1, (tn[-1] - tn) / 0.02 + 1e-3)
            place(bass, saw_add(f, tn, 12) * env * 0.5, tb + e * beat / 2)
        tp = tt(0.32)
        tones = [m + 12 for m in chord] + [chord[0] + 24]
        for st in range(16):
            f = mhz(tones[arp_pat[st]])
            x = (np.sin(2 * np.pi * f * tp) + 0.35 * np.sin(4 * np.pi * f * tp)) * np.exp(-tp / 0.09) * 0.22
            place(arp, x, tb + st * s16, pan=-0.35)
            place(arp, x * 0.35, tb + st * s16 + 3 * s16, pan=0.45)  # echo 3/16
        tpad = tt(bar + 0.5)
        penv = np.minimum(1, tpad / 0.35) * np.minimum(1, (bar + 0.5 - tpad) / 0.5)
        for m in chord:
            for det, pan in ((-0.07, -0.6), (0.07, 0.6)):
                place(pad, saw_add(mhz(m + det), tpad, 6) * penv * 0.07, tb, pan=pan)
    pad = signal.sosfilt(signal.butter(2, 1400, 'lowpass', fs=SR, output='sos'), pad, axis=0)
    full = drums + bass * 0.9 + arp + pad
    muff = signal.sosfilt(signal.butter(4, 380, 'lowpass', fs=SR, output='sos'), drums + bass + pad, axis=0) * 1.5
    pe = problem_env[:N, None]
    music = full * (1 - pe) + muff * pe
    music = music[:N] * master_env[:N, None]
    return music / (np.abs(music).max() + 1e-9)


def smooth_env(points, T, ramp=0.25):
    """points: list of (t0, t1, value). Envelope 0..1 dengan ramp linear."""
    N = int(T * SR) + SR
    env = np.zeros(N, np.float32)
    for t0, t1, v in points:
        env[int(t0 * SR): int(t1 * SR)] = v
    k = int(ramp * SR)
    if k > 1:
        env = np.convolve(env, np.ones(k) / k, mode='same').astype(np.float32)
    return env


# ─────────────────────────────── ffmpeg helpers ───────────────────────────────
def ff(*args):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-y', *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return r.stderr


def loudnorm(src, dst, I=-14, TP=-1.5, LRA=11):
    out = ff('-i', str(src), '-af', f'loudnorm=I={I}:TP={TP}:LRA={LRA}:print_format=json', '-f', 'null', '-')
    m = json.loads(out[out.rindex('{'): out.rindex('}') + 1])
    flt = (f"loudnorm=I={I}:TP={TP}:LRA={LRA}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
           f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    ff('-i', str(src), '-af', flt, '-ar', '48000', '-c:a', 'pcm_s16le', str(dst))
    return m


def srt_ts(s):
    ms = int(round(s * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


# ─────────────────────────────── main ───────────────────────────────
def resolve_anchor(spec, sc):
    m = re.match(r'^(.*?)([+-]\d+(?:\.\d+)?)?$', spec.strip())
    base, off = m.group(1), float(m.group(2) or 0)
    if base == 'start':
        t = sc['start']
    elif base == 'end':
        t = sc['end']
    elif base == 'speech_end':
        t = sc['speech_end']
    elif base.startswith('w'):
        t = sc['words'][int(base[1:])]['start']
    elif base.startswith('@'):
        word, _, nth = base[1:].partition('#')
        hits = [w for w in sc['words'] if w['core'].lower() == word.lower()] or \
               [w for w in sc['words'] if w['core'].lower().startswith(word.lower())]
        if not hits:
            sys.exit(f"[{sc['id']}] anchor '{spec}' tidak ditemukan di narasi")
        t = hits[int(nth or 1) - 1]['start']
    else:
        sys.exit(f"[{sc['id']}] anchor tidak dikenal: {spec}")
    return round(float(t + off), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('episode')
    ap.add_argument('--voice-dir', default=str(ROOT / 'models' / 'vits-piper-id_ID-news_tts-medium'))
    ap.add_argument('--out', default=None)
    ap.add_argument('--takes', default=None,
                    help='folder rekaman suaramu sendiri: <NN>_<scene>_<baris>.(wav|m4a|mp3|ogg|opus|flac). '
                         'Baris tanpa rekaman otomatis pakai TTS.')
    a = ap.parse_args()

    ep_path = Path(a.episode)
    ep = json.loads(ep_path.read_text(encoding='utf-8'))
    out = Path(a.out) if a.out else ROOT / 'build' / ep_path.stem
    (out / 'lines').mkdir(parents=True, exist_ok=True)
    V, lex = ep['voice'], ep.get('lexicon', {})
    tts = None  # dimuat hanya jika ada baris yang belum direkam
    takes = Path(a.takes) if a.takes else None
    if takes and not takes.is_dir():
        sys.exit(f'folder --takes tidak ditemukan: {takes}')

    voice = np.zeros(int(400 * SR), np.float32)
    scenes, cursor, manifest = [], 0.0, []
    for si, sc in enumerate(ep['scenes']):
        start = cursor
        st = V['lead_in'] if si == 0 else start + V['scene_head']
        words = []
        for li, line in enumerate(sc['lines']):
            # baris bisa string, atau {"text": ..., "pause_after": detik} untuk jeda dramatis
            pause = V['sentence_gap']
            if isinstance(line, dict):
                pause = line.get('pause_after', pause)
                line = line['text']
            toks = tokenize(line, lex)
            # "..." membuat Piper berhalusinasi (terdeteksi lewat qa_asr.py) → ganti titik untuk TTS saja
            spoken = ' '.join(t['spoken'] for t in toks).replace('...', '.').replace('…', '.')
            name = f'{si:02d}_{sc["id"]}_{li}'
            take = next((p for p in sorted(takes.glob(name + '.*')) if p.suffix.lower() in TAKE_EXT), None) if takes else None
            if take:
                x, source = load_take(take), 'rekaman'
            else:
                if tts is None:
                    tts = TTS(a.voice_dir, V, ROOT / 'build' / '.tts-cache')
                x, source = tts.say(spoken), 'tts'
            dur = len(x) / SR
            place(voice, x, st)
            sf.write(out / 'lines' / f'{name}.wav', x, SR)
            manifest.append(dict(file=f'{name}.wav', text=line, spoken=spoken, source=source, dur=round(dur, 2)))
            for tk, (w0, w1) in zip(toks, align(toks, dur, find_gaps(x))):
                words.append(dict(text=tk['text'], core=tk['core'], start=round(st + w0, 3),
                                  end=round(st + w1, 3), line=li, brk=tk['brk']))
            st += dur + (pause if li < len(sc['lines']) - 1 else 0)
        end = st + sc.get('tail', V['scene_tail'])
        S = dict(id=sc['id'], mood=sc.get('mood', 'hype'), level=sc.get('level'), start=round(start, 3),
                 end=round(end, 3), speech_end=round(st, 3), words=words, cues={}, sfx=[])
        for name, cue in sc.get('cues', {}).items():
            S['cues'][name] = resolve_anchor(cue['at'], S)
            if cue.get('sfx'):
                S['sfx'].append((S['cues'][name], cue['sfx']))
        scenes.append(S)
        cursor = end
    T = round(cursor, 3)

    # ── event global: level up, impact (camera shake), flash, transisi ──
    levelups, impacts, sfx_events = [], [], []
    for i, S in enumerate(scenes):
        if i > 0:
            sfx_events.append((S['start'] - 0.2, 'whoosh'))
        if S['level'] and 'lvlup' in S['cues']:
            levelups.append(dict(t=S['cues']['lvlup'], level=S['level']))
        for t0, name in S['sfx']:
            sfx_events.append((t0, name))
            base = name.split(':')[0]
            if base in IMPACT:
                impacts.append(dict(t=t0, a=IMPACT[base], kind=base))

    # ── halaman caption (maks 3 kata / 18 karakter, pecah di tanda baca) ──
    pages = []
    for S in scenes:
        cur = []
        W = S['words']
        for i, w in enumerate(W):
            cur.append(w)
            nxt = W[i + 1] if i + 1 < len(W) else None
            chars = sum(len(x['text']) for x in cur) + len(cur) - 1
            rest = [x for x in W[i + 1:] if x['line'] == w['line']]
            lonely = len(rest) == 1 and len(rest[0]['text']) <= 3   # jangan sisakan "2." sendirian
            if (nxt is None or w['brk'] or nxt['line'] != w['line']
                    or ((len(cur) >= 3 or chars + 1 + len(nxt['text']) > 18) and not lonely)):
                pages.append(cur)
                cur = []
    page_out = []
    for k, p in enumerate(pages):
        s0 = p[0]['start'] - 0.04
        e0 = p[-1]['end'] + 0.3
        if k + 1 < len(pages):
            e0 = min(e0, pages[k + 1][0]['start'] - 0.04)
        page_out.append(dict(start=round(s0, 3), end=round(e0, 3),
                             words=[dict(text=w['text'], start=w['start'], end=w['end']) for w in p]))

    # ── SRT per kalimat ──
    cues_srt = []
    for S in scenes:
        for li in sorted({w['line'] for w in S['words']}):
            ws = [w for w in S['words'] if w['line'] == li]
            cues_srt.append([ws[0]['start'], ws[-1]['end'] + 0.2, ' '.join(w['text'] for w in ws)])
    for k in range(len(cues_srt) - 1):                      # subtitle tidak boleh tumpang tindih
        cues_srt[k][1] = min(cues_srt[k][1], cues_srt[k + 1][0] - 0.02)
    srt = [f"{n}\n{srt_ts(a0)} --> {srt_ts(a1)}\n{txt}\n" for n, (a0, a1, txt) in enumerate(cues_srt, 1)]
    (out / 'captions.srt').write_text('\n'.join(srt), encoding='utf-8')

    # ── voice: EQ + kompresi via ffmpeg ──
    voice = voice[: int((T + 1) * SR)]
    sf.write(out / 'voice_raw.wav', voice, SR, subtype='FLOAT')
    ff('-i', str(out / 'voice_raw.wav'), '-af',
       'highpass=f=75,equalizer=f=260:t=q:w=1.2:g=-2,equalizer=f=3200:t=q:w=1.0:g=3,'
       'acompressor=threshold=-22dB:ratio=3:attack=4:release=90:makeup=3,alimiter=limit=0.9',
       '-c:a', 'pcm_f32le', str(out / 'voice.wav'))
    vproc, _ = sf.read(out / 'voice.wav', dtype='float32')
    N = int((T + 1) * SR)
    vproc = np.pad(vproc, (0, max(0, N - len(vproc))))[:N]

    # ── musik: mood "problem" = musik teredam, cliffhanger = musik mati ──
    prob = [(S['start'], S['end'], 1.0) for S in scenes if S['mood'] == 'problem']
    problem_env = smooth_env(prob, T + 1, 0.3)
    master = [(0, T + 1, 1.0)]
    cl = next((S for S in scenes if S['id'] == 'cliff'), None)
    if cl and 'penuh' in cl['cues'] and 'part2' in cl['cues']:
        master = [(0, cl['cues']['penuh'] + 0.15, 1.0), (cl['cues']['part2'], T + 1, 1.0)]
    master_env = smooth_env(master, T + 1, 0.06)
    fade = int(1.2 * SR)
    e = int(T * SR)
    master_env[e - fade: e] *= np.linspace(1, 0, fade)
    master_env[e:] = 0
    music = build_music(T + 1, ep['music']['bpm'], problem_env, master_env)[:N]

    # ── ducking musik saat narasi ──
    hop = int(0.01 * SR)
    nf = N // hop
    rms = np.sqrt((vproc[: nf * hop].reshape(nf, hop) ** 2).mean(1))
    speak = (rms > 0.02).astype(np.float32)
    sm = np.zeros_like(speak)
    for i in range(1, nf):
        coef = 0.35 if speak[i] > sm[i - 1] else 0.035  # attack ~30 ms, release ~300 ms
        sm[i] = sm[i - 1] + coef * (speak[i] - sm[i - 1])
    duck = np.interp(np.arange(N) / hop, np.arange(nf), 1 - 0.62 * sm).astype(np.float32)

    sfx = np.zeros(N, np.float32)
    for t0, name in sorted(sfx_events):
        place(sfx, render_sfx(name), t0)

    mix = music * (0.34 * duck)[:, None] + vproc[:, None] * 0.95 + sfx[:, None] * 0.75
    mix /= max(1.0, np.abs(mix).max() / 0.95)
    sf.write(out / 'mix_pre.wav', mix, SR, subtype='FLOAT')
    m = loudnorm(out / 'mix_pre.wav', out / 'mix.wav')

    tl = dict(series=ep['series'], part=ep['part'], title=ep['title'], fps=ep['fps'], width=ep['width'],
              height=ep['height'], duration=T, levels=ep['levels'], levelups=levelups, impacts=impacts,
              pages=page_out, sfx=[dict(t=round(t, 3), name=n) for t, n in sorted(sfx_events)],
              scenes=[{k: v for k, v in S.items() if k != 'sfx'} for S in scenes])
    js = json.dumps(tl, ensure_ascii=False, indent=1)
    (out / 'timeline.json').write_text(js, encoding='utf-8')
    (out / 'timeline.js').write_text('window.TIMELINE = ' + js + ';\n', encoding='utf-8')
    (out / 'lines' / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    write_teleprompter(out / 'REKAM_SUARA.md', ep_path.stem, manifest)
    n_take = sum(m['source'] == 'rekaman' for m in manifest)
    print(f'suara: {n_take} baris rekamanmu, {len(manifest) - n_take} baris TTS  → naskah rekaman: {out / "REKAM_SUARA.md"}')
    (out / 'voice_raw.wav').unlink()

    print(f'durasi: {T:.2f}s | scene: {len(scenes)} | halaman caption: {len(page_out)} | '
          f'loudness asal: {m["input_i"]} LUFS → -14 LUFS')
    for S in scenes:
        print(f"  {S['id']:<9} {S['start']:6.2f} → {S['end']:6.2f}  ({S['end'] - S['start']:4.1f}s)  cues={S['cues']}")


if __name__ == '__main__':
    main()
