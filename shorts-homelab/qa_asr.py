#!/usr/bin/env python3
"""
qa_asr.py: QA pelafalan TTS memakai Whisper (offline, sherpa-onnx).

Ide: kalau Whisper bisa mentranskripsi istilah teknis dengan benar, kemungkinan besar
pendengar manusia juga bisa. Istilah yang gagal → perbaiki ejaan di "lexicon" episode.

  python3 qa_asr.py build/part1 --whisper-dir models/sherpa-onnx-whisper-small
"""
import argparse
import difflib
import json
import re
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal


def norm(s):
    s = s.lower().replace('-', ' ')
    return re.sub(r'[^a-z0-9 ]+', '', s).split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('build_dir')
    ap.add_argument('--whisper-dir', required=True)
    a = ap.parse_args()

    import sherpa_onnx
    d = Path(a.whisper_dir)
    pre = sorted(d.glob('*-encoder.int8.onnx'))[0].name.split('-encoder')[0]
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(d / f'{pre}-encoder.int8.onnx'), decoder=str(d / f'{pre}-decoder.int8.onnx'),
        tokens=str(d / f'{pre}-tokens.txt'), language='id', task='transcribe', num_threads=4)

    lines_dir = Path(a.build_dir) / 'lines'
    scores = []
    for item in json.loads((lines_dir / 'manifest.json').read_text(encoding='utf-8')):
        x, sr = sf.read(lines_dir / item['file'], dtype='float32')
        x = signal.resample_poly(x, 16000 // 100, sr // 100).astype(np.float32)
        x = np.concatenate([np.zeros(4000, np.float32), x, np.zeros(8000, np.float32)])
        st = rec.create_stream()
        st.accept_waveform(16000, x)
        rec.decode_stream(st)
        hyp = st.result.text.strip()
        ref_w, hyp_w = norm(item['text']), norm(hyp)
        ratio = difflib.SequenceMatcher(None, ref_w, hyp_w).ratio()
        scores.append(ratio)
        flag = 'OK ' if ratio >= 0.8 else 'CEK'
        print(f'[{flag}] {ratio:.2f}  {item["file"]}\n   naskah : {item["text"]}\n   whisper: {hyp}\n')
    print(f'rata-rata kemiripan kata: {np.mean(scores):.2f}')


if __name__ == '__main__':
    main()
