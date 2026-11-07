# Upload Kit: Homelab dari Nol, Part 1

## Judul (uji A/B, pilih satu per platform)

1. Modal laptop + HP, aku bangun markas hacker 🐉 (Part 1)
2. Membangun homelab hacker dari NOL, level 0 → 6
3. RAM 8GB cukup buat belajar hacking? Ternyata… (Homelab Part 1)

## Deskripsi

```
Membangun homelab cybersecurity dari nol, cuma bermodal laptop + HP 🖥️📱
LV1 Termux → LV2 VirtualBox → LV3 Lab terisolasi (Kali + Metasploitable, Host-Only)
→ LV4 Mini PC + Proxmox → LV5 pfSense → LV6 Wazuh (mata defender)

Kenapa Host-Only? Supaya mesin yang SENGAJA rentan tidak terlihat dari WiFi kos/kampus.

⚖️ Semua latihan dilakukan di lab milik sendiri. Mengakses sistem orang lain tanpa izin
adalah tindak pidana (UU ITE Pasal 30). Mau latihan legal? Pakai TryHackMe, HackTheBox,
atau PortSwigger Web Security Academy.

Part 2: serangan pertamamu (dan apa yang dilihat defender) 👀

#cybersecurity #homelab #belajarhacking #kalilinux #ethicalhacking #itindonesia #proxmox
```

## Komentar yang di-pin (pemancing engagement)

> Kamu sekarang di LEVEL berapa? 👇
> 0 = baru punya laptop · 1 = sudah main Termux · 3 = sudah punya VM · 6 = sudah pakai SIEM

## Checklist sebelum posting

- [ ] Dengarkan audio penuh sekali (QA Whisper ≠ telinga manusia).
- [ ] Upload `homelab_part1.srt` sebagai subtitle di YouTube (aksesibilitas + SEO).
- [ ] Pakai `cover_part1.png` sebagai cover Reels/TikTok.
- [ ] Label konten AI: narasinya TTS. YouTube hanya mewajibkan label "altered/synthetic" untuk konten yang
      tampak realistis (animasi kartun ini tidak), tapi TikTok meminta label AIGC untuk konten AI.
      Transparan sejak awal = aman dari takedown.
- [ ] Jangan pakai musik trending dari library platform kalau nanti ingin dimonetisasi di luar platform itu.
      Musik di video ini disintesis sendiri, jadi aman di semua platform.
- [ ] Posting jam ramai audiens pelajar/mahasiswa (cek analytics setelah 5–10 video, jangan menebak).

## Roadmap seri (setiap part = satu masalah → satu solusi → satu cliffhanger)

| Part | Masalah pembuka | Solusi | Cliffhanger |
|---|---|---|---|
| 2 | RAM 16 GB penuh lagi | Matikan GUI, template VM, Wazuh dipindah ke VM terpisah | "Saatnya serangan pertama…" |
| 3 | Serangan pertama: Nmap → vsftpd 2.3.4 | Alur recon → exploit (di lab) | "Wazuh berteriak. Apa yang dia lihat?" |
| 4 | Sisi defender: membaca alert | Dashboard Wazuh, rule level, false positive | "Penyerang pindah ke web…" |
| 5 | Web lab: DVWA + Burp Suite | SQL injection dari kacamata developer | "Cara bikin kodenya aman?" |
