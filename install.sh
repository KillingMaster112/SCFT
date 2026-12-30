#!/usr/bin/env bash
# ============================================================
#  SCFT installer v1.4.0 — SSH/WS + Xray + UDP + SlowDNS (dnstt)
#  Semua aset dari GitHub (KillingMaster112/SCFT), tanpa lisensi,
#  tanpa expiry, tanpa panggilan ke server luar.
#
#  Pemakaian:
#    curl -fsSL https://raw.githubusercontent.com/KillingMaster112/SCFT/main/install.sh | bash
#    bash install.sh --domain vpn.contoh.com [--ns-domain ns.vpn.contoh.com]
#    bash install.sh --domain vpn.contoh.com --bot-token 123:ABC --bot-admin 123456789
# ============================================================
set -Eeuo pipefail

REPO_RAW="https://raw.githubusercontent.com/KillingMaster112/SCFT/main"
REPO_REL="https://github.com/KillingMaster112/SCFT/releases/download/bin-v1"
ASSET_URL="$REPO_REL/scft-bin-v1.tar.gz"
ASSET_SHA="1366a2c57bd037943071595e0830edb473f90882e7d49c0955ec165d6e2b3da9"
DEPS_URL="$REPO_REL/scft-deps-noble-amd64.tar.gz"
DEPS_SHA="91624145bf3b9232dfbd68bf9e53e8a309adb814d7d49cdbda62e0e3788665ef"

SCFT_DIR=/usr/local/lib/scft
SCFT_ETC=/etc/scft
DOMAIN=""
NS_DOMAIN=""
BOT_TOKEN=""
BOT_ADMINS=()
EMAIL=""
SELF_SIGNED="no"
STEP=0
TOTAL=9

c_red() { printf '\033[31m%s\033[0m\n' "$*"; }
log() { STEP=$((STEP + 1)); printf '\n\033[1;36m[%d/%d]\033[0m %s\n' "$STEP" "$TOTAL" "$*"; }
ok() { printf '  \033[32mOK\033[0m %s\n' "$*"; }
warn() { printf '  \033[33mWARN\033[0m %s\n' "$*"; }
die() { c_red "GAGAL: $*"; exit 1; }

usage() {
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
    cat <<'EOF'

Opsi:
  --domain D       domain utama (sertifikat Let's Encrypt via certbot)
  --ns-domain N    NS domain untuk SlowDNS (dnstt), mis. ns.vpn.contoh.com
  --bot-token T    token BotFather untuk bot Telegram (opsional)
  --bot-admin ID   chat ID admin bot (boleh diulang)
  --email E        email pendaftaran certbot (default admin@D)
  --self-signed    paksa pakai sertifikat self-signed
  -h, --help       bantuan ini
EOF
    exit 0
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --domain) DOMAIN="${2:-}"; shift 2 ;;
        --ns-domain) NS_DOMAIN="${2:-}"; shift 2 ;;
        --bot-token) BOT_TOKEN="${2:-}"; shift 2 ;;
        --bot-admin) BOT_ADMINS+=("${2:-}"); shift 2 ;;
        --email) EMAIL="${2:-}"; shift 2 ;;
        --self-signed) SELF_SIGNED=yes; shift ;;
        -h|--help) usage ;;
        *) die "opsi tak dikenal: $1" ;;
    esac
done

# ---------- util ----------
fetch() { # url out
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 3 --connect-timeout 15 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$2" "$1"
    else
        die "curl/wget tidak ada"
    fi
}

# ============================================================
# 1. Pemeriksaan sistem
# ============================================================
log "Memeriksa sistem"
[[ $EUID -eq 0 ]] || die "jalankan sebagai root"
[[ "$(uname -m)" == "x86_64" ]] || die "hanya mendukung x86_64"
[[ -f /etc/os-release ]] || die "os-release tidak ada"
. /etc/os-release
ok "$PRETTY_NAME ($(uname -r))"
if [[ -n "$DOMAIN" ]] && [[ -z "$EMAIL" ]]; then EMAIL="admin@$DOMAIN"; fi

# ============================================================
# 2. Dependensi APT (dari bundle GitHub, offline)
# ============================================================
log "Memasang dependensi (bundle APT GitHub)"
install_deps() {
    local tmp=/opt/.scft-deps
    rm -rf "$tmp"; mkdir -p "$tmp"; chmod 755 "$tmp"
    fetch "$DEPS_URL" "$tmp/deps.tar.gz"
    echo "$DEPS_SHA  $tmp/deps.tar.gz" | sha256sum -c - >/dev/null || die "sha256 bundle deps tidak cocok"
    mkdir -p "$tmp/debs"
    tar -xzf "$tmp/deps.tar.gz" -C "$tmp/debs"
    local dir="$tmp/debs"
    mkdir -p "$tmp/lists/partial" && chmod -R 777 "$tmp/lists"
    cat > "$tmp/sources.list" <<EOF
deb [trusted=yes] file://$dir ./
EOF
    DEBIAN_FRONTEND=noninteractive apt-get update -qq \
        -o Dir::Etc::sourcelist="$tmp/sources.list" -o Dir::State::lists="$tmp/lists" \
        -o Dir::Etc::sourceparts="-" -o APT::Get::List-Cleanup="0" >/dev/null
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        -o Dir::Etc::sourcelist="$tmp/sources.list" -o Dir::State::lists="$tmp/lists" \
        -o Dir::Etc::sourceparts="-" -o APT::Get::List-Cleanup="0" \
        nginx openssl python3 certbot ca-certificates curl iproute2 adduser >/dev/null 2>&1 \
        || {
            warn "repo lokal gagal, coba APT daring"
            DEBIAN_FRONTEND=noninteractive apt-get update -qq || true
            DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
                nginx openssl python3 certbot ca-certificates curl iproute2 adduser \
                || die "gagal memasang dependensi"
        }
    rm -rf "$tmp"
}
if dpkg -s nginx >/dev/null 2>&1 && dpkg -s certbot >/dev/null 2>&1; then
    ok "nginx, certbot, python3 sudah terpasang"
else
    install_deps
    ok "dependensi terpasang (nginx, certbot, python3, openssl)"
fi

# ============================================================
# 3. Aset biner SCFT (dari GitHub Release)
# ============================================================
log "Mengunduh aset SCFT dari GitHub"
# hentikan layanan lama (pemasangan ulang) supaya biner tidak "Text file busy"
systemctl stop scft-dropbear scft-sshws scft-xray scft-udpgw scft-zivpn scft-udpcustom scft-dnstt scft-bot 2>/dev/null || true
mkdir -p "$SCFT_DIR" /tmp/scft-asset
fetch "$ASSET_URL" /tmp/scft-asset/scft.tar.gz
echo "$ASSET_SHA  /tmp/scft-asset/scft.tar.gz" | sha256sum -c - >/dev/null || die "sha256 aset tidak cocok"
tar -xzf /tmp/scft-asset/scft.tar.gz -C "$SCFT_DIR"
chmod 755 "$SCFT_DIR"/bin/*
rm -rf /tmp/scft-asset
ok "xray, dropbear, zivpn, udp-custom, dnstt, badvpn-udpgw, sshws"

# ============================================================
# 4. Berkas pendukung & token SSH
# ============================================================
log "Menyiapkan direktori, sertifikat, kunci SSH"
mkdir -p "$SCFT_ETC/tls" "$SCFT_ETC/zivpn" /usr/local/etc/scft /opt/scft/udp
install -m 755 "$SCFT_DIR/bin/udp-custom" /opt/scft/udp/udp-custom.new
mv -f /opt/scft/udp/udp-custom.new /opt/scft/udp/udp-custom
fetch "$REPO_RAW/lib/scft.py" /usr/local/bin/scft
fetch "$REPO_RAW/lib/sshws.py" "$SCFT_DIR/sshws.py"
chmod 755 /usr/local/bin/scft "$SCFT_DIR/sshws.py"

# menu SC NEXUS + sampler trafik lokal (tanpa jaringan)
install -d -m 755 /usr/local/lib/scft /usr/local/sbin
fetch "$REPO_RAW/lib/menu.py" /usr/local/sbin/menu
fetch "$REPO_RAW/lib/traffic.py" /usr/local/lib/scft/traffic.py
fetch "$REPO_RAW/lib/bot.py" /usr/local/lib/scft/bot.py
chmod 755 /usr/local/lib/scft/bot.py
install -m 755 /usr/local/sbin/menu
install -m 644 /usr/local/lib/scft/traffic.py
fetch "$REPO_RAW/systemd/scft-traffic.service" /etc/systemd/system/scft-traffic.service
fetch "$REPO_RAW/systemd/scft-traffic.timer" /etc/systemd/system/scft-traffic.timer
install -d -m 755 /etc/profile.d
rm -f /etc/profile.d/scft-auto-menu.sh
fetch "$REPO_RAW/etc/profile.d/scft-menu-hint.sh" /etc/profile.d/scft-menu-hint.sh
chmod 644 /etc/profile.d/scft-menu-hint.sh
# hapus sisa auto-menu vendor (blok sc-1forcr-auto-menu) dari rc root bila ada
for rc in /root/.bashrc /root/.bash_profile; do
    [[ -f "$rc" ]] && sed -i '/# >>> sc-1forcr-auto-menu/,/# <<< sc-1forcr-auto-menu/d' "$rc"
done

# sertifikat self-signed (fallback TLS & cert zivpn)
CN="${DOMAIN:-scft.local}"
if [[ ! -s "$SCFT_ETC/tls/cert.pem" ]]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
        -subj "/CN=$CN" -addext "subjectAltName=DNS:$CN" \
        -keyout "$SCFT_ETC/tls/key.pem" -out "$SCFT_ETC/tls/cert.pem" >/dev/null 2>&1 \
        || openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
            -subj "/CN=$CN" -keyout "$SCFT_ETC/tls/key.pem" -out "$SCFT_ETC/tls/cert.pem" >/dev/null 2>&1
fi
if [[ ! -s "$SCFT_ETC/zivpn/zivpn.crt" ]]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=zivpn" \
        -keyout "$SCFT_ETC/zivpn/zivpn.key" -out "$SCFT_ETC/zivpn/zivpn.crt" >/dev/null 2>&1
fi
# kunci host dropbear
export LD_LIBRARY_PATH="$SCFT_DIR/lib"
[[ -s "$SCFT_ETC/dropbear_ed25519_key" ]] || "$SCFT_DIR/bin/dropbearkey" -t ed25519 -f "$SCFT_ETC/dropbear_ed25519_key" >/dev/null
[[ -s "$SCFT_ETC/dropbear_rsa_key" ]] || "$SCFT_DIR/bin/dropbearkey" -t rsa -s 2048 -f "$SCFT_ETC/dropbear_rsa_key" >/dev/null
unset LD_LIBRARY_PATH
ok "sertifikat & kunci siap"

# ============================================================
# 5. Unit systemd
# ============================================================
log "Menulis layanan systemd"
cat > /etc/systemd/system/scft-dropbear.service <<EOF
[Unit]
Description=SCFT dropbear SSH (143, 109)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=LD_LIBRARY_PATH=$SCFT_DIR/lib
ExecStart=$SCFT_DIR/bin/dropbear -F -E -p 143 -p 109 -b $SCFT_ETC/banner -r $SCFT_ETC/dropbear_rsa_key -r $SCFT_ETC/dropbear_ed25519_key
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-sshws.service <<EOF
[Unit]
Description=SCFT ssh-ws mux (WebSocket -> dropbear)
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $SCFT_DIR/sshws.py --listen 127.0.0.1:2082 --listen 0.0.0.0:8880 --target 127.0.0.1:109
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-xray.service <<EOF
[Unit]
Description=SCFT Xray (vmess/vless/trojan ws)
After=network.target

[Service]
Type=simple
ExecStart=$SCFT_DIR/bin/xray run -c /usr/local/etc/scft/xray.json
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-udpgw.service <<EOF
[Unit]
Description=SCFT badvpn-udpgw (7300)
After=network.target

[Service]
Type=simple
ExecStart=$SCFT_DIR/bin/badvpn-udpgw --listen-addr 127.0.0.1:7300 --max-clients 96 --max-connections-for-client 20 --client-socket-sndbuf 262144 --loglevel none
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-zivpn.service <<EOF
[Unit]
Description=SCFT ZiVPN (UDP 5667)
After=network.target

[Service]
Type=simple
WorkingDirectory=$SCFT_ETC
Environment=ZIVPN_LOG_LEVEL=info
ExecStart=$SCFT_DIR/bin/zivpn server -c $SCFT_ETC/zivpn.json
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-udpcustom.service <<EOF
[Unit]
Description=SCFT UDP custom (36712)
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/scft/udp
ExecStart=/opt/scft/udp/udp-custom server
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/scft-expire.service <<EOF
[Unit]
Description=SCFT kunci akun kedaluwarsa

[Service]
Type=oneshot
ExecStart=/usr/local/bin/scft expire
EOF

cat > /etc/systemd/system/scft-expire.timer <<'EOF'
[Unit]
Description=SCFT cek expiry tiap jam

[Timer]
OnCalendar=*:0/5
Persistent=true

[Install]
WantedBy=timers.target
EOF

# SlowDNS (dnstt) — layanan disiapkan, aktif hanya jika --ns-domain diberikan
DNSTT_NS="$NS_DOMAIN"
if [[ -n "$DNSTT_NS" ]]; then
    # port 53 sering dipegang systemd-resolved (127.0.0.53) -> matikan stub
    if ss -lunH 2>/dev/null | awk '{print $4}' | grep -qE '(:|\.)53$'; then
        if systemctl is-active -q systemd-resolved 2>/dev/null; then
            mkdir -p /etc/systemd/resolved.conf.d
            printf '[Resolve]\nDNSStubListener=no\nDNS=1.1.1.1 8.8.8.8\n' > /etc/systemd/resolved.conf.d/scft.conf
            ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
            systemctl restart systemd-resolved 2>/dev/null || true
            sleep 1
        fi
        ss -lunH 2>/dev/null | awk '{print $4}' | grep -qE '(:|\.)53$' \
            && warn "port UDP 53 masih dipakai proses lain; SlowDNS mungkin gagal"
    fi
    "$SCFT_DIR/bin/dnstt-server" -gen-key -privkey-file "$SCFT_ETC/dnstt.key" \
        -pubkey-file "$SCFT_ETC/dnstt.pub" >/dev/null 2>&1 || warn "gagal membuat kunci dnstt"
    cat > /etc/systemd/system/scft-dnstt.service <<EOF
[Unit]
Description=SCFT SlowDNS dnstt (:53 -> dropbear)
After=network.target

[Service]
Type=simple
ExecStart=$SCFT_DIR/bin/dnstt-server -udp :53 -privkey-file $SCFT_ETC/dnstt.key $DNSTT_NS 127.0.0.1:143
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
fi
ok "unit ditulis"

# ============================================================
# 6. Konfigurasi layanan (xray, nginx, zivpn, udp-custom)
# ============================================================
log "Menulis konfigurasi"
[[ -f "$SCFT_ETC/zivpn.json" ]] || cat > "$SCFT_ETC/zivpn.json" <<EOF
{
  "listen": ":5667",
  "cert": "$SCFT_ETC/zivpn/zivpn.crt",
  "key": "$SCFT_ETC/zivpn/zivpn.key",
  "obfs": "zivpn",
  "auth": {"mode": "passwords", "config": []}
}
EOF
rm -f /etc/nginx/sites-enabled/default /etc/nginx/sites-available/default 2>/dev/null || true
/usr/local/bin/scft init ${DOMAIN:+--domain "$DOMAIN"} ${DNSTT_NS:+--ns-domain "$DNSTT_NS"}
nginx -t >/dev/null 2>&1 || { nginx -t; die "konfigurasi nginx salah"; }
ok "xray.json, nginx scft.conf, zivpn.json siap"

# ============================================================
# 7. Sertifikat Let's Encrypt (opsional)
# ============================================================
if [[ -n "$DOMAIN" && "$SELF_SIGNED" == "no" ]]; then
    log "Meminta sertifikat Let's Encrypt untuk $DOMAIN"
    mkdir -p /var/www/html
    # webroot dulu (nginx tetap melayani klien), baru standalone bila gagal
    systemctl restart nginx >/dev/null 2>&1 || true
    CERT_OK=0
    if certbot certonly --webroot -w /var/www/html --non-interactive --agree-tos -m "$EMAIL" \
            --keep-until-expiring --cert-name "$DOMAIN" -d "$DOMAIN" >/tmp/scft-certbot.log 2>&1; then
        CERT_OK=1
    else
        warn "certbot webroot gagal; coba standalone (nginx berhenti sebentar)"
        systemctl stop nginx >/dev/null 2>&1 || true
        if certbot certonly --standalone --non-interactive --agree-tos -m "$EMAIL" \
                --keep-until-expiring --cert-name "$DOMAIN" -d "$DOMAIN" >>/tmp/scft-certbot.log 2>&1; then
            CERT_OK=1
        fi
    fi
    if [[ "$CERT_OK" == 1 ]]; then
        mkdir -p /etc/letsencrypt/renewal-hooks/deploy
        cat > /etc/letsencrypt/renewal-hooks/deploy/scft-nginx.sh <<'EOF'
#!/bin/sh
systemctl reload nginx
EOF
        chmod +x /etc/letsencrypt/renewal-hooks/deploy/scft-nginx.sh
        /usr/local/bin/scft render >/dev/null
        ok "sertifikat LE aktif (renovasi otomatis certbot)"
    else
        systemctl start nginx >/dev/null 2>&1 || true
        warn "certbot gagal (port 80/DNS?); pakai self-signed — lihat /tmp/scft-certbot.log"
    fi
else
    log "Sertifikat TLS: self-signed / tanpa domain"
fi

# ============================================================
# 8. Menjalankan layanan
# ============================================================
log "Menjalankan layanan"
systemctl daemon-reload
systemctl enable -q scft-dropbear scft-sshws scft-xray scft-udpgw scft-zivpn scft-udpcustom >/dev/null 2>&1 || true
systemctl enable -q scft-expire.timer scft-traffic.timer >/dev/null 2>&1 || true
for s in scft-dropbear scft-sshws scft-xray scft-udpgw scft-zivpn scft-udpcustom nginx; do
    systemctl restart "$s" || warn "layanan $s gagal mulai"
done
systemctl start scft-expire.timer scft-traffic.timer || true
if [[ -n "$DNSTT_NS" ]]; then
    systemctl enable -q scft-dnstt >/dev/null 2>&1 || true
    systemctl restart scft-dnstt || warn "scft-dnstt gagal mulai (port 53 dipakai?)"
fi
if [[ -n "$BOT_TOKEN" ]]; then
    ADMIN_ARGS=()
    for a in "${BOT_ADMINS[@]}"; do ADMIN_ARGS+=(--admin "$a"); done
    /usr/local/bin/scft bot --token "$BOT_TOKEN" "${ADMIN_ARGS[@]}" || warn "bot gagal disiapkan"
fi
ok "layanan berjalan"

# ============================================================
# 9. Ringkasan
# ============================================================
log "Selesai"
IP="$(hostname -I | awk '{print $1}')"
if [[ -n "$BOT_TOKEN" ]]; then BOTSTATE="aktif (bot Telegram)"; else BOTSTATE="nonaktif (scft bot --token T --admin ID)"; fi
clear 2>/dev/null || true
cat <<EOF

  ███████╗ ██████╗███████╗████████╗
  ██╔════╝██╔════╝██╔════╝╚══██╔══╝
  ███████╗██║     █████╗     ██║
  ╚════██║██║     ██╔══╝     ██║
  ███████║╚██████╗██║        ██║
  ╚══════╝ ╚═════╝╚═╝        ╚═╝   v1.4.0

  Install  : selesai — tanpa lisensi, tanpa expiry
  Domain   : ${DOMAIN:-$(hostname -f 2>/dev/null || echo '-')}
  IP       : $IP
  SSH      : 143 (langsung) / 109 (lokal, backend WS)
  SSH-WS   : 80 & 443 path /ssh  | langsung :8880
  Xray WS  : /vless /vmess /trojan di 80 (ws) & 443 (wss)
  Xray lain: gRPC /vless-grpc, HTTPUpgrade /upvless, XHTTP /xhvless (443)
  Xray enc : /vless-enc (ws, VLESS encryption mlkem768x25519plus; on/off: scft vlessenc)
  Port nginx: TLS 443,8443,2053,2083,2087,2096 | NTLS 80,8080,2052,2086,2095
  UDPGW    : 127.0.0.1:7300
  ZiVPN    : UDP 5667
  Voice    : UDP 36712
  SlowDNS  : ${DNSTT_NS:-nonaktif (pakai --ns-domain)}
  Bot Tele : $BOTSTATE

  Menu: ketik `menu` untuk membuka dasbor SC NEXUS (login SSH tidak membukanya otomatis)

  Kelola akun:
    scft add budi 30     → buat akun 30 hari
    scft add trial1 --hours 1 → akun 1 jam (trial)
    scft bot --token T --admin ID → aktifkan bot Telegram
    scft dnstt --ns ns.contoh.com → aktifkan SlowDNS (dnstt)
    scft list            → daftar akun
    scft info budi       → detail koneksi
    scft renew budi 30   → perpanjang
    scft del budi        → hapus
    scft expire          → kunci akun lewat masa aktif

EOF
