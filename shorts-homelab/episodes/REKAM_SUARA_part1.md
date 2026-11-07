# Naskah rekaman suara: part1

Rekam **satu file per baris**, beri nama persis seperti kolom *File* (ekstensi bebas: .m4a/.wav/.mp3).
Simpan semuanya di satu folder, lalu jalankan:
`python3 build_audio.py episodes/part1.json --takes takes/part1`

Tips: ruangan kecil berisi kain (lemari baju) meredam gema · jarak HP ±15 cm, agak menyamping dari mulut ·
bicara 10–20% lebih cepat dari ngobrol biasa · rekam 2–3 kali, simpan yang paling berenergi.
Durasi TTS hanya acuan; timing caption, animasi, dan SFX menyesuaikan durasi rekamanmu otomatis.

| File | Ucapkan | Durasi TTS | Sumber saat ini |
|---|---|---|---|
| `00_hook_0` | Kamu cuma punya satu laptop dan satu HP. | 2.8 s | tts |
| `00_hook_1` | Dari sini, kamu membangun markas hacker kamu sendiri. | 3.2 s | tts |
| `01_termux_0` | Pertama, kamu pasang Termux di HP. | 2.4 s | tts |
| `01_termux_1` | Jadilah terminal Linux pertama di sakumu. | 2.6 s | tts |
| `02_vbox_0` | Lalu di laptop, kamu pasang VirtualBox: satu laptop, banyak komputer virtual. | 4.9 s | tts |
| `03_pickos_0` | Kamu pilih penghuninya: Kali Linux sebagai penyerang, Metasploitable sebagai korban yang sengaja rentan. | 6.3 s | tts |
| `04_hostonly_0` | Jaringannya kamu kunci di Host-Only, jadilah lab pertamamu yang terisolasi dari WiFi. | 5.6 s | tts |
| `05_ramfull_0` | Tapi begitu Kali dan target menyala, laptopmu langsung panas dan lambat. | 4.3 s | tts |
| `05_ramfull_1` | RAM 8GB habis. | 1.6 s | tts |
| `06_minipc_0` | Karena RAM tidak cukup, kamu memutuskan membeli mini PC bekas. | 4.0 s | tts |
| `06_minipc_1` | Kamu tambah RAM-nya jadi 16GB, lalu pasang Proxmox. | 4.1 s | tts |
| `07_flatnet_0` | Masalah baru: lab-mu satu jaringan dengan HP keluargamu. | 3.4 s | tts |
| `07_flatnet_1` | Satu malware lepas, semuanya kena. | 2.2 s | tts |
| `08_firewall_0` | Kamu pun memasang pfSense sebagai firewall, dan memisahkan jaringan rumah dari jaringan lab. | 5.6 s | tts |
| `09_siem_0` | Kamu mulai menyerang, tapi buta pada jejakmu sendiri. | 3.5 s | tts |
| `09_siem_1` | Maka kamu pasang Wazuh, untuk melihat seranganmu dari mata defender. | 4.0 s | tts |
| `10_cliff_0` | Tapi RAM 16GB-mu... | 1.7 s | tts |
| `10_cliff_1` | penuh lagi. | 0.9 s | tts |
| `10_cliff_2` | Follow untuk part 2. | 1.4 s | tts |
