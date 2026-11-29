#!/usr/bin/env bash
# fetch_models.sh: unduh model TTS (wajib) + Whisper untuk QA pelafalan (opsional).
# [HOST-KALI]  bash fetch_models.sh            → hanya TTS (~67 MB)
# [HOST-KALI]  bash fetch_models.sh --qa       → + Whisper small (~640 MB)
#
# Kenapa hash di-pin? Model .onnx dieksekusi oleh onnxruntime di mesinmu. Tarball yang ditukar
# di tengah jalan (MITM, mirror jahat, akun rilis dibobol) = supply-chain attack. Hash SHA-256 di
# bawah ini diambil saat pipeline dibuat (trust-on-first-use); kalau tidak cocok, skrip berhenti.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p models
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download"

fetch() {  # fetch <url> <file> <sha256|"">
  local url="$1" file="$2" want="$3"
  [[ -f "models/$file" ]] || curl -fL --retry 4 --retry-delay 2 -o "models/$file" "$url"
  local got; got=$(sha256sum "models/$file" | cut -d' ' -f1)
  if [[ -n "$want" && "$got" != "$want" ]]; then
    echo "✗ HASH TIDAK COCOK untuk $file"; echo "  expected $want"; echo "  got      $got"; rm -f "models/$file"; exit 1
  fi
  echo "✓ $file  sha256=$got"
  tar -xjf "models/$file" -C models && rm -f "models/$file"
}

fetch "$BASE/tts-models/vits-piper-id_ID-news_tts-medium.tar.bz2" \
      "vits-piper-id_ID-news_tts-medium.tar.bz2" \
      "634b0169fe41c368e9fafe128f30647f9e0301e852ce503cd78146db524f1f12"

if [[ "${1:-}" == "--qa" ]]; then
  # belum di-pin: catat hash yang tercetak, lalu isi argumen ketiga untuk unduhan berikutnya
  fetch "$BASE/asr-models/sherpa-onnx-whisper-small.tar.bz2" "sherpa-onnx-whisper-small.tar.bz2" ""
fi
echo "Selesai. Model ada di ./models/"
