#!/usr/bin/env python3
"""SCFT account manager: akun SSH/WS + konfigurasi layanan.

Semua data di /etc/scft/accounts.json (tanpa lisensi, tanpa jaringan).
Perintah:
  init [--domain D]        siapkan berkas & konfigurasi awal
  add NAMA [HARI]          buat akun (default 30 hari)
  del NAMA                 hapus akun
  renew NAMA [HARI]        perpanjang dari hari ini
  list                     daftar akun
  info NAMA                detail koneksi satu akun
  render                   tulis ulang config xray/zivpn/udp-custom/banner
  expire                   kunci akun yang lewat masa aktif
  set-domain D             ganti domain (tulis ulang nginx)
  link NAMA                ringkasan link koneksi
"""
import argparse
import datetime as dt
import json
import os
import random
import string
import subprocess
import sys
import uuid

SCFT = "/etc/scft"
DB = SCFT + "/accounts.json"
XRAY_CFG = "/usr/local/etc/scft/xray.json"
NGINX_CF = "/etc/nginx/conf.d/scft.conf"
ZIVPN_CF = "/etc/scft/zivpn.json"
UDP_CF = "/opt/scft/udp/config.json"
BIN = "/usr/local/lib/scft/bin"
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
XRAY_PORTS = {"vless": 10001, "vmess": 10002, "trojan": 10003}
PATHS = {"vless": "/vless", "vmess": "/vmess", "trojan": "/trojan", "ssh": "/ssh"}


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


def active(u, db):
    return u.get("expiry", "2099-01-01") >= today().isoformat()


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
            lines.append(" %-12s s/d %s" % (name, u.get("expiry", "-")))
    lines.append("======================================")
    with open(SCFT + "/banner", "w") as f:
        f.write("\n".join(lines) + "\n")


def write_xray(db, users):
    live = [(n, u) for n, u in sorted(users.items()) if active(u, db)]
    inbounds = []
    for proto, port in XRAY_PORTS.items():
        if proto == "vless":
            clients = [{"id": u["uuid"], "email": n, "encryption": "none"} for n, u in live]
            settings = {"clients": clients, "decryption": "none"}
            if not clients:
                settings["clients"] = []
        elif proto == "vmess":
            clients = [{"id": u["uuid"], "alterId": 0, "email": n} for n, u in live]
            settings = {"clients": clients}
        else:
            clients = [{"password": u["password"], "email": n} for n, u in live]
            settings = {"clients": clients}
        inbounds.append({
            "tag": "%s-ws" % proto,
            "listen": "127.0.0.1",
            "port": port,
            "protocol": proto,
            "settings": settings,
            "streamSettings": {"network": "ws", "wsSettings": {"path": PATHS[proto]}},
            "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True},
        })
    cfg = {
        "log": {"loglevel": "warning"},
        "inbounds": inbounds,
        "outbounds": [
            {"tag": "direct", "protocol": "freedom", "settings": {"domainStrategy": "UseIPv4"}},
            {"tag": "block", "protocol": "blackhole", "settings": {}},
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {"type": "field", "ip": [
                    "0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16",
                    "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10"],
                 "outboundTag": "block"},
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


def write_nginx(db, users):
    cert, key = cert_paths(db)
    dom = db.get("domain") or "_"
    locs = []
    for proto, port in list(XRAY_PORTS.items()) + [("ssh", PORTS["sshws_local"])]:
        locs.append("""
    location %(p)s {
        proxy_pass http://127.0.0.1:%(port)d;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_buffering off;
        proxy_read_timeout 1h;
        proxy_send_timeout 1h;
    }""" % {"p": PATHS[proto], "port": port})
    locs = "".join(locs)
    conf = """# Dibuat SCFT (scft.py) - jangan sunting manual, ubah lewat 'scft'
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    listen [::]:80;
    server_name %(dom)s;
    location = / {
        default_type text/plain;
        return 200 "SCFT OK\\n";
    }
%(locs)s
    location / { return 404; }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name %(dom)s;
    ssl_certificate %(cert)s;
    ssl_certificate_key %(key)s;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:SCFTTLS:5m;
%(locs)s
    location / { return 404; }
}
""" % {"dom": dom, "cert": cert, "key": key, "locs": locs}
    with open(NGINX_CF, "w") as f:
        f.write(conf)


def render(db=None):
    db = db or load()
    users = db.get("users", {})
    write_xray(db, users)
    write_zivpn(db, users)
    write_udpcustom(db, users)
    write_banner(db, users)
    if os.path.isdir("/etc/nginx/conf.d"):
        write_nginx(db, users)
    for svc in ("scft-xray", "scft-zivpn", "scft-udpcustom"):
        run("systemctl is-active --quiet %s && systemctl restart %s" % (svc, svc))
    return db


def cmd_init(args):
    os.makedirs(SCFT, exist_ok=True)
    os.chmod(SCFT, 0o755)
    if not os.path.isfile(DB):
        save({"domain": args.domain or "", "users": {}})
    db = load()
    if args.domain:
        db["domain"] = args.domain
    save(db)
    render(db)


def cmd_add(args):
    db = load()
    name = args.name
    if name in db["users"]:
        raise SystemExit("akun %s sudah ada" % name)
    days = args.days if args.days is not None else 30
    pw = args.password or rand_pass()
    uu = str(uuid.uuid4())
    exp = (today() + dt.timedelta(days=days)).isoformat()
    run("id -u %s >/dev/null 2>&1 || useradd -m -s /bin/bash %s" % (name, name))
    subprocess.run("chpasswd", input="%s:%s\n" % (name, pw), text=True, capture_output=True, check=True)
    db["users"][name] = {"password": pw, "uuid": uu, "expiry": exp,
                         "created": today().isoformat()}
    save(db)
    render(db)
    print_info(db, name)


def cmd_del(args):
    db = load()
    if args.name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % args.name)
    del db["users"][args.name]
    save(db)
    run("pkill -u %s >/dev/null 2>&1; userdel -r %s >/dev/null 2>&1" % (args.name, args.name))
    render(db)
    print("akun %s dihapus" % args.name)


def cmd_renew(args):
    db = load()
    if args.name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % args.name)
    days = args.days if args.days is not None else 30
    db["users"][args.name]["expiry"] = (today() + dt.timedelta(days=days)).isoformat()
    save(db)
    render(db)
    print_info(db, args.name)


def print_info(db, name):
    u = db["users"][name]
    dom = db.get("domain") or "IP-SERVER"
    print("""
Akun   : %(n)s
Pass   : %(pw)s
UUID   : %(uu)s
Expiry : %(exp)s
────────────────────────────────────────
SSH    : ssh %(n)s@%(dom)s -p %(ssh)d
WS     : %(dom)s:%(p80)d%(sshpath)s  (ws) / :443%(sshpath)s (wss)
UDPGW  : 127.0.0.1:%(udpgw)d (forward via SSH)
ZIVPN  : %(dom)s:%(zivpn)d password %(pw)s
VOICE  : %(dom)s:%(udp)d password %(pw)s
────────────────────────────────────────
VMess  : %(dom)s:443%(pvmess)s  id %(uu)s  alterId 0  TLS
VLESS  : %(dom)s:443%(pvless)s  id %(uu)s  TLS  (ws)
Trojan : %(dom)s:443%(ptrojan)s  password %(pw)s  TLS
""" % {"n": name, "pw": u["password"], "uu": u["uuid"], "exp": u.get("expiry", "-"),
       "dom": dom, "ssh": PORTS["ssh"], "p80": 80, "sshpath": PATHS["ssh"],
       "udpgw": PORTS["udpgw"], "zivpn": PORTS["zivpn"], "udp": PORTS["udpcustom"],
       "pvmess": PATHS["vmess"], "pvless": PATHS["vless"], "ptrojan": PATHS["trojan"]})


def cmd_list(args):
    db = load()
    if not db.get("users"):
        print("belum ada akun")
        return
    print("%-16s %-12s %-12s %-8s %s" % ("NAMA", "EXPIRY", "PASSWORD", "STATUS", "UUID"))
    for n, u in sorted(db["users"].items()):
        print("%-16s %-12s %-12s %-8s %s" % (
            n, u.get("expiry", "-"), u["password"],
            "aktif" if active(u, db) else "expired", u["uuid"]))


def cmd_info(args):
    db = load()
    if args.name not in db["users"]:
        raise SystemExit("akun %s tidak ada" % args.name)
    print_info(db, args.name)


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


def cmd_set_domain(args):
    db = load()
    db["domain"] = args.domain
    save(db)
    render(db)
    print("domain: %s" % args.domain)


def main():
    ap = argparse.ArgumentParser(prog="scft")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("init")
    p.add_argument("--domain", default="")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("add")
    p.add_argument("name")
    p.add_argument("days", nargs="?", type=int, default=None)
    p.add_argument("--password", default=None)
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("del")
    p.add_argument("name")
    p.set_defaults(fn=cmd_del)

    p = sub.add_parser("renew")
    p.add_argument("name")
    p.add_argument("days", nargs="?", type=int, default=None)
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
    p.set_defaults(fn=cmd_set_domain)

    args = ap.parse_args()
    if not args.cmd:
        # menu sederhana
        print("SCFT - ketik: scft add <nama> [hari] | scft list | scft info <nama>")
        ap.print_help()
        return
    args.fn(args)


if __name__ == "__main__":
    main()
