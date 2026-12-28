#!/usr/bin/env python3
"""SC NEXUS - menu terminal SCFT.

Tampilan dasbor ala SC 1FORCR NEXUS. Semua data diambil lokal
(/proc, df, systemctl, /etc/scft/accounts.json). Tanpa lisensi,
tanpa timer kedaluwarsa, tanpa panggilan ke server luar.
"""
import getpass
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

VERSION = "1.2"
SCFT_DB = "/etc/scft/accounts.json"
TRAFFIC_DB = "/var/lib/scft/traffic.json"
BACKUP_DIR = "/root/backup"
UNITS = [
    ("SSH", "ssh"),
    ("DROPBEAR", "scft-dropbear"),
    ("SSH-WS", "scft-sshws"),
    ("XRAY", "scft-xray"),
    ("UDPGW", "scft-udpgw"),
    ("ZIVPN", "scft-zivpn"),
    ("UDPHC", "scft-udpcustom"),
    ("NGINX", "nginx"),
    ("DNSTT", "scft-dnstt"),
]
PORTS = [
    ("443", "tcp", "TLS / WS (nginx)"),
    ("80", "tcp", "HTTP / WS (nginx)"),
    ("143", "tcp", "Dropbear"),
    ("109", "tcp", "Dropbear"),
    ("8880", "tcp", "SSH-WS"),
    ("5667", "udp", "ZIVPN"),
    ("36712", "udp", "UDP custom"),
    ("7300", "tcp", "UDPGW"),
    ("53", "udp", "SlowDNS dnstt"),
]

RESET = "\033[0m"
BOLD = "\033[1m"
CY = "\033[38;5;51m"
WH = "\033[38;5;231m"
GR = "\033[38;5;46m"
OR = "\033[38;5;214m"
RD = "\033[38;5;203m"
DM = "\033[38;5;245m"
MG = "\033[38;5;213m"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis(s):
    return len(ANSI_RE.sub("", s))


def clip(s, w):
    """Potong string berdasarkan lebar tampak (abaikan ANSI)."""
    out, n, i = [], 0, 0
    while i < len(s):
        if s[i] == "\x1b":
            j = s.find("m", i)
            if j == -1:
                break
            out.append(s[i:j + 1])
            i = j + 1
            continue
        if n >= w:
            break
        out.append(s[i])
        n += 1
        i += 1
    return "".join(out) + RESET


def pad(s, w, align="l"):
    s = clip(s, w)
    gap = max(0, w - vis(s))
    if align == "c":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    if align == "r":
        return " " * gap + s
    return s + " " * gap


def c(s, col):
    return "%s%s%s" % (col, s, RESET)


def run(cmd, timeout=25):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def box(title, lines, w, border=CY, tcol=OR, content=WH):
    inner = w - 2
    label = " %s " % title
    if len(label) > inner - 5:
        label = label[:inner - 5]
    fill = max(0, inner - 3 - len(label))
    top = "%s┌─[%s%s%s%s]%s%s┐%s" % (
        border, RESET, tcol, label, border, RESET,
        border + "─" * fill, RESET)
    out = [top]
    for ln in lines:
        out.append("%s│%s %s %s│%s" % (border, RESET, pad(ln, inner - 2), border, RESET))
    out.append("%s└%s┘%s" % (border, "─" * inner, RESET))
    return out


def hjoin(left, right, gap=1):
    rows = max(len(left), len(right))
    lw = vis(left[0]) if left else 0
    rw = vis(right[0]) if right else 0
    out = []
    for i in range(rows):
        a = left[i] if i < len(left) else " " * lw
        b = right[i] if i < len(right) else " " * rw
        out.append(a + " " * gap + b)
    return out


# ---------------------------------------------------------------- data lokal

def os_name():
    pretty = "Linux"
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    pretty = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return pretty


def cpu_pct():
    def snap():
        with open("/proc/stat") as f:
            parts = f.readline().split()[1:]
        vals = [int(x) for x in parts]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        return idle, sum(vals)
    try:
        i1, t1 = snap()
        time.sleep(0.2)
        i2, t2 = snap()
        dt = t2 - t1
        if dt <= 0:
            return 0.0
        return max(0.0, min(100.0, 100.0 * (1 - (i2 - i1) / dt)))
    except OSError:
        return 0.0


def mem_info():
    d = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                d[k] = int(v.strip().split()[0])
    except OSError:
        pass
    total = d.get("MemTotal", 0)
    avail = d.get("MemAvailable", d.get("MemFree", 0))
    used = max(0, total - avail)
    return used, total


def disk_info():
    try:
        st = os.statvfs("/")
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        return total - free, total
    except OSError:
        return 0, 0


def uptime_str():
    try:
        with open("/proc/uptime") as f:
            secs = int(float(f.read().split()[0]))
    except OSError:
        return "-"
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return "%dd %dh %dm" % (d, h, m)
    if h:
        return "%dh %dm" % (h, m)
    return "%dm" % m


def human(n):
    n = float(n)
    for unit in ("B", "K", "M", "G", "T"):
        if abs(n) < 1024 or unit == "T":
            return ("%.1f%s" if n < 10 else "%.0f%s") % (n, unit)
        n /= 1024.0
    return "%.1fT" % n


def net_dev():
    """(iface, rx_bytes, tx_bytes) untuk antarmuka utama."""
    try:
        with open("/proc/net/dev") as f:
            rows = f.read().splitlines()[2:]
    except OSError:
        return "-", 0, 0
    best = ("-", 0, 0)
    for row in rows:
        if ":" not in row:
            continue
        name, data = row.split(":", 1)
        name = name.strip()
        if name == "lo" or name.startswith(("veth", "docker", "br-", "tun", "tap")):
            continue
        parts = data.split()
        rx, tx = int(parts[0]), int(parts[8])
        if rx + tx >= best[1] + best[2]:
            best = (name, rx, tx)
    return best


def traffic_now():
    """(bulan_rx, bulan_tx, rx_total, tx_total) dalam byte."""
    _, rx, tx = net_dev()
    months = {}
    last = None
    try:
        with open(TRAFFIC_DB) as f:
            data = json.load(f)
        months = data.get("months", {})
        last = data.get("last")
    except (OSError, ValueError):
        pass
    key = time.strftime("%Y-%m")
    cur = months.get(key, {"rx": 0, "tx": 0})
    rx_m, tx_m = cur.get("rx", 0), cur.get("tx", 0)
    if last:
        drx = max(0, rx - last.get("rx", rx))
        dtx = max(0, tx - last.get("tx", tx))
        rx_m += drx
        tx_m += dtx
    return rx_m, tx_m, rx, tx


def speed_mbps():
    _, rx1, tx1 = net_dev()
    time.sleep(0.25)
    _, rx2, tx2 = net_dev()
    dt = 0.25
    return max(0.0, (rx2 - rx1) * 8 / dt / 1e6), max(0.0, (tx2 - tx1) * 8 / dt / 1e6)


def load_avg():
    try:
        with open("/proc/loadavg") as f:
            p = f.read().split()
        return p[0], p[1], p[2]
    except OSError:
        return "-", "-", "-"


def local_ip():
    rc, out = run("ip -4 route get 1.1.1.1 2>/dev/null | head -1", 5)
    m = re.search(r"src (\d+\.\d+\.\d+\.\d+)", out)
    if m:
        return m.group(1)
    rc, out = run("hostname -I 2>/dev/null", 5)
    return out.split()[0] if out.split() else "-"


def unit_active(unit):
    rc, _ = run("systemctl is-active --quiet %s" % unit, 5)
    return rc == 0


def slowdns():
    """(ns_domain, pubkey, aktif) SlowDNS/dnstt."""
    db = load_db()
    ns = db.get("ns_domain") or ""
    pub = ""
    try:
        with open("/etc/scft/dnstt.pub") as f:
            pub = f.read().strip()
    except OSError:
        pass
    return ns, pub, unit_active("scft-dnstt")


def bot_user():
    try:
        with open("/etc/scft/bot.json") as f:
            b = json.load(f)
        u = b.get("username") or ""
        if u:
            return "@" + u.lstrip("@"), unit_active("scft-bot")
        if b.get("token"):
            return "@? (token ada)", unit_active("scft-bot")
    except (OSError, ValueError):
        pass
    return "", False


def bot_cfg():
    try:
        with open("/etc/scft/bot.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def load_db():
    try:
        with open(SCFT_DB) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"domain": "", "users": {}}


def accounts():
    db = load_db()
    users = db.get("users", {})
    today = time.strftime("%Y-%m-%d")
    aktif = [n for n, u in users.items() if u.get("expiry", "2099-01-01") >= today]
    return db, users, aktif, len(users) - len(aktif)


# ---------------------------------------------------------------- tampilan

def banner(w):
    t1 = "%sS C   N E X U S%s  ·  S C F T" % (BOLD + OR, RESET)
    t2 = "%sID3 RIZZ · V%s · FREE & LOCAL%s" % (DM, VERSION, RESET)
    return [
        "%s╔%s╗%s" % (CY, "═" * (w - 2), RESET),
        "%s║%s║%s" % (CY, pad(t1, w - 2, "c"), RESET),
        "%s║%s║%s" % (CY, pad(t2, w - 2, "c"), RESET),
        "%s╚%s╝%s" % (CY, "═" * (w - 2), RESET),
    ]


def services_lines(cols):
    items = []
    for label, unit in UNITS:
        if unit_active(unit):
            items.append("%s %s" % (label, c("●GOOD", GR)))
        else:
            items.append("%s %s" % (label, c("●DOWN", RD)))
    per = max(1, cols // 14)
    out = []
    for i in range(0, len(items), per):
        out.append("  ".join(items[i:i + per]))
    return out or ["-"]


FULL_MENU = [
    ("01", "Manajemen Akun"),
    ("02", "Layanan & Status"),
    ("03", "Backup & Restore"),
    ("04", "Domain & SlowDNS"),
    ("05", "Monitor User"),
    ("06", "Tools"),
    ("07", "Service ON/OFF"),
    ("08", "Info & Cek Port"),
    ("09", "Bot Telegram"),
]
SHORT_MENU = [
    ("01", "Akun"), ("02", "Layanan"), ("03", "Backup"), ("04", "Domain"),
    ("05", "Monitor"), ("06", "Tools"), ("07", "ON/OFF"), ("08", "Port"),
    ("09", "Bot"),
]


def menu_lines(cols, short=False):
    items = SHORT_MENU if short else FULL_MENU
    longest = max(len("[%s] %s" % (n, t)) for n, t in items)
    per = 2 if cols >= 2 * longest + 1 else 1
    out = []
    for i in range(0, len(items), per):
        chunk = items[i:i + per]
        line = ""
        for n, t in chunk:
            cell = "%s %s" % (c("[%s]" % n, OR), t)
            line += pad(cell, longest + 1) if per == 2 else cell
        out.append(line.rstrip())
    out.append("%s Refresh    %s Keluar" % (c("[M]", MG), c("[X]", MG)))
    return out


def dashboard():
    size = shutil.get_terminal_size((80, 30))
    cols, rows = size.columns, size.lines
    w = max(38, min(cols - 1, 100))
    budget = max(8, rows - 1)

    cpu = cpu_pct()
    used_m, tot_m = mem_info()
    du, dtot = disk_info()
    dom = load_db().get("domain") or "-"
    iface, _, _ = net_dev()
    rx_m, tx_m, _, _ = traffic_now()
    down, up = speed_mbps()
    db, users, aktif, expired = accounts()
    la = load_avg()
    pct = lambda a, b: int(round(100.0 * a / b)) if b else 0

    hdr = banner(w)
    srv = [
        "OS     : %s" % os_name(),
        "Kernel : %s" % os.uname().release,
        "CPU    : %d%%  (load %s %s)" % (int(cpu), la[0], la[1]),
        "RAM    : %s/%s (%d%%)" % (human(used_m * 1024), human(tot_m * 1024), pct(used_m, tot_m)),
        "Disk   : %s/%s (%d%%)" % (human(du), human(dtot), pct(du, dtot)),
        "Uptime : %s" % uptime_str(),
    ]
    nsdom, nspub, nsact = slowdns()
    buser, buact = bot_user()
    net = [
        "IP     : %s" % local_ip(),
        "Domain : %s" % dom,
        "NS     : %s %s" % (nsdom or "-", c("●ON", GR) if nsact else c("●OFF", RD)),
        "Bot    : %s" % (("%s %s" % (buser, c("●ON", GR) if buact else c("●OFF", RD))) if buser else "-"),
        "Iface  : %s" % iface,
        "Host   : %s" % os.uname().nodename,
    ]
    acc = [
        "Total  : %d   %s %d   %s %d" % (len(users), c("AKTIF", GR), len(aktif), c("EXPIRED", RD), expired),
        "SSH %d · VMess %d · VLESS %d" % (len(aktif), len(aktif), len(aktif)),
        "Trojan %d · ZIVPN %d · UDP %d" % (len(aktif), len(aktif), len(aktif)),
    ]
    traffic = [
        "Bulan ini : %s ↓%s  ↑%s" % (time.strftime("%Y-%m"), c(human(rx_m), GR), c(human(tx_m), OR)),
        "Speed     : ↓ %s  ↑ %s" % (c("%.2f Mbit/s" % down, GR), c("%.2f Mbit/s" % up, OR)),
    ]

    def emit(out):
        if len(out) > budget:
            out = out[:budget]
        sys.stdout.write("\033[2J\033[H" + "\n".join(out) + "\n")
        sys.stdout.flush()

    # 1) layout lebar: dua kolom
    if cols >= 84:
        half = (w - 1) // 2
        blocks = [
            hjoin(box("SERVER", srv, half), box("NETWORK", net, w - 1 - half)),
            hjoin(box("SERVICES", services_lines(half - 4), half), box("ACCOUNTS", acc, w - 1 - half)),
            box("TRAFFIC", traffic, w),
            box("MAIN MENU", menu_lines(w - 4), w, border=OR, tcol=OR),
        ]
        out = hdr + [x for b in blocks for x in b]
        if len(out) <= budget:
            emit(out)
            return

    # 2) layout ringkas: panel bertumpuk
    compact = [
        ("SERVER", ["%s · %s · up %s" % (os_name(), os.uname().release, uptime_str()),
                    "CPU %d%%  RAM %d%%  DISK %d%%" % (int(cpu), pct(used_m, tot_m), pct(du, dtot))]),
        ("NETWORK", ["%s · %s" % (dom, local_ip()),
                     "NS %s %s" % (nsdom or "-", "ON" if nsact else "OFF"),
                     "↓%s ↑%s · %s/bln · %s" % (c("%.2fM" % down, GR), c("%.2fM" % up, OR), human(rx_m), iface)]),
        ("SERVICES", services_lines(w - 4)),
        ("ACCOUNTS", ["Total %d · Aktif %d · Expired %d" % (len(users), len(aktif), expired)]),
    ]
    for short in (False, True):
        blocks = [box(t, l, w) for t, l in compact]
        blocks.append(box("MAIN MENU", menu_lines(w - 4, short), w, border=OR, tcol=OR))
        out = hdr + [x for b in blocks for x in b]
        if len(out) <= budget:
            emit(out)
            return

    # 3) layar sangat pendek: satu panel status + menu
    status = [
        "%s · %s · up %s" % (os_name(), os.uname().release, uptime_str()),
        "CPU %d%%  RAM %d%%  DISK %d%%" % (int(cpu), pct(used_m, tot_m), pct(du, dtot)),
        "%s · %s" % (dom, local_ip()),
        "NS %s %s" % (nsdom or "-", "ON" if nsact else "OFF"),
        "↓%s ↑%s · %s/bln" % (c("%.2fM" % down, GR), c("%.2fM" % up, OR), human(rx_m)),
    ] + services_lines(w - 4) + ["Akun %d · Aktif %d · Expired %d" % (len(users), len(aktif), expired)]
    menu = box("MAIN MENU", menu_lines(w - 4, True), w, border=OR, tcol=OR)
    for head in (hdr, hdr[:1] + hdr[3:]):
        st = list(status)
        while True:
            out = head + box("STATUS", st, w) + menu
            if len(out) <= budget or len(st) <= 2:
                break
            st.pop()
        if len(out) <= budget:
            emit(out)
            return
    emit(out)


# ---------------------------------------------------------------- input util

def ask(msg):
    try:
        return input(msg).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return "x"


def pause():
    try:
        input(c("  ↵ Enter untuk lanjut ", DM))
    except (EOFError, KeyboardInterrupt):
        pass


def show(title, body, color=WH):
    sys.stdout.write("\033[2J\033[H")
    w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
    lines = []
    for raw in body.splitlines():
        lines.append(c(raw, color))
    print("\n".join(banner(w)))
    print("\n".join(box(title, lines, w)))
    print()


def show_out(title, rc, out):
    body = out.strip() or "(tidak ada output)"
    show(title, body, GR if rc == 0 else RD)
    pause()


# ---------------------------------------------------------------- submenu

def pick(prompt="  » pilih: "):
    return ask(c(prompt, CY)).lower()


def acct_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        db, users, aktif, expired = accounts()
        print("\n".join(banner(w)))
        print("\n".join(box("MANAJEMEN AKUN", [
            "Domain : %s   Akun : %d (aktif %d)" % (db.get("domain") or "-", len(users), len(aktif)),
            "",
            "%s  Daftar akun" % c("[1]", OR),
            "%s  Tambah akun" % c("[2]", OR),
            "%s  Hapus akun" % c("[3]", OR),
            "%s  Perpanjang akun" % c("[4]", OR),
            "%s  Tautan / detail akun" % c("[5]", OR),
            "%s  Expire akun (kunci kedaluwarsa)" % c("[6]", OR),
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            rc, out = run("scft list")
            show_out("DAFTAR AKUN", rc, out)
        elif ch == "2":
            name = ask("  Nama akun: ")
            if not name:
                continue
            days = ask("  Masa aktif (hari, default 30): ") or "30"
            rc, out = run("scft add %s %s" % (name, days))
            show_out("TAMBAH AKUN", rc, out)
        elif ch == "3":
            name = ask("  Nama akun yang dihapus: ")
            if not name:
                continue
            if pick("  Yakin hapus %s? [y/n]: " % name) != "y":
                continue
            rc, out = run("scft del %s" % name)
            show_out("HAPUS AKUN", rc, out)
        elif ch == "4":
            name = ask("  Nama akun: ")
            days = ask("  Tambah hari (default 30): ") or "30"
            if name:
                rc, out = run("scft renew %s %s" % (name, days))
                show_out("PERPANJANG AKUN", rc, out)
        elif ch == "5":
            name = ask("  Nama akun: ")
            if name:
                rc1, out1 = run("scft info %s" % name)
                rc2, out2 = run("scft link %s" % name)
                show_out("AKUN %s" % name, rc1 or rc2, out1 + "\n" + out2)
        elif ch == "6":
            if pick("  Kunci semua akun expired sekarang? [y/n]: ") == "y":
                rc, out = run("scft expire")
                show_out("EXPIRE", rc, out)


def service_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        rows = []
        for label, unit in UNITS:
            rc, out = run("systemctl is-active %s" % unit, 5)
            state = out.strip() or "unknown"
            col = GR if state == "active" else RD
            rows.append("%s %s" % (pad(label, 10), c(pad(state, 10), col)))
        print("\n".join(banner(w)))
        print("\n".join(box("LAYANAN", rows + [
            "",
            "%s  Restart semua layanan SCFT" % c("[1]", OR),
            "%s  Cek nginx -t" % c("[2]", OR),
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            rc, out = run("systemctl restart scft-xray scft-sshws scft-dropbear scft-udpgw scft-zivpn scft-udpcustom scft-dnstt nginx", 60)
            show_out("RESTART", rc, out or "semua layanan direstart")
        elif ch == "2":
            rc, out = run("nginx -t")
            show_out("NGINX -T", rc, out)


def backup_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        files = sorted(glob.glob(BACKUP_DIR + "/scft-*.tar.gz"))
        listing = ["%d. %s  (%s)" % (i + 1, os.path.basename(f), human(os.path.getsize(f)))
                   for i, f in enumerate(files[-8:])] or ["(belum ada backup)"]
        print("\n".join(banner(w)))
        print("\n".join(box("BACKUP & RESTORE", [
            "%s  Buat backup sekarang" % c("[1]", OR),
            "%s  Restore dari backup" % c("[2]", OR),
            "",
            c("Backup terakhir:", DM),
        ] + [c(x, DM) for x in listing] + [
            "",
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            os.makedirs(BACKUP_DIR, exist_ok=True)
            ts = time.strftime("%Y%m%d-%H%M%S")
            dest = "%s/scft-%s.tar.gz" % (BACKUP_DIR, ts)
            targets = " ".join(p for p in [
                "/etc/scft", "/usr/local/etc/scft", "/etc/nginx/conf.d/scft.conf",
                "/opt/scft/udp/config.json", "/etc/systemd/system/scft-dropbear.service",
                "/etc/systemd/system/scft-sshws.service", "/etc/systemd/system/scft-xray.service",
                "/etc/systemd/system/scft-udpgw.service", "/etc/systemd/system/scft-zivpn.service",
                "/etc/systemd/system/scft-udpcustom.service", "/etc/systemd/system/scft-dnstt.service",
                "/etc/systemd/system/scft-traffic.service", "/etc/systemd/system/scft-traffic.timer",
                "/usr/local/bin/scft", "/usr/local/sbin/menu", "/usr/local/lib/scft",
                "/etc/profile.d/scft-auto-menu.sh",
            ] if os.path.exists(p))
            rc, out = run("tar czf %s --exclude=/usr/local/lib/scft/bin %s" % (dest, targets), 120)
            show_out("BACKUP", rc, out or "tersimpan: %s (%s)" % (dest, human(os.path.getsize(dest))))
        elif ch == "2":
            if not files:
                continue
            n = ask("  Nomor backup (1-%d): " % len(files))
            try:
                f = files[-8:][int(n) - 1]
            except (ValueError, IndexError):
                continue
            if pick("  Restore %s ? [y/n]: " % os.path.basename(f)) != "y":
                continue
            rc, out = run("tar xzf %s -C / && systemctl daemon-reload && scft render" % f, 120)
            show_out("RESTORE", rc, out or "restore selesai")


def domain_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        db = load_db()
        dom = db.get("domain") or "-"
        nsdom, nspub, nsact = slowdns()
        print("\n".join(banner(w)))
        print("\n".join(box("DOMAIN & SLOWDNS", [
            "Domain : %s" % c(dom, OR),
            "NS     : %s  %s" % (c(nsdom or "-", OR),
                                 c("●AKTIF", GR) if nsact else c("●MATI", RD)),
            "Pubkey : %s" % c((nspub[:34] + "…") if len(nspub) > 34 else (nspub or "-"), DM),
            "",
            "%s  Ubah domain (Host/SNI)" % c("[1]", OR),
            "%s  Ubah NS domain SlowDNS" % c("[2]", OR),
            "%s  Aktifkan / restart SlowDNS (dnstt)" % c("[3]", OR),
            "%s  Matikan SlowDNS" % c("[4]", OR),
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            new = ask("  Domain baru (mis. sub.domain.com): ")
            if new:
                rc, out = run("scft set-domain %s" % new, 60)
                show_out("GANTI DOMAIN", rc, out or "domain diubah ke %s" % new)
        elif ch == "2":
            new = ask("  NS domain SlowDNS (mis. ns-syd.domain.com): ")
            if new:
                rc, out = run("scft dnstt --ns %s" % new, 60)
                show_out("NS DOMAIN", rc, out)
        elif ch == "3":
            if not nsdom:
                show_out("SLOWDNS", 1, "NS domain belum diset — pilih [2] dulu")
                continue
            rc, out = run("scft dnstt --ns %s" % nsdom, 60)
            show_out("SLOWDNS", rc, out)
        elif ch == "4":
            rc, out = run("scft dnstt --disable", 30)
            show_out("SLOWDNS", rc, out or "SlowDNS dimatikan")
        pick("  tekan enter...")


def monitor_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        _, who = run("who 2>/dev/null || true", 5)
        _, last = run("last -n 8 -w 2>/dev/null | head -9 || true", 5)
        _, locked = run("passwd -S -a 2>/dev/null | awk '$2==\"L\"{print $1}' | head -10", 5)
        _, failed = run("journalctl -u ssh --no-pager -n 200 2>/dev/null | grep -c 'Failed password' || true", 5)
        print("\n".join(banner(w)))
        print("\n".join(box("MONITOR USER", [
            c("Login aktif (who):", DM)] + ["  " + x for x in (who.strip().splitlines() or ["(tidak ada)"])] + [
            "",
            c("Riwayat login (last):", DM)] + ["  " + x for x in (last.strip().splitlines() or ["-"])[:5]] + [
            "",
            "Akun terkunci : %s" % (locked.strip() or "-"),
            "Gagal login   : %s" % failed.strip(),
            "",
            "%s  Refresh   %s  Kembali" % (c("[M]", MG), c("[0]", DM)),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return


def tools_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        print("\n".join(banner(w)))
        print("\n".join(box("TOOLS", [
            "%s  Info sistem lengkap" % c("[1]", OR),
            "%s  Cek port listening" % c("[2]", OR),
            "%s  Log xray terakhir" % c("[3]", OR),
            "%s  Tes config xray" % c("[4]", OR),
            "%s  Kunci akun expired (scft expire)" % c("[5]", OR),
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            _, out = run("uname -a; echo; cat /etc/os-release | head -3; echo; df -h /; echo; free -m; echo; nproc; echo; uptime", 10)
            show_out("INFO SISTEM", 0, out)
        elif ch == "2":
            _, out = run("ss -tulpn | head -30", 10)
            show_out("PORT LISTENING", 0, out)
        elif ch == "3":
            _, out = run("journalctl -u scft-xray --no-pager -n 25 2>/dev/null", 10)
            show_out("LOG XRAY", 0, out)
        elif ch == "4":
            rc, out = run("xray -test -config /usr/local/etc/scft/xray.json 2>&1 || /usr/local/lib/scft/bin/xray -test -config /usr/local/etc/scft/xray.json 2>&1", 20)
            show_out("TES XRAY", rc, out)
        elif ch == "5":
            if pick("  Jalankan scft expire? [y/n]: ") == "y":
                rc, out = run("scft expire")
                show_out("EXPIRE", rc, out or "selesai")


def power_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        rows = ["%s %s  %s" % (c("[%d]" % (i + 1), OR), pad(u, 20), c("aktif" if unit_active(u) else "mati",
                GR if unit_active(u) else RD)) for i, (_, u) in enumerate(UNITS)]
        print("\n".join(banner(w)))
        print("\n".join(box("SERVICE ON/OFF", rows + [
            "",
            "%s  Kembali" % c("[0]", DM),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        try:
            unit = UNITS[int(ch) - 1][1]
        except (ValueError, IndexError):
            continue
        act = pick("  Aksi [start/stop/restart/enable/disable]: ")
        if act in ("start", "stop", "restart", "enable", "disable"):
            rc, out = run("systemctl %s %s" % (act, unit), 30)
            show_out("SERVICE", rc, out or "%s %s ok" % (act, unit))


def bot_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        b = bot_cfg()
        tok = b.get("token") or ""
        admins = b.get("admins") or []
        user = b.get("username") or ""
        on = unit_active("scft-bot")
        lines = [
            "Status  : %s" % (c("●AKTIF", GR) if on else c("●MATI", RD)),
            "Bot     : %s" % (c("@" + user, OR) if user else
                              (c("@? (token tersimpan)", OR) if tok else c("belum di-bind", DM))),
            "Token   : %s" % (c(tok[:6] + "…" + tok[-4:], DM) if tok else "-"),
            "Admin   : %s" % (", ".join(str(a) for a in admins) or "-"),
            "",
            "%s  Bind / ganti bot (token @BotFather + admin chat id)" % c("[1]", OR),
            "%s  Tambah admin chat id" % c("[2]", OR),
            "%s  Start / restart bot" % c("[3]", OR),
            "%s  Stop bot" % c("[4]", OR),
            "%s  Lihat log bot" % c("[5]", OR),
            "%s  Unbind (hapus token & matikan)" % c("[6]", OR),
            "%s  Kembali" % c("[0]", DM),
        ]
        print("\n".join(banner(w)))
        print("\n".join(box("BOT TELEGRAM", lines, w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            try:
                new = getpass.getpass("  Token bot (disembunyikan): ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                continue
            if not new:
                show_out("BIND BOT", 1, "token kosong")
                continue
            adm = ask("  Admin chat id (boleh kosong): ")
            cmd = "scft bot --token %s" % shlex.quote(new)
            if adm:
                cmd += " --admin %s" % shlex.quote(adm)
            rc, out = run(cmd, 45)
            show_out("BIND BOT", rc, out)
        elif ch == "2":
            adm = ask("  Admin chat id baru: ")
            if adm:
                rc, out = run("scft bot --admin %s" % shlex.quote(adm), 45)
                show_out("TAMBAH ADMIN", rc, out)
        elif ch == "3":
            rc, out = run("systemctl restart scft-bot", 30)
            ok = unit_active("scft-bot")
            show_out("START BOT", rc if ok else 1,
                     out or ("scft-bot aktif" if ok else "scft-bot gagal start"))
        elif ch == "4":
            rc, out = run("systemctl stop scft-bot", 30)
            show_out("STOP BOT", rc, out or "scft-bot dihentikan")
        elif ch == "5":
            _, out = run("journalctl -u scft-bot -n 30 --no-pager 2>/dev/null", 10)
            show_out("LOG BOT", 0, out)
        elif ch == "6":
            if pick("  Hapus token & matikan bot? [y/n]: ") == "y":
                run("systemctl disable --now scft-bot >/dev/null 2>&1")
                try:
                    os.remove("/etc/scft/bot.json")
                except OSError:
                    pass
                show_out("UNBIND BOT", 0, "bot dihapus dan dimatikan")


def info_menu():
    while True:
        sys.stdout.write("\033[2J\033[H")
        w = max(46, min(shutil.get_terminal_size((80, 30)).columns - 1, 100))
        _, ss = run("ss -tulpn 2>/dev/null | awk 'NR>1{print $1,$5}' | sort -u", 8)
        listening = set()
        for line in ss.splitlines():
            parts = line.split()
            if len(parts) == 2:
                listening.add((parts[0].lower(), parts[1].rsplit(":", 1)[-1]))
        rows = []
        for port, proto, desc in PORTS:
            mark = c("OPEN", GR) if (proto, port) in listening else c("--", DM)
            rows.append("%s %s %-6s %s" % (mark, pad(port, 6), proto, desc))
        print("\n".join(banner(w)))
        nsdom, nspub, nsact = slowdns()
        print("\n".join(box("INFO & CEK PORT", rows + [
            "",
            "Domain  : %s" % (load_db().get("domain") or "-"),
            "NS Slow : %s %s" % (nsdom or "-", "(aktif)" if nsact else "(mati)"),
            "Pubkey  : %s" % (nspub or "-"),
            "%s  Refresh   %s  Kembali" % (c("[M]", MG), c("[0]", DM)),
        ], w)))
        ch = pick()
        if ch in ("0", "x", ""):
            return


def main():
    if os.geteuid() != 0:
        print("Menu ini harus dijalankan sebagai root.")
        return 1
    if not os.path.isfile("/usr/local/bin/scft"):
        print("SCFT belum terpasang.")
        return 1
    while True:
        dashboard()
        ch = pick("  » pilih [01-09/M/X]: ")
        if ch in ("x", "exit", "q"):
            print(c("\n  Sampai jumpa.\n", DM))
            return 0
        if ch in ("m", ""):
            continue
        try:
            num = int(ch)
        except ValueError:
            continue
        {"1": acct_menu, "2": service_menu, "3": backup_menu, "4": domain_menu,
         "5": monitor_menu, "6": tools_menu, "7": power_menu, "8": info_menu,
         "9": bot_menu}.get(ch, lambda: None)()


if __name__ == "__main__":
    sys.exit(main())