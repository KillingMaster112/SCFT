# SCFT — mirror GitHub installer SC 1FORCR NEXUS

Repo ini menyimpan salinan terpin dari installer vendor **1FORCR NEXUS (SC)** supaya pemasangan
tidak lagi bergantung pada server vendor saat mengunduh (payload, Xray, dropbear, ZIVPN,
udp-custom, dnstt, Node.js, modul npm, paket APT). Semua unduhan dipin ke rilis GitHub repo ini.

Status: **tahap inventaris (v0.1)** — provenance dan peta dependensi sudah dicatat; `install.sh`
mirror aset menyusul. Lihat `CHANGELOG.md`.

## Asal-usul

| Berkas | Sumber | SHA-256 |
|---|---|---|
| `nexus-installer.sh` | `https://autosc.1forcrkuota.com/i` | `718cfc47e5e288675d50719ec9b504436a0e7e9e6216735c47466c4ac36d19f6` |
| `setup-autoscript-compat.sh` | payload vendor (`X-SC-Key` dari bootstrap) | `d647620f84469026205a2e177c51465f191c8b1e5a75127873dffdc942e051be` |

Diunduh 2026-12-28 15:28 WIB. Detail: `docs/PROVENANCE.md`.

## Batasan yang tidak bisa dihilangkan

Installer vendor memakai **lisensi ber-lease**: klien memanggil
`https://autosc.1forcrkuota.com/sc1forcr/license/activate`, lalu lease ditandatangani Ed25519 dan
diperiksa `sc-1forcr-license-guard.timer` tiap 15 menit (`LICENSE_LEASE_REQUIRED=1`). Verifikasi
tanda tangan memakai public key yang tertanam di payload.

Karena itu "tanpa koneksi luar" di repo ini berarti: **hanya aset yang dimirror**. Validasi lisensi
tetap memanggil server vendor, dan tanpa itu installer menolak jalan. Bypass guard lisensi tidak
termasuk lingkup repo ini.

## Pengecualian lain

- Let's Encrypt (ACME) untuk sertifikat TLS.
- Repo APT distro bila arsip `setup-deps` tidak dipakai (non-Ubuntu 24.04 amd64).
- Timer update vendor (`sc-1forcr-pull-update`, `sc-1forcr-god-update`,
  `sc-1forcr-pull-summary-update`, `sc-1forcr-online-notify`) memanggil balik vendor; installer
  mirror harus menonaktifkannya.

## Dokumen

- `docs/PROVENANCE.md` — asal berkas, waktu unduh, hash.
- `docs/DEPENDENCIES.md` — peta semua host luar yang dipanggil payload + rencana pin.
- `THIRD_PARTY.md` — binary pihak ketiga dan status izin redistribusi.
- `VERIFICATION.md` — apa yang sudah dan belum dibuktikan.
