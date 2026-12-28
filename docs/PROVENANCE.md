# Provenance

## Vendor

- Bootstrap: `https://autosc.1forcrkuota.com/i` (fallback `https://installer.1forcrkuota.com/i`)
  - ukuran 4896 byte, sha256 `718cfc47e5e288675d50719ec9b504436a0e7e9e6216735c47466c4ac36d19f6`
  - diunduh 2026-12-28 15:28:54 +0700
- Payload: `setup-autoscript-compat.sh` (diminta bootstrap dengan header `X-SC-Key`)
  - ukuran 2299330 byte, 54728 baris, sha256 `d647620f84469026205a2e177c51465f191c8b1e5a75127873dffdc942e051be`
  - diunduh 2026-12-28 15:29:01 +0700

Simpanan lokal di luar repo: `/root/scft-upstream/`.

## Instalasi uji di VPS

VPS `16.178.139.208` (`syd.lelet.us.ci`), Ubuntu 24.04 amd64, 2026-12-28 15:39-15:54 WIB.
ScDim dihentikan dulu (`haproxy`, `noobzvpns`, `noobzvpns-api`, `xray` di-disable; konfigurasi
nginx ScDim dipindah ke `/var/backups/scdim-stop-*`). Log: `/var/lib/sc-1forcr/install.log`.

## Lisensi vendor

Payload adalah perangkat lunak berbayar dengan guard lease Ed25519 + timer refresh 15 menit
(`LICENSE_LEASE_REQUIRED=1`, `LICENSE_PUBLIC_KEY_B64` tertanam). Tidak ada berkas lisensi
redistribusi yang ditemukan — lihat `THIRD_PARTY.md`.
