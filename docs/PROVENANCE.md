# Provenance

## Vendor

- Bootstrap: `https://autosc.1forcrkuota.com/i` (fallback `https://installer.1forcrkuota.com/i`)
  - ukuran 4896 byte, sha256 `718cfc47e5e288675d50719ec9b504436a0e7e9e6216735c47466c4ac36d19f6`
  - diunduh 2026-12-28 15:28:54 +0700
- Payload: `setup-autoscript-compat.sh` (diminta bootstrap dengan header `X-SC-Key`)
  - ukuran 2299330 byte, 54728 baris, sha256 `d647620f84469026205a2e177c51465f191c8b1e5a75127873dffdc942e051be`
  - diunduh 2026-12-28 15:29:01 +0700

Simpanan lokal di luar repo: `/root/scft-upstream/`.

## Update vendor V.1FSC.234 (2026-12-30)

- Bootstrap `https://autosc.1forcrkuota.com/i`: 6438 byte, sha256
  `9a353c2cd39b3bf5891744b9b48c7f09d72d4b19588ff37acf7e4ae67bf2a766`, diunduh 2026-12-30 20:54 WIB
  setelah lisensi IP `16.178.139.208` diperpanjang. Bootstrap memvalidasi key lewat
  `SC_KEY_CHECK='cc10e4e5'` (8 karakter pertama sha256 key), versi dilaporkan `V.1FSC.234`.
- Payload `GET /sc1forcr/payload/scripts/setup-autoscript-compat.sh` dengan header `X-SC-Key`
  (key lisensi yang sama, hash cocok): 2371335 byte, 56201 baris, sha256
  `01b357a68568ac49f5cde8e3d4ba17186e15a0a38302e155063c2198d74023e7`,
  `SCRIPT_VERSION="${SC_SCRIPT_VERSION_OVERRIDE:-V.1FSC.234}"`.
- Diff 225→234: 179 hunk, +1982 / −456, 42 fungsi baru, 6 dihapus → `/root/scft-upstream/v225-v234.diff`.
- Diadopsi ke SCFT: VLESS encryption `/vless-enc` (komentar kode vendor: V.1FSC.228), outbound
  `Auto` (happyEyeballs + `direct-udp`), certbot webroot. Tidak disalin: bot panel/order, quota
  renew, alur NS interaktif, endpoint seal kunci. Payload vendor tetap di `/root/scft-upstream/`
  (tidak masuk repo; lisensi vendor tetap berbayar).

## Instalasi uji di VPS

VPS `16.178.139.208` (`syd.lelet.us.ci`), Ubuntu 24.04 amd64, 2026-12-28 15:39-15:54 WIB.
ScDim dihentikan dulu (`haproxy`, `noobzvpns`, `noobzvpns-api`, `xray` di-disable; konfigurasi
nginx ScDim dipindah ke `/var/backups/scdim-stop-*`). Log: `/var/lib/sc-1forcr/install.log`.

## Lisensi vendor

Payload adalah perangkat lunak berbayar dengan guard lease Ed25519 + timer refresh 15 menit
(`LICENSE_LEASE_REQUIRED=1`, `LICENSE_PUBLIC_KEY_B64` tertanam). Tidak ada berkas lisensi
redistribusi yang ditemukan — lihat `THIRD_PARTY.md`.
