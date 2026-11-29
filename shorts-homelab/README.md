# Homelab dari Nol: pipeline video Shorts/Reels

Video vertikal 1080×1920 bergaya "Kamu membangun…" untuk pemula cybersecurity.
**Part 1** (75 detik): laptop + HP → Termux → VirtualBox → pilih OS → Host-Only →
RAM habis → mini PC + Proxmox → jaringan datar → pfSense → Wazuh → *cliffhanger*.

Hasil render: [`out/homelab_part1.mp4`](out/homelab_part1.mp4) · cover: [`out/cover_part1.png`](out/cover_part1.png) ·
subtitle: [`out/homelab_part1.srt`](out/homelab_part1.srt) · bahan upload: [`UPLOAD_KIT.md`](UPLOAD_KIT.md)

## Arsitektur

```
episodes/part1.json ─┬─► build_audio.py ──► build/part1/timeline.js  (waktu scene, cue, kata, caption)
 (naskah, lexicon     │    ├ Piper TTS (offline, Bahasa Indonesia)
  pelafalan, cue)     │    ├ timing per kata (deteksi jeda + bobot suku kata)
                      │    ├ musik + SFX disintesis numpy (bebas hak cipta)
                      │    └ ducking + loudnorm -14 LUFS ──► build/part1/mix.wav
                      │
                      ├─► qa_asr.py ── Whisper mentranskripsi tiap kalimat → deteksi salah ucap
                      │
video.html ◄──────────┘  renderFrame(t) deterministik di <canvas>
   │                     (preview: buka di browser · produksi: dirender per frame)
render.js ── Playwright/Chromium ──JPEG pipe──► ffmpeg (H.264 + AAC) ──► out/homelab_part1.mp4
```

Satu sumber kebenaran: semua animasi menempel ke **cue** di JSON (`"at": "@Proxmox-0.1"` = 0,1 detik
sebelum kata "Proxmox" diucapkan). Ganti naskah → audio, caption, SFX, dan animasi ikut bergeser otomatis.

## Setup di Kali  `[HOST-KALI]`

```bash
sudo apt install -y ffmpeg fonts-inter fonts-jetbrains-mono fonts-noto-color-emoji imagemagick
cd ~/myProjects/shorts-homelab
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
npm install && npx playwright install chromium
bash fetch_models.sh            # tambahkan --qa untuk Whisper (QA pelafalan)
```

Kenapa venv? Kali (Debian) mengunci pip sistem (PEP 668). Paket proyek di venv tidak bisa merusak
tool Kali lain, dan sebaliknya.

## Pakai

```bash
python3 build_audio.py episodes/part1.json          # ±25 detik
python3 qa_asr.py build/part1 --whisper-dir models/sherpa-onnx-whisper-small   # opsional
node render.js part1 --stills 1,10,25,40            # cek visual cepat → build/part1/stills/
node render.js part1                                # render penuh → out/
```

Preview interaktif: jalankan `python3 -m http.server 8000` di folder ini, lalu buka
`http://localhost:8000/video.html?ep=part1` (seek bar + audio).

## Ganti TTS dengan suaramu sendiri (disarankan sebelum monetisasi)

1. Buka [`episodes/REKAM_SUARA_part1.md`](episodes/REKAM_SUARA_part1.md) di HP. Isinya 19 baris, satu file per baris.
2. Rekam dengan aplikasi perekam bawaan HP. Beri nama file persis seperti kolom *File* (mis. `00_hook_0.m4a`).
3. Pindahkan ke laptop, lalu render:

```bash
# [HOST-KALI]
mkdir -p takes/part1 && cp ~/Downloads/0*_*.m4a takes/part1/
python3 build_audio.py episodes/part1.json --takes takes/part1
python3 qa_asr.py build/part1 --whisper-dir models/sherpa-onnx-whisper-small   # opsional: cek artikulasi
node render.js part1
```

Baris yang belum direkam otomatis memakai TTS, jadi kamu bisa merekam bertahap. Caption, animasi, dan SFX
menyesuaikan durasi rekamanmu karena semuanya dihitung dari audio. Hening di awal/akhir rekaman dipangkas
otomatis, dan dengung/desis ringan diredam (`highpass` + `afftdn`).

`takes/` sengaja ada di `.gitignore`. Rekaman suara bersih per kalimat adalah bahan ideal untuk **voice cloning**.
Kalau repo ini publik, siapa pun bisa melatih tiruan suaramu untuk penipuan ("ini aku, transfer dulu").

## Membuat Part 2

1. Salin `episodes/part1.json` → `episodes/part2.json`, lalu ubah `part`, `lines`, dan `cues`.
2. Scene baru butuh fungsi gambar baru: tambahkan `SC.<id> = (c, s) => {...}` di `video.html`.
   Pakai helper yang ada (`laptop`, `phone`, `node`, `win`, `gauge`, `brickWall`, `pill`, `EM`).
3. Istilah teknis yang salah ucap → tambahkan ejaan ke `lexicon` (contoh nyata dari Part 1:
   `"RAM": "ram"`, karena espeak mengejanya huruf per huruf "er-a-em", dan "VM" terdengar seperti "enam").
4. `build_audio.py` → `qa_asr.py` → `render.js --stills` → `render.js`.

## Catatan akurasi teknis (penting untuk kredibilitas channel)

| Klaim di video | Status / nuansa |
|---|---|
| Termux "Install dari F-Droid" | Rilis resmi via F-Droid/GitHub. Versi Play Store dulu usang, lalu diterbitkan ulang sebagai build eksperimental. |
| Host-Only `192.168.56.0/24`, VM `.101`/`.102` | Default VirtualBox: host `.1`, DHCP mulai `.101`. |
| Metasploitable 2 "sengaja rentan" | Jangan pernah di-bridge ke WiFi kos/kampus. Basisnya Ubuntu 8.04. |
| RAM 8 GB habis | Windows 11 idle ±4 GB + Kali 2 GB + target 0,5 GB + browser → realistis. |
| Proxmox di `:8006` | Port default web UI Proxmox VE. VM ID mulai dari 100. |
| pfSense memisahkan LAN/LAB | Di Proxmox: bridge `vmbr1` tanpa NIC fisik untuk LAB, pfSense jadi router di antaranya. |
| Wazuh membaca log Metasploitable | **Agent Wazuh tidak bisa dipasang di Ubuntu 8.04** (terlalu tua). Kirim log lewat **syslog** ke manager, deteksi scan lewat **Suricata**. Rule 40112 ("multiple auth failures followed by a success") memang level 12. |
| Wazuh 8 GB → RAM 16 GB penuh lagi | Wazuh all-in-one disarankan 8 GB, jadi cliffhanger-nya faktual. |

## Batasan yang perlu kamu tahu

- **Lisensi suara.** Model Piper `id_ID-news_tts` bebas dipakai secara teknis, tapi MODEL_CARD di paketnya
  salah salin (tertulis Malayalam), jadi lisensi dataset aslinya **belum terverifikasi**. Sebelum channel
  dimonetisasi, rekam suaramu sendiri (paling aman, sekaligus memperkuat "human input" di mata YouTube)
  atau pakai TTS berlisensi komersial yang jelas.
- **Audio belum didengar manusia.** QA dilakukan dengan Whisper (rata-rata kemiripan kata 0,91). Dengarkan
  sekali sebelum upload. "Metasploitable" masih terdengar "metas-ploi-tebel".
- **Determinisme.** Piper bersifat stokastik, tapi WAV di-cache di `build/.tts-cache/` per teks.
  Hapus cache untuk "mengocok ulang" intonasi kalimat yang kurang enak.

## Catatan keamanan pipeline (dev → attacker view)

- `fetch_models.sh` mem-*pin* SHA-256 model TTS. Model ONNX dieksekusi di mesinmu, jadi tarball yang
  ditukar = supply-chain attack.
- `video.html` hanya memuat file lokal (tanpa CDN), sehingga render tidak bocor ke jaringan dan
  tidak bisa disusupi skrip pihak ketiga.
- Naskah masuk ke `timeline.js` lewat `json.dumps` (ter-escape) dan dimuat via `<script src>`,
  bukan inline HTML, jadi teks naskah tidak bisa menyisipkan tag `<script>`.
