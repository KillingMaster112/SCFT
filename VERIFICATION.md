# Verifikasi

## Sudah dibuktikan

- Installer vendor berjalan sampai selesai di VPS Ubuntu 24.04 amd64 (`syd.lelet.us.ci`,
  `16.178.139.208`) pada 2026-12-28 15:39-15:54 WIB; layar akhir: `INSTALL SELESAI V.1FSC.225`.
- Layanan aktif pasca-instal: `sc-1forcr-api`, `sc-1forcr-sshws`, `sc-1forcr-udpgw@7300`,
  `sc-1forcr-xray-payload-shim`, `zivpn`, `xray`, `haproxy`, `nginx`, `dropbear`.
- License guard: `[sc-license] OK: lease-fresh (fresh)`, lease `/etc/sc-1forcr-license.lease` dibuat.

## Belum dibuktikan (tahap mirror aset)

- `install.sh` SCFT belum ada: belum ada unduhan yang dipin ke repo ini.
- Belum ada uji chroot "tanpa jaringan" seperti VVPS.
- Belum ada aset rilis yang diunggah.
