#!/usr/bin/env python3
"""SCFT account manager: akun SSH/WS + konfigurasi layanan.

Semua data di /etc/scft/accounts.json (tanpa lisensi, tanpa jaringan).
Perintah:
  init [--domain D] [--ns-domain N]  siapkan berkas & konfigurasi awal
  add NAMA [HARI] [--hours H]        buat akun (default 30 hari)
  del NAMA                           hapus akun
  renew NAMA [HARI] [--hours H]      perpanjang dari sekarang
  list                               daftar akun
  info NAMA                          kartu koneksi satu akun
  render                             tulis ulang config xray/zivpn/udp-custom/nginx
  expire                             kunci akun yang lewat masa aktif
  set-domain D                       ganti domain (tulis ulang nginx + sertifikat)
  set-ns-domain N                    ganti NS domain SlowDNS
  vlessenc [on|off|status]           inbound VLESS terenkripsi /vless-enc
  geo                                perbarui info kota/ISP host
  link NAMA                          sama dengan info
  bot --token T --admin ID           siapkan bot Telegram
"""
import argparse
import datetime as dt
import json
from html import escape as _hesc
import os
import random
import re
import shutil
import string
import subprocess
import sys
import time
import uuid
from urllib import request as urlreq

SCFT = "/etc/scft"
DB = SCFT + "/accounts.json"
BOT_CF = SCFT + "/bot.json"
XRAY_CFG = "/usr/local/etc/scft/xray.json"
NGINX_CF = "/etc/nginx/conf.d/scft.conf"
ZIVPN_CF = "/etc/scft/zivpn.json"
VLESS_ENC_CFG = SCFT + "/vlessenc.json"
UDP_CF = "/opt/scft/udp/config.json"
BIN = "/usr/local/lib/scft/bin"
LIB = "/usr/local/lib/scft"
LE_DIR = "/etc/letsencrypt/live"

PORTS = {
    "ssh": 143,
    "sshws_direct": 8880,
    "sshws_local": 2082,
    "udpgw": 7300,
    "zivpn": 5667,
    "udpcustom": 36712,
    "dnstt": 53,
}
XRAY_PORTS = {
    "vless": 10001, "vmess": 10002, "trojan": 10003,
    "vless-grpc": 10011, "vless-up": 10012, "vless-xhttp": 10013,
    "vless-enc": 10008,
}
PATHS = {
    "vless": "/vless", "vmess": "/vmess", "trojan": "/trojan", "ssh": "/ssh",
    "vless-up": "/upvless", "vless-xhttp": "/xhvless", "vless-enc": "/vless-enc",
}
# VLESS terenkripsi (Xray >= 25.9): kunci mlkem768x25519plus.<auth>.<umur>.<kunci>.
# Sisi server memakai umur "600s" (rotasi), sisi klien "0rtt" (mode 0-RTT).
ENC_RE = re.compile(r"^mlkem768x25519plus\.(native|xorpub|random)\."
                    r"(?:\d{1,5}(?:-\d{1,5})?s|[01]rtt)"
                    r"(?:\.\d+-\d+-\d+)*\.(?:[\w-]{43}|[\w-]{86})$")
GRPC_SERVICE = "vless-grpc"
# port tambahan nginx (TLS & non-TLS) — 8880/2082 dipakai ssh-ws langsung
EXTRA_TLS = [8443, 2053, 2083, 2087, 2096]
EXTRA_NTLS = [8080, 2052, 2086, 2095]
TLS_PORTS = [443] + EXTRA_TLS
NTLS_PORTS = [80] + EXTRA_NTLS

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]


def load():
    with open(DB) as f:
        return json.load(f)


def save(db):
    tmp = DB + ".tmp"
    with open(tmp, "w") as f:
        json.dump(db, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, DB)
    os.chmod(DB, 0o600)


def today():
    return dt.date.today()


def now():
    return dt.datetime.now().replace(second=0, microsecond=0)


def rand_pass(n=10):
    alphabet = string.ascii_lowercase + string.digits
    return "".join(random.choice(alphabet) for _ in range(n))


def run(cmd, check=False, quiet=True):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit("gagal: %s\n%s%s" % (cmd, r.stdout, r.stderr))
    if not quiet:
        print(r.stdout.strip())
    return r


def expires_dt(u):
    if u.get("expires_at"):
        try:
            return dt.datetime.fromisoformat(u["expires_at"])
        except ValueError:
            pass
    d = dt.date.fromisoformat(u.get("expiry", "2099-01-01"))
    return dt.datetime.combine(d, dt.time(23, 59))


def active(u, db):
    return now() <= expires_dt(u)


def cert_paths(db):
    dom = db.get("domain", "")
    if dom and os.path.isfile("%s/%s/fullchain.pem" % (LE_DIR, dom)):
        return "%s/%s/fullchain.pem" % (LE_DIR, dom), "%s/%s/privkey.pem" % (LE_DIR, dom)
    return SCFT + "/tls/cert.pem", SCFT + "/tls/key.pem"


def write_banner(db, users):
    lines = [
        "======================================",
        "          SCFT  -  Free & Local       ",
        "======================================",
        " Domain : %s" % (db.get("domain") or "IP server"),
        " Expiry : %s" % today().isoformat(),
        "--------------------------------------",
    ]
    for name, u in sorted(users.items()):
        if active(u, db):
            lines.append(" %-12s s/d %s" % (name, expires_dt(u).strftime("%Y-%m-%d %H:%M")))
    lines.append("======================================")
    with open(SCFT + "/banner", "w") as f:
        f.write("\n".join(lines) + "\n")


def _stream(proto):
    if proto == "vless-grpc":
        return {"network": "grpc", "grpcSettings": {"serviceName": GRPC_SERVICE}}
    if proto == "vless-up":
        return {"network": "httpupgrade", "httpupgradeSettings": {"path": PATHS[proto]}}
    if proto == "vless-xhttp":
        return {"network": "xhttp", "xhttpSettings": {"path": PATHS[proto], "mode": "auto"}}
    return {"network": "ws", "wsSettings": {"path": PATHS[proto]}}


def xray_bin():
    """Biner Xray: bundel SCFT dulu, lalu PATH."""
    p = BIN + "/xray"
    if os.path.isfile(p):
        return p
    return shutil.which("xray") or ""


_ENC_KEYS = None


def vlessenc_keys(regenerate=False):
    """Pasangan kunci VLESS terenkripsi (X25519, pendek).

    Dibuat sekali dengan `xray vlessenc` lalu disimpan di /etc/scft/vlessenc.json;
    kunci lama selalu dipakai lagi supaya link klien tidak berubah. None bila
    biner Xray belum mendukung (Xray < 25.9).
    """
    global _ENC_KEYS
    if _ENC_KEYS and not regenerate:
        return _ENC_KEYS
    if not regenerate and os.path.isfile(VLESS_ENC_CFG):
        try:
            with open(VLESS_ENC_CFG) as f:
                k = json.load(f)
            if all(ENC_RE.match(str(k.get(x, ""))) for x in ("decryption", "encryption")):
                _ENC_KEYS = {"decryption": k["decryption"], "encryption": k["encryption"]}
                return _ENC_KEYS
        except (OSError, ValueError):
            pass
    b = xray_bin()
    if not b:
        return None
    r = subprocess.run([b, "vlessenc"], capture_output=True, text=True)
    if r.returncode:
        return None
    # Blok "Authentication: X25519" (bukan ML-KEM): kunci lebih pendek, tetap
    # memakai pertukaran kunci ML-KEM-768 per sesi.
    out = r.stdout
    i = out.find("Authentication: X25519")
    if i < 0:
        return None
    block = out[i:].split("\n\n", 1)[0]
    dec = re.search(r'"decryption":\s*"([^"]+)"', block)
    enc = re.search(r'"encryption":\s*"([^"]+)"', block)
    if not dec or not enc or not (ENC_RE.match(dec.group(1)) and ENC_RE.match(enc.group(1))):
        return None
    keys = {"decryption": dec.group(1), "encryption": enc.group(1)}
    try:
        os.makedirs(SCFT, exist_ok=True)
        tmp = VLESS_ENC_CFG + ".tmp"
        with open(tmp, "w") as f:
            json.dump(keys, f, indent=1)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, VLESS_ENC_CFG)
    except OSError:
        pass
    _ENC_KEYS = keys
    return keys


def vlessenc_enabled(db):
    """Inbound /vless-enc aktif? (default ON bila Xray mendukung)"""
    if not db.get("vless_enc", True):
        return None
    return vlessenc_keys()


def xray_test(cfg=XRAY_CFG):
    """xray run -test; True bila biner tidak ada (tidak bisa diuji)."""
    b = xray_bin()
    if not b:
        return True
    r = subprocess.run([b, "run", "-test", "-c", cfg], capture_output=True, text=True)
    return r.returncode == 0


def write_xray(db, users):
    live = [(n, u) for n, u in sorted(users.items()) if active(u, db)]
    inbounds = []
    for proto, port in XRAY_PORTS.items():
        if proto == "vless-enc":
            continue  # ditulis terpisah di bawah (butuh kunci decryption)
        if proto.startswith("vless"):
            settings = {"clients": [{"id": u["uuid"], "email": n} for n, u in live],
                        "decryption": "none"}
        elif proto == "vmess":
            settings = {"clients": [{"id": u["uuid"], "alterId": 0, "email": n} for n, u in live]}
        else:
            settings = {"clients": [{"password": u["password"], "email": n} for n, u in live]}
        inbounds.append({
            "tag": proto,
            "listen": "127.0.0.1",
            "port": port,
            "protocol": "vless" if proto.startswith("vless") else proto,
            "settings": settings,
            "streamSettings": _stream(proto),
            "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True},
        })
    # VLESS terenkripsi (V.1FSC.228): inbound sendiri karena inbound berkunci
    # menolak akun VLESS biasa. WS tanpa TLS, path /vless-enc.
    enc = vlessenc_enabled(db)
    if enc:
        inbounds.append({
            "tag": "vless-enc",
            "listen": "127.0.0.1",
            "port": XRAY_PORTS["vless-enc"],
            "protocol": "vless",
            "settings": {"clients": [{"id": u["uuid"], "email": n} for n, u in live],
                         "decryption": enc["decryption"]},
            "streamSettings": _stream("vless-enc"),
            "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True},
        })
    cfg = {
        "log": {"loglevel": "warning"},
        "inbounds": inbounds,
        # Outbound gaya vendor V.1FSC.234 ("Auto"): TCP utamakan IPv4 tapi alamat
        # lain dicoba bila lambat/gagal (happyEyeballs), UDP pakai UseIPv4v6
        # (AAAA hanya dicoba kalau A tidak ada).
        "outbounds": [
            {"tag": "direct", "protocol": "freedom", "streamSettings": {"sockopt": {
                "domainStrategy": "UseIP",
                "happyEyeballs": {"prioritizeIPv6": False, "interleave": 1,
                                  "tryDelayMs": 250, "maxConcurrentTry": 2}}}},
            {"tag": "direct-udp", "protocol": "freedom",
             "streamSettings": {"sockopt": {"domainStrategy": "UseIPv4v6"}}},
            {"tag": "block", "protocol": "blackhole", "settings": {}},
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {"type": "field", "ip": [
                    "0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16",
                    "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10"],
                 "outboundTag": "block"},
                {"type": "field", "network": "udp", "outboundTag": "direct-udp"},
            ],
        },
    }
    os.makedirs(os.path.dirname(XRAY_CFG), exist_ok=True)
    with open(XRAY_CFG, "w") as f:
        json.dump(cfg, f, indent=1)
        f.write("\n")


def write_zivpn(db, users):
    if not os.path.isfile(ZIVPN_CF):
        return
    with open(ZIVPN_CF) as f:
        try:
            cfg = json.load(f)
        except ValueError:
            cfg = {}
    cfg.setdefault("listen", ":%d" % PORTS["zivpn"])
    cfg.setdefault("cert", SCFT + "/zivpn/zivpn.crt")
    cfg.setdefault("key", SCFT + "/zivpn/zivpn.key")
    cfg.setdefault("obfs", "zivpn")
    cfg["auth"] = {"mode": "passwords",
                   "config": [u["password"] for _, u in sorted(users.items()) if active(u, db)]}
    with open(ZIVPN_CF, "w") as f:
        json.dump(cfg, f, indent=1)
        f.write("\n")


def write_udpcustom(db, users):
    if not os.path.isdir("/opt/scft/udp"):
        return
    cfg = {"listen": ":%d" % PORTS["udpcustom"], "stream_buffer": 2097152,
           "receive_buffer": 2097152,
           "auth": {"mode": "passwords",
                    "config": [u["password"] for _, u in sorted(users.items()) if active(u, db)]}}
    with open(UDP_CF, "w") as f:
        json.dump(cfg, f, indent=1)
        f.write("\n")


PROXY_LOC = """
    location %(p)s {
        proxy_pass http://127.0.0.1:%(port)d;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 1h;
        proxy_send_timeout 1h;
    }"""

GRPC_LOC = """
    location /%(svc)s {
        grpc_pass grpc://127.0.0.1:%(port)d;
        grpc_read_timeout 1h;
        grpc_send_timeout 1h;
    }"""


def write_nginx(db, users):
    cert, key = cert_paths(db)
    dom = db.get("domain") or "_"
    locs = []
    protos = ["vless", "vmess", "trojan", "ssh", "vless-up", "vless-xhttp"]
    if vlessenc_enabled(db):
        protos.append("vless-enc")
    for proto in protos:
        locs.append(PROXY_LOC % {"p": PATHS[proto], "port": XRAY_PORTS.get(proto, PORTS["sshws_local"])})
    locs = "".join(locs)
    gloc = GRPC_LOC % {"svc": GRPC_SERVICE, "port": XRAY_PORTS["vless-grpc"]}
    tls_listen = "".join("\n    listen %d ssl http2;\n    listen [::]:%d ssl http2;" % (p, p)
                         for p in EXTRA_TLS)
    ntls_listen = "".join("\n    listen %d;\n    listen [::]:%d;" % (p, p) for p in EXTRA_NTLS)
    conf = """# Dibuat SCFT (scft.py) - jangan sunting manual, ubah lewat 'scft'
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    listen [::]:80;%(ntls_listen)s
    server_name %(dom)s;
    location = / {
        default_type text/plain;
        return 200 "SCFT OK\\n";
    }
    # ACME webroot: certbot --webroot tanpa perlu mematikan nginx.
    location /.well-known/acme-challenge/ {
        root /var/www/html;
        default_type text/plain;
    }
%(locs)s
    location / { return 404; }
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;%(tls_listen)s
    server_name %(dom)s;
    ssl_certificate %(cert)s;
    ssl_certificate_key %(key)s;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:SCFTTLS:5m;
%(locs)s%(gloc)s
    location / { return 404; }
}
""" % {"dom": dom, "cert": cert, "key": key, "locs": locs, "gloc": gloc,
       "tls_listen": tls_listen, "ntls_listen": ntls_listen}
    with open(NGINX_CF, "w") as f:
        f.write(conf)


def render(db=None):
    db = db or load()
    users = db.get("users", {})
    write_xray(db, users)
    if db.get("vless_enc", True) and not xray_test():
        # Jangan biarkan satu inbound opsional mematikan semua protokol.
        db["vless_enc"] = False
        save(db)
        write_xray(db, users)
        print("PERINGATAN: xray -test gagal dengan /vless-enc; inbound dimatikan.", file=sys.stderr)
    write_zivpn(db, users)
    write_udpcustom(db, users)
    write_banner(db, users)
    if os.path.isdir("/etc/nginx/conf.d"):
        write_nginx(db, users)
    for svc in ("scft-xray", "scft-zivpn", "scft-udpcustom", "nginx"):
        run("systemctl is-active --quiet %s && systemctl restart %s" % (svc, svc))
    return db


# ------------------------------------------------------------------ kartu akun

def fmt_ts(t):
    return "%s, %d %s %d • %02d:%02d" % (HARI[t.weekday()], t.day, BULAN[t.month - 1],
                                         t.year, t.hour, t.minute)


def fmt_sisa(end):
    delta = end - now()
    secs = delta.total_seconds()
    if secs <= 0:
        return "kedaluwarsa"
    days = int(secs // 86400)
    if days >= 1:
        return "%d hari lagi" % days
    hours = int(secs // 3600)
    if hours >= 1:
        return "%d jam lagi" % hours
    return "%d menit lagi" % max(1, int(secs // 60))


def ensure_geo(db):
    if db.get("geo"):
        return db["geo"]
    try:
        with urlreq.urlopen("http://ip-api.com/json/?fields=city,regionName,isp,as,country",
                            timeout=2) as r:
            data = json.loads(r.read().decode())
        if data.get("city"):
            db["geo"] = {"city": data.get("city", ""), "isp": data.get("as") or data.get("isp", "")}
            save(db)
    except Exception:  # noqa: BLE001
        pass
    return db.get("geo") or {}


def slowdns(db):
    pub = ""
    try:
        with open(SCFT + "/dnstt.pub") as f:
            pub = f.read().strip()
    except OSError:
        pass
    if db.get("ns_domain") and pub:
        return db["ns_domain"], pub
    return None, None


def bot_name(db):
    try:
        with open(BOT_CF) as f:
            b = json.load(f)
        if b.get("username"):
            return b["username"].lstrip("@")
    except (OSError, ValueError):
        pass
    return db.get("bot_name") or "scftbot"


def card(db, name, html=False):
    """Kartu akun. html=True → nilai yang bisa di-copy dibungkus <code>
    (monospace + tap-to-copy di Telegram); teks biasa tetap plain."""
    u = db["users"][name]
    dom = db.get("domain") or "IP-SERVER"
    end = expires_dt(u)
    start = u.get("created_at")
    start = dt.datetime.fromisoformat(start) if start else dt.datetime.combine(
        dt.date.fromisoformat(u.get("created", today().isoformat())), dt.time(0, 0))
    trial = u.get("plan") == "trial" or name.startswith("trial")
    geo = ensure_geo(db)
    ns, pub = slowdns(db)
    uu = u["uuid"]
    tls_ports = ", ".join(str(p) for p in TLS_PORTS)
    ntls_ports = ", ".join(str(p) for p in NTLS_PORTS)

    def mono(v):
        v = str(v)
        return "<code>%s</code>" % _hesc(v, quote=False) if html else v

    def row(label, val, m=True):
        return "%-8s : %s" % (label, mono(val) if m else val)

    L = []
    L.append("╭━━〔 %s 〕" % ("TRIAL VLESS ACCOUNT" if trial else "VLESS ACCOUNT"))
    L.append("┣━━〔 MASA AKTIF 〕")
    L.append(row("Dibuat", fmt_ts(start), False))
    L.append(row("Berakhir", fmt_ts(end), False))
    L.append(row("Sisa", fmt_sisa(end), False))
    L.append("┣━━〔 VLESS DETAILS 〕")
    L.append(row("REMARKS", name))
    L.append(row("HOST", dom))
    L.append(row("PORT TLS", tls_ports))
    L.append(row("PORT NTLS", ntls_ports))
    L.append(row("PORT GRPC", "443"))
    L.append(row("PORT ANY", "443"))
    L.append(row("UUID", uu))
    L.append(row("ENCRYPTION", "none"))
    L.append(row("SECURITY", "tls / none"))
    enc = vlessenc_enabled(db)
    L.append(row("NETWORK", "ws, grpc, upgrade, xhttp, enc" if enc else "ws, grpc, upgrade, xhttp"))
    L.append(row("PATH WS", PATHS["vless"]))
    L.append(row("SERVICE", GRPC_SERVICE))
    L.append(row("PATH UPGRADE", PATHS["vless-up"]))
    L.append(row("PATH XHTTP", PATHS["vless-xhttp"]))
    if enc:
        L.append(row("PATH ENC", PATHS["vless-enc"]))
        L.append(row("ENC KEY", enc["encryption"]))
    L.append(row("QUOTA", "Tanpa batas", False))
    L.append(row("IP LIMIT", "Tanpa batas", False))
    L.append("┣━━〔 VLESS URL 〕")
    urls = [
        ("TLS", "vless://%s@%s:443?type=ws&path=%%2Fvless&security=tls&sni=%s&host=%s&alpn=http%%2F1.1&encryption=none#%s" % (uu, dom, dom, dom, name)),
        ("Non-TLS", "vless://%s@%s:80?type=ws&path=%%2Fvless&security=none&host=%s&encryption=none#%s" % (uu, dom, dom, name)),
        ("gRPC", "vless://%s@%s:443?type=grpc&serviceName=%s&security=tls&sni=%s&alpn=h2&encryption=none#%s" % (uu, dom, GRPC_SERVICE, dom, name)),
        ("Up TLS", "vless://%s@%s:443?type=httpupgrade&path=%%2Fupvless&security=tls&sni=%s&host=%s&alpn=http%%2F1.1&encryption=none#%s" % (uu, dom, dom, dom, name)),
        ("Up Non-TLS", "vless://%s@%s:80?type=httpupgrade&path=%%2Fupvless&security=none&host=%s&encryption=none#%s" % (uu, dom, dom, name)),
        ("XHTTP TLS", "vless://%s@%s:443?type=xhttp&path=%%2Fxhvless&host=%s&mode=auto&security=tls&sni=%s&alpn=h2&encryption=none#%s" % (uu, dom, dom, dom, name)),
        ("XHTTP Non-TLS", "vless://%s@%s:80?type=xhttp&path=%%2Fxhvless&host=%s&mode=auto&security=none&encryption=none#%s" % (uu, dom, dom, name)),
    ]
    if enc:
        urls.append(("ENC TLS", "vless://%s@%s:443?type=ws&path=%%2Fvless-enc&security=tls&sni=%s&host=%s&alpn=http%%2F1.1&encryption=%s#%s" % (uu, dom, dom, dom, enc["encryption"], name)))
        urls.append(("ENC Non-TLS", "vless://%s@%s:80?type=ws&path=%%2Fvless-enc&security=none&host=%s&encryption=%s#%s" % (uu, dom, dom, enc["encryption"], name)))
    if ns:
        urls.append(("OneRing (1FTunnel)", "vless://%s@%s:443?type=ws&path=%%2Fvless&security=tls&sni=onering%%3A%s%%3A%s&host=%s&alpn=http%%2F1.1&allowInsecure=1&encryption=none#%s-onering" % (uu, dom, dom, dom, dom, name)))
        urls.append(("SlowDNS (1FTunnel)", "vless://%s@%s:80?type=ws&path=%%2Fvless&security=none&host=%s&encryption=none&slowdns=%s&slowdnskey=%s#%s-slowdns" % (uu, dom, dom, ns, pub, name)))
    for label, url in urls:
        L.append(label)
        L.append(mono(url))
    if ns:
        L.append("┣━━〔 SLOWDNS 〕")
        L.append(row("NS", ns))
        L.append(row("Pubkey", pub))
        L.append(row("Tipe DNS", "1FT5") + " (TXT, pilih setelah impor)")
    L.append("┣━━〔 HOST INFORMATION 〕")
    L.append(row("Domain", dom))
    L.append(row("SNI", dom))
    L.append(row("City", geo.get("city") or "-", False))
    L.append(row("ISP", geo.get("isp") or "-", False))
    L.append("┣━━〔 PORTS 〕")
    L.append(row("WS TLS", tls_ports))
    L.append(row("WS NTLS", ntls_ports))
    L.append(row("GRPC TLS", "443"))
    L.append(row("ANY PORT", "443"))
    L.append("╰━━━━━━━━━━━━━━━━━━━━━━")
    L.append("© Telegram Bots %s - %d" % (bot_name(db), today().year))
    L.append("Terima kasih telah menggunakan layanan kami.")
    return "\n".join(L)


# ------------------------------------------------------------------- perintah

def create_user(db, name, days=0, hours=0, password=None, plan=None):
    if name in db["users"]:
        raise SystemExit("akun %s sudah ada" % name)
    pw = password or rand_pass()
    uu = str(uuid.uuid4())
    start = now()
    end = start + dt.timedelta(days=days, hours=hours)
    run("id -u %s >/dev/null 2>&1 || useradd -m -s /bin/bash %s" % (name, name))
    subprocess.run("chpasswd", input="%s:%s\n" % (name, pw), text=True,
                   capture_output=True, check=True)
    u = {"password": pw, "uuid": uu, "expiry": end.date().isoformat(),
         "created": start.date().isoformat(), "created_at": start.isoformat(timespec="minutes"),
         "expires_at": end.isoformat(timespec="minutes")}
    if plan:
        u["plan"] = plan
    db["users"][name] = u
    save(db)
    render(db)
    return u


def delete_user(db, name):
    if name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % name)
    del db["users"][name]
    save(db)
    run("pkill -u %s >/dev/null 2>&1; userdel -r %s >/dev/null 2>&1" % (name, name))
    render(db)


def renew_user(db, name, days=0, hours=0):
    if name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % name)
    end = now() + dt.timedelta(days=days, hours=hours)
    u = db["users"][name]
    u["expiry"] = end.date().isoformat()
    u["expires_at"] = end.isoformat(timespec="minutes")
    save(db)
    render(db)
    return u


def cmd_init(args):
    os.makedirs(SCFT, exist_ok=True)
    os.chmod(SCFT, 0o755)
    if not os.path.isfile(DB):
        save({"domain": args.domain or "", "users": {}})
    db = load()
    if args.domain:
        db["domain"] = args.domain
    if getattr(args, "ns_domain", ""):
        db["ns_domain"] = args.ns_domain
    save(db)
    render(db)


def cmd_add(args):
    db = load()
    create_user(db, args.name, days=args.days if args.days is not None else 30,
                hours=args.hours or 0, password=args.password)
    print(card(db, args.name))


def cmd_del(args):
    db = load()
    delete_user(db, args.name)
    print("akun %s dihapus" % args.name)


def cmd_renew(args):
    db = load()
    renew_user(db, args.name, days=args.days if args.days is not None else 30,
               hours=args.hours or 0)
    print(card(db, args.name))


def print_info(db, name):
    print(card(db, name))


def cmd_list(args):
    db = load()
    if not db.get("users"):
        print("belum ada akun")
        return
    print("%-16s %-17s %-12s %-8s %s" % ("NAMA", "EXPIRY", "PASSWORD", "STATUS", "UUID"))
    for n, u in sorted(db["users"].items()):
        print("%-16s %-17s %-12s %-8s %s" % (
            n, expires_dt(u).strftime("%Y-%m-%d %H:%M"), u["password"],
            "aktif" if active(u, db) else "expired", u["uuid"]))


def cmd_info(args):
    db = load()
    if args.name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % args.name)
    print(card(db, args.name))


def cmd_expire(args):
    db = load()
    changed = 0
    for n, u in db["users"].items():
        if not active(u, db):
            changed += 1
            run("usermod -L %s >/dev/null 2>&1" % n)
        else:
            run("usermod -U %s >/dev/null 2>&1" % n)
    if changed:
        render(db)
    print("%d akun kedaluwarsa" % changed)


LE_WEBROOT = "/var/www/html"


def le_issue(domain):
    """Sertifikat Let's Encrypt lewat webroot: nginx tetap melayani klien.

    Halaman ACME dilayani nginx dari /var/www/html (ada di conf SCFT), jadi
    tidak perlu mematikan nginx seperti mode standalone. Return (ok, pesan).
    """
    if not shutil.which("certbot"):
        return False, "certbot belum terpasang"
    os.makedirs(LE_WEBROOT, exist_ok=True)
    cmd = ["certbot", "certonly", "--webroot", "-w", LE_WEBROOT, "-d", domain,
           "--cert-name", domain, "--expand", "--non-interactive",
           "--agree-tos", "--register-unsafely-without-email",
           "--keep-until-expiring"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return False, "certbot timeout"
    if os.path.isfile("%s/%s/fullchain.pem" % (LE_DIR, domain)):
        return True, "ok"
    tail = (r.stderr or r.stdout or "").strip().splitlines()
    return False, (tail[-1] if tail else "exit %d" % r.returncode)


def cmd_set_domain(args):
    db = load()
    db["domain"] = args.domain
    save(db)
    render(db)
    print("domain: %s" % args.domain)
    if getattr(args, "no_cert", False):
        return
    ok, msg = le_issue(args.domain)
    if ok:
        render(db)
        print("sertifikat Let's Encrypt: %s" % args.domain)
    else:
        print("sertifikat Let's Encrypt gagal (%s); TLS tetap pakai sertifikat lama" % msg)


def cmd_vlessenc(args):
    db = load()
    act = args.action or "status"
    if act == "on":
        keys = vlessenc_keys(regenerate=False)
        if not keys:
            raise SystemExit("VLESS enkripsi tidak didukung biner Xray ini (xray vlessenc gagal)")
        db["vless_enc"] = True
        save(db)
        render(db)
        print("VLESS enkripsi: ON — ws path %s" % PATHS["vless-enc"])
        print("kunci klien  : %s" % keys["encryption"])
    elif act == "off":
        db["vless_enc"] = False
        save(db)
        render(db)
        print("VLESS enkripsi: OFF (inbound %s dilepas)" % PATHS["vless-enc"])
    else:
        keys = vlessenc_keys()
        print("VLESS enkripsi: %s" % ("ON" if vlessenc_enabled(db) else "OFF"))
        print("path          : %s" % PATHS["vless-enc"])
        print("dukungan xray : %s" % ("ya" if keys else "tidak"))
        if keys:
            print("kunci klien   : %s" % keys["encryption"])


def cmd_set_ns_domain(args):
    db = load()
    db["ns_domain"] = args.ns_domain
    save(db)
    render(db)
    print("ns domain: %s" % args.ns_domain)


def slowdns_state():
    """(ns_domain, pubkey, aktif) untuk dasbor/status."""
    db = load()
    ns = db.get("ns_domain") or ""
    pub = ""
    try:
        with open(SCFT + "/dnstt.pub") as f:
            pub = f.read().strip()
    except OSError:
        pass
    act = run("systemctl is-active --quiet scft-dnstt").returncode == 0
    return ns, pub, act


def udp53_bypass():
    """udp-custom menyuntik DNAT 'udp 1-65535 -> 36712' tiap start dan menelan DNS :53.
    Pasang bypass RETURN untuk UDP 53 (runtime + drop-in agar bertahan setelah restart/boot)."""
    nftg = "nft list table ip nat 2>/dev/null | grep -q 'udp dport 53 return'"
    dd = "/etc/systemd/system/scft-udpcustom.service.d"
    os.makedirs(dd, exist_ok=True)
    with open(dd + "/10-slowdns.conf", "w") as f:
        f.write("[Service]\nExecStartPost=/bin/sh -c 'sleep 1; " + nftg +
                " || nft insert rule ip nat PREROUTING udp dport 53 return'\n")
    if run(nftg).returncode != 0:
        run("nft insert rule ip nat PREROUTING udp dport 53 return")
    run("systemctl daemon-reload")


def dnstt_tuning():
    """Tuning dnstt mengikuti tier unit vendor (RAM total + jumlah vCPU).

    Tier besar (RAM >= 3,6 GB & >= 4 vCPU): 768M / KCP 4096 / antrean 2048 / GOGC 200
    Tier sedang (RAM >= 1,8 GB & >= 2 vCPU): 512M / KCP 3072 / antrean 1024 / GOGC 150
    Tier kecil: 192M / KCP 2048 / antrean 512 / GOGC 100
    GOMEMLIMIT = 75% MemoryMax; GOMAXPROCS = semua core (tidak di-cap).
    """
    ram_kb = 0
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    ram_kb = int(line.split()[1])
                    break
    except (OSError, ValueError):
        pass
    cores = os.cpu_count() or 1
    if ram_kb >= 3600000 and cores >= 4:
        mem_max, kcp, queue, gogc = 768, 4096, 2048, 200
    elif ram_kb >= 1800000 and cores >= 2:
        mem_max, kcp, queue, gogc = 512, 3072, 1024, 150
    else:
        mem_max, kcp, queue, gogc = 192, 2048, 512, 100
    return {"mem_max": mem_max, "gomemlimit": mem_max * 3 // 4, "kcp": kcp,
            "queue": queue, "gogc": gogc, "cores": cores}


def cmd_dnstt(args):
    if args.disable:
        run("systemctl disable --now scft-dnstt scft-dnstt-route >/dev/null 2>&1")
        print("SlowDNS (dnstt) dimatikan")
        return
    db = load()
    ns = (args.ns or db.get("ns_domain") or "").strip()
    if not ns:
        raise SystemExit("ns domain belum ada: scft dnstt --ns ns.contoh.com")
    server = BIN + "/dnstt-server"
    if not os.path.isfile(server):
        raise SystemExit("dnstt-server belum terpasang: %s" % server)
    # port 53 dipakai systemd-resolved (stub 127.0.0.53)? matikan stub-nya
    if run("ss -lunH | awk '{print $4}' | grep -qE '(:|\\.)53$'").returncode == 0:
        if run("systemctl is-active -q systemd-resolved").returncode == 0:
            os.makedirs("/etc/systemd/resolved.conf.d", exist_ok=True)
            with open("/etc/systemd/resolved.conf.d/scft.conf", "w") as f:
                f.write("[Resolve]\nDNSStubListener=no\nDNS=1.1.1.1 8.8.8.8\n")
            run("ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf; "
                "systemctl restart systemd-resolved")
            time.sleep(1)
        if run("ss -lunH | awk '{print $4}' | grep -qE '(:|\\.)53$'").returncode == 0 \
                and run("ss -lunpH | grep -q dnstt-server").returncode != 0:
            print("PERINGATAN: UDP 53 masih dipakai proses lain, dnstt bisa gagal start")
    key, pubf = SCFT + "/dnstt.key", SCFT + "/dnstt.pub"
    if not (os.path.isfile(key) and os.path.isfile(pubf)):
        r = subprocess.run([server, "-gen-key", "-privkey-file", key, "-pubkey-file", pubf],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("gagal membuat kunci dnstt: %s" % (r.stderr or r.stdout).strip())
        os.chmod(key, 0o600)
    route = """[Unit]
Description=SCFT SlowDNS router (dnstt stream -> SSH / VLESS WS)
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %s/slowdns_route.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
""" % LIB
    unit = """[Unit]
Description=SCFT SlowDNS dnstt (:53 -> router 11433)
After=network.target scft-dnstt-route.service
Wants=scft-dnstt-route.service

[Service]
Type=simple
ExecStart=%s/dnstt-server -udp :53 -privkey-file %s %s 127.0.0.1:11433
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
""" % (BIN, key, ns)
    with open("/etc/systemd/system/scft-dnstt-route.service", "w") as f:
        f.write(route)
    with open("/etc/systemd/system/scft-dnstt.service", "w") as f:
        f.write(unit)
    # Drop-in parity: samakan ExecStart + Environment + sandbox dengan unit vendor
    # SC 1FORCR untuk VPS ini (nilai tier dihitung dari RAM/vCPU, lihat dnstt_tuning).
    tn = dnstt_tuning()
    parity = """[Unit]
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=
ExecStart=%s/dnstt-server -udp :53 -privkey-file %s -mtu 1232 -record-queue %d %s 127.0.0.1:11433
Environment=GOMEMLIMIT=%dMiB
Environment=SLOWDNS_KCP_WINDOW=%d
Environment=SLOWDNS_KCP_INTERVAL=10
Environment=SLOWDNS_KCP_ACK_NODELAY=0
Environment=GOMAXPROCS=%d
Environment=GOGC=%d
Environment=SLOWDNS_XQ=1
Environment=SLOWDNS_UDP_BATCH=16
Environment=SLOWDNS_APP_LOCK=off
Environment=SLOWDNS_SESSION_SOCKET=/run/scft-dnstt/sessions.sock
RuntimeDirectory=scft-dnstt
RuntimeDirectoryMode=0700
MemoryMax=%dM
TasksMax=64
LimitNOFILE=8192
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
LogRateLimitIntervalSec=60
LogRateLimitBurst=120
RestartSec=3
""" % (BIN, key, tn["queue"], ns, tn["gomemlimit"], tn["kcp"], tn["cores"], tn["gogc"],
       tn["mem_max"])
    # Kunci aplikasi (SLOWDNS_APP_LOCK) wajib MATI: server harus menerima semua
    # klien dnstt (1FTunnel lama/baru dan klien dnstt lain). Drop-in ini
    # diterapkan terakhir (zz-) sehingga menang atas drop-in lain yang membawanya on.
    os.makedirs("/etc/systemd/system/scft-dnstt.service.d", exist_ok=True)
    with open("/etc/systemd/system/scft-dnstt.service.d/10-parity.conf", "w") as f:
        f.write(parity)
    with open("/etc/systemd/system/scft-dnstt.service.d/zz-applock-off.conf", "w") as f:
        f.write("[Service]\nEnvironment=SLOWDNS_APP_LOCK=off\n")
    udp53_bypass()
    run("systemctl daemon-reload; systemctl enable -q scft-dnstt-route scft-dnstt; "
        "systemctl restart scft-dnstt-route; systemctl restart scft-dnstt")
    db["ns_domain"] = ns
    save(db)
    render(db)
    if run("systemctl is-active --quiet scft-dnstt").returncode == 0:
        with open(pubf) as f:
            pub = f.read().strip()
        print("SlowDNS aktif\nNS      : %s\nPubkey  : %s\nPort    : udp 53 %s" % (
            ns, pub if len(pub) <= 60 else pub[:57] + "...", "PUBLIK (cek firewall/security group)"))
        print("Status  : dnstt-server menunggu query DNS untuk %s -> router 11433 (SSH 143 / VLESS ws 80)" % ns)
    else:
        print("scft-dnstt GAGAL start; cek: journalctl -u scft-dnstt -n 20 --no-pager")


def cmd_geo(args):
    db = load()
    db.pop("geo", None)
    geo = ensure_geo(db)
    print(json.dumps(geo or {"info": "tidak tersedia"}, indent=1))


def cmd_bot(args):
    if args.disable:
        run("systemctl disable --now scft-bot >/dev/null 2>&1")
        print("bot dimatikan")
        return
    try:
        with open(BOT_CF) as f:
            cf = json.load(f)
    except (OSError, ValueError):
        cf = {}
    cf.setdefault("admins", [])
    cf.setdefault("token", "")
    if args.token:
        cf["token"] = args.token.strip()
    if args.admin:
        for a in args.admin:
            a = str(a).strip()
            if a and a not in cf["admins"]:
                cf["admins"].append(a)
    if args.username:
        cf["username"] = args.username.strip().lstrip("@")
    if not cf["token"]:
        raise SystemExit("token bot belum ada: scft bot --token <TOKEN> --admin <CHAT_ID>")
    if not cf.get("username"):
        try:
            with urlreq.urlopen("https://api.telegram.org/bot%s/getMe" % cf["token"], timeout=8) as r:
                data = json.loads(r.read().decode())
            cf["username"] = data.get("result", {}).get("username", "")
        except Exception:  # noqa: BLE001
            pass
    os.makedirs(SCFT, exist_ok=True)
    with open(BOT_CF, "w") as f:
        json.dump(cf, f, indent=1)
    os.chmod(BOT_CF, 0o600)
    botpy = "/usr/local/lib/scft/bot.py"
    if not os.path.isfile(botpy):
        raise SystemExit("bot.py belum ada di %s (jalankan installer ulang)" % botpy)
    unit = """[Unit]
Description=SCFT Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %s
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
""" % botpy
    with open("/etc/systemd/system/scft-bot.service", "w") as f:
        f.write(unit)
    run("systemctl daemon-reload; systemctl enable -q scft-bot; systemctl restart scft-bot")
    db = load()
    db["bot_name"] = cf.get("username", "")
    save(db)
    print("bot aktif: @%s (admin: %s)" % (cf.get("username") or "?", ", ".join(cf["admins"]) or "belum ada"))


def main():
    ap = argparse.ArgumentParser(prog="scft")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("init")
    p.add_argument("--domain", default="")
    p.add_argument("--ns-domain", default="")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("add")
    p.add_argument("name")
    p.add_argument("days", nargs="?", type=int, default=None)
    p.add_argument("--hours", type=int, default=0)
    p.add_argument("--password", default=None)
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("del")
    p.add_argument("name")
    p.set_defaults(fn=cmd_del)

    p = sub.add_parser("renew")
    p.add_argument("name")
    p.add_argument("days", nargs="?", type=int, default=None)
    p.add_argument("--hours", type=int, default=0)
    p.set_defaults(fn=cmd_renew)

    p = sub.add_parser("list")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("info")
    p.add_argument("name")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("link")
    p.add_argument("name")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("render")
    p.set_defaults(fn=lambda a: render() and print("config ditulis ulang"))

    p = sub.add_parser("expire")
    p.set_defaults(fn=cmd_expire)

    p = sub.add_parser("set-domain")
    p.add_argument("domain")
    p.add_argument("--no-cert", action="store_true")
    p.set_defaults(fn=cmd_set_domain)

    p = sub.add_parser("vlessenc")
    p.add_argument("action", nargs="?", default="status", choices=["on", "off", "status"])
    p.set_defaults(fn=cmd_vlessenc)

    p = sub.add_parser("set-ns-domain")
    p.add_argument("ns_domain")
    p.set_defaults(fn=cmd_set_ns_domain)

    p = sub.add_parser("dnstt")
    p.add_argument("--ns", default="")
    p.add_argument("--disable", action="store_true")
    p.set_defaults(fn=cmd_dnstt)

    p = sub.add_parser("geo")
    p.set_defaults(fn=cmd_geo)

    p = sub.add_parser("bot")
    p.add_argument("--token", default="")
    p.add_argument("--admin", action="append", default=[])
    p.add_argument("--username", default="")
    p.add_argument("--disable", action="store_true")
    p.set_defaults(fn=cmd_bot)

    args = ap.parse_args()
    if not args.cmd:
        print("SCFT - ketik: scft add <nama> [hari] | scft list | scft info <nama>")
        ap.print_help()
        return
    args.fn(args)


if __name__ == "__main__":
    main()
