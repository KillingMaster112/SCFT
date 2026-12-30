#!/usr/bin/env python3
"""SC NEXUS - menu terminal SCFT.

Tampilan dasbor ala SC 1FORCR NEXUS: banner gradasi, bingkai sudut bulat,
bar pemakaian, layanan berstatus, menu 3 kolom dan tombol cepat M/X.
Semua data diambil lokal (/proc, df, systemctl, /etc/scft/accounts.json).
Tanpa lisensi, tanpa timer kedaluwarsa, tanpa panggilan ke server luar.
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

VERSION = "1.4"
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

NO_COLOR = bool(os.environ.get("NO_COLOR"))


def _fg(rgb):
    if NO_COLOR:
        return ""
    return "\x1b[38;2;%d;%d;%dm" % rgb


RESET = "" if NO_COLOR else "\033[0m"
BOLD = "" if NO_COLOR else "\033[1m"
CY = _fg((0, 229, 255))        # aksen
WH = _fg((236, 242, 255))      # nilai
GR = _fg((0, 230, 118))        # ok
OR = _fg((255, 196, 0))        # kuning
RD = _fg((255, 82, 82))        # gagal
DM = _fg((88, 100, 128))       # redup
MG = _fg((190, 110, 255))      # ungu
LB = _fg((128, 146, 178))      # label
INK = _fg((12, 14, 32))        # teks di atas gradasi
GRAD_STOPS = [(0, 229, 255), (41, 121, 255), (150, 70, 255), (255, 64, 170)]
_GRAD_CACHE = {}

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


def grad(i, w, bg=False):
    """Kode warna gradasi untuk kolom ke-i dari lebar w."""
    if NO_COLOR:
        return ""
    key = (i, w, bg)
    hit = _GRAD_CACHE.get(key)
    if hit is not None:
        return hit
    pos = i * 1000 // max(1, w - 1)
    nseg = len(GRAD_STOPS) - 1
    seg = min(nseg - 1, pos * nseg // 1000)
    f = (pos * nseg - seg * 1000) / 1000.0
    r0, g0, b0 = GRAD_STOPS[seg]
    r1, g1, b1 = GRAD_STOPS[seg + 1]
    r = int(r0 + (r1 - r0) * f)
    g = int(g0 + (g1 - g0) * f)
    b = int(b0 + (b1 - b0) * f)
    out = "\x1b[%d;2;%d;%d;%dm" % (48 if bg else 38, r, g, b)
    _GRAD_CACHE[key] = out
    return out


# ------------------------------------------------------------------ bingkai

def rule(kind, w, title="", align="left"):
    left, right = {"top": ("╭", "╮"), "sep": ("├", "┤"), "bot": ("╰", "╯")}[kind]
    inner = max(2, w - 2)
    chars = ["─"] * inner
    mark = [False] * inner
    if title:
        seg = "[ %s ]" % title
        if len(seg) <= inner - 3:
            start = 2 if align == "left" else max(0, (inner - len(seg)) // 2)
            for k, ch in enumerate(seg):
                chars[start + k] = ch
                mark[start + k] = True
    line = " " + grad(0, w) + left
    for i, ch in enumerate(chars):
        if mark[i]:
            line += grad(i + 1, w) + BOLD + ch + RESET
        else:
            line += grad(i + 1, w) + ch
    line += grad(w - 1, w) + right + RESET
    return line


def brow(content, w):
    inner = max(2, w - 4)
    return (" " + grad(0, w) + "│" + RESET + " " + pad(content, inner) + " " +
            grad(w - 1, w) + "│" + RESET)


def box(title, lines, w, border=None, tcol=None, content=None, center=False):
    out = [rule("top", w, title, "center" if center else "left")]
    for ln in lines:
        out.append(brow(ln, w))
    out.append(rule("bot", w))
    return out


def sep(title, w):
    return rule("sep", w, title)


def kv(label, value, color=None):
    """Baris 'LABEL › nilai' seperti dasbor vendor."""
    if color is None and not ANSI_RE.search(value):
        value = WH + value + RESET
    elif color:
        value = color + value + RESET
    return "%s%s%s %s›%s %s" % (LB, pad(label.upper(), 8), RESET, CY, RESET, value)


def bar(pct, length):
    if not isinstance(pct, (int, float)):
        pct = 0
    pct = max(0, min(100, int(pct)))
    fill = (pct * length + 50) // 100
    if pct > 0 and fill == 0:
        fill = 1
    out = ""
    for i in range(fill):
        pos = i * 1000 // max(1, length - 1)
        if pos < 500:
            r, g = pos * 255 // 500, 230
        else:
            r, g = 255, 230 - (pos - 500) * 170 // 500
        out += "%s█" % _fg((r, g, 90))
    out += DM + "░" * (length - fill) + RESET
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
    return pretty.replace(" GNU/Linux", "").replace(" LTS", "")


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


def net_totals():
    """(rx, tx) total semua antarmuka non-loopback, sama seperti traffic.py."""
    try:
        with open("/proc/net/dev") as f:
            rows = f.read().splitlines()[2:]
    except OSError:
        return 0, 0
    rx = tx = 0
    for row in rows:
        if ":" not in row:
            continue
        name, data = row.split(":", 1)
        name = name.strip()
        if name == "lo" or name.startswith(("veth", "docker", "br-", "tun", "tap")):
            continue
        p = data.split()
        rx += int(p[0])
        tx += int(p[8])
    return rx, tx


def _traffic_db():
    try:
        with open(TRAFFIC_DB) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def traffic_now():
    """(bulan_rx, bulan_tx, rx_total, tx_total) dalam byte."""
    rx, tx = net_totals()
    data = _traffic_db()
    months = data.get("months") or {}
    last = data.get("last") or {}
    cur = months.get(time.strftime("%Y-%m"), {"rx": 0, "tx": 0})
    rx_m, tx_m = cur.get("rx", 0), cur.get("tx", 0)
    if last:
        rx_m += max(0, rx - last.get("rx", rx))
        tx_m += max(0, tx - last.get("tx", tx))
    return rx_m, tx_m, rx, tx


def traffic_today():
    """(rx, tx) hari ini dalam byte."""
    rx, tx = net_totals()
    data = _traffic_db()
    days = data.get("days") or {}
    last = data.get("last") or {}
    day = time.strftime("%Y-%m-%d")
    cur = days.get(day, {"rx": 0, "tx": 0})
    drx = dtx = 0
    if last and time.strftime("%Y-%m-%d", time.localtime(last.get("ts", 0))) == day:
        drx = max(0, rx - last.get("rx", rx))
        dtx = max(0, tx - last.get("tx", tx))
    return cur.get("rx", 0) + drx, cur.get("tx", 0) + dtx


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

def banner(text, w):
    """Banner gradasi: baris ▄, teks di atas latar gradasi, baris ▀."""
    label = " %s " % text
    start = max(0, (w - len(label)) // 2)
    top = " " + "".join(grad(i, w) + "▄" for i in range(w)) + RESET
    mid = " " + "".join(
        grad(i, w, True) + INK + BOLD +
        (label[i - start] if start <= i < start + len(label) else " ")
        for i in range(w)) + RESET
    bot = " " + "".join(grad(i, w) + "▀" for i in range(w)) + RESET
    return [top, mid, bot]


def services_lines(width):
    items = []
    for label, unit in UNITS:
        on = unit_active(unit)
        items.append("%s %s" % (DM + label + RESET,
                                c("●ON", GR) if on else c("●OFF", RD)))
    out, line, lw = [], "", 0
    for it in items:
        l = vis(it) + 2
        if line and lw + l > width:
            out.append(line)
            line, lw = "", 0
        line += (("  " if line else "") + it)
        lw += l
    if line:
        out.append(line)
    return out or ["-"]


FULL_MENU = [
    ("01", "MENU AKUN"),
    ("02", "SERVICE MENU"),
    ("03", "BACKUP/RESTORE"),
    ("04", "CHANGE DOMAIN"),
    ("05", "MONITOR USER"),
    ("06", "TOOLS MENU"),
    ("07", "ON/OFF LAYANAN"),
    ("08", "INFO & CEK PORT"),
    ("09", "BOT TELEGRAM"),
]


def menu_lines(width):
    items = FULL_MENU + [("M", "MENU UTAMA"), ("X", "EXIT")]
    colw = 24 if width >= 66 else 21
    per = max(1, min(3, (width - 2) // colw))
    rows = (len(items) + per - 1) // per
    out = []
    for r in range(rows):
        cells = []
        for col in range(per):
            idx = col * rows + r
            if idx >= len(items):
                continue
            key, label = items[idx]
            kcol = OR if key == "M" else (RD if key == "X" else CY)
            cells.append("%s[%s%s%s%s]%s %s%s%s" % (
                DM, kcol + BOLD, key, RESET + DM, RESET, RESET, WH, label, RESET))
        line = ""
        for i, cell in enumerate(cells):
            line += cell if i == len(cells) - 1 else pad(cell, colw)
        out.append(line.rstrip())
    return out


def dashboard():
    size = shutil.get_terminal_size((90, 32))
    cols, rows = size.columns, size.lines
    w = max(40, min(cols - 1, 100))
    budget = max(10, rows - 1)

    cpu = cpu_pct()
    used_m, tot_m = mem_info()
    du, dtot = disk_info()
    db = load_db()
    dom = db.get("domain") or "-"
    geo = db.get("geo") or {}
    iface, _, _ = net_dev()
    rx_m, tx_m, _, _ = traffic_now()
    rx_d, tx_d = traffic_today()
    down, up = speed_mbps()
    _, users, aktif, expired = accounts()
    la = load_avg()
    pct = lambda a, b: int(round(100.0 * a / b)) if b else 0
    vc = os.cpu_count() or 1
    bar_len = 12
    ip = local_ip()
    nsdom, nspub, nsact = slowdns()
    buser, buact = bot_user()

    head = banner("S C   N E X U S   ·   S C F T", w)
    head.append(" " + pad("%s◆%s %s%s%s   %s◆%s %sv%s%s   %s◆%s %sLOCAL & FREE%s" % (
        MG, RESET, WH + BOLD, dom, RESET, MG, RESET, CY, VERSION, RESET,
        MG, RESET, GR, RESET), w - 1, "c"))

    srv = [
        kv("OS", os_name()),
        kv("KERNEL", os.uname().release[:40]),
        kv("CPU", "%s  %s%d%%%s" % (bar(cpu, bar_len), WH, int(cpu), RESET)),
        kv("RAM", "%s  %s%d%%%s %s%s/%s%s" % (
            bar(pct(used_m, tot_m), bar_len), WH, pct(used_m, tot_m), RESET,
            DM, human(used_m * 1024), human(tot_m * 1024), RESET)),
        kv("DISK", "%s  %s%d%%%s %s%s/%s%s" % (
            bar(pct(du, dtot), bar_len), WH, pct(du, dtot), RESET,
            DM, human(du), human(dtot), RESET)),
        kv("UPTIME", uptime_str()),
        kv("TIME", "%s %s  %sload %s %s%s" % (
            time.strftime("%H:%M"), time.strftime("%Z") or "WIB",
            DM, la[0], la[1], RESET)),
    ]
    net = [
        kv("IP", "%s  %s(%s)%s" % (ip, DM, iface, RESET)),
        kv("ISP", (geo.get("isp") or "-")[:38]),
        kv("CITY", geo.get("city") or "-"),
        kv("DOMAIN", dom),
        kv("NS", "%s  %s" % (nsdom or "-", c("●ON", GR) if nsact else c("●OFF", RD))),
        kv("BOT", "%s  %s" % (buser or "-", c("●ON", GR) if buact else c("●OFF", RD))),
    ]
    traf = [
        kv("TODAY", "%s↓%s  %s↑%s" % (GR, c(human(rx_d), WH), OR, c(human(tx_d), WH))),
        kv("MONTH", "%s↓%s  %s↑%s  %s%s%s" % (
            GR, c(human(rx_m), WH), OR, c(human(tx_m), WH), DM,
            time.strftime("%Y-%m"), RESET)),
        kv("SPEED", "%s↓ %.2f Mbit/s%s  %s↑ %.2f Mbit/s%s" % (GR, down, RESET, OR, up, RESET)),
    ]
    acc = [
        kv("AKUN", "%s%d aktif%s  %s%d expired%s  %stotal %d%s" % (
            GR, len(aktif), RESET, RD, expired, RESET, DM, len(users), RESET)),
    ]
    health = "GOOD"
    if any(not unit_active(u) for _, u in UNITS):
        health = "WARN"
    svc = ([sep("SERVICES", w)] + [brow(x, w) for x in services_lines(w - 4)] +
           [brow("%s  %sspec%s %d vCPU · %s%s" % (
               kv("HEALTH", "%s%s%s" % (GR if health == "GOOD" else OR, BOLD + health, RESET)),
               DM, RESET, vc, human(tot_m * 1024), RESET), w)])
    top = (box("SERVER", srv, w) + [sep("NETWORK", w)] + [brow(x, w) for x in net]
           + [sep("TRAFFIC", w)] + [brow(x, w) for x in traf])
    mid = svc + [sep("AKUN VPN", w)] + [brow(x, w) for x in acc]
    menu = box("MAIN MENU", menu_lines(w - 4), w, center=True)

    def emit(out):
        sys.stdout.write("\033[2J\033[H" + "\n".join(out[:budget]) + "\n")
        sys.stdout.flush()

    out = head + top + mid + [rule("bot", w)] + menu
    if len(out) <= budget:
        emit(out)
        return

    # layar pendek: ringkas panel status, menu tetap utuh
    panels = [("SERVER", srv), ("SERVICES", services_lines(w - 4)), ("AKUN VPN", acc)]
    while True:
        blocks = [box(t, l, w) for t, l in panels]
        out = head + [x for b in blocks for x in b] + menu
        if len(out) <= budget:
            emit(out)
            return
        if len(panels) > 1:
            panels.pop()
        elif len(panels[0][1]) > 2:
            panels[0] = (panels[0][0], panels[0][1][:-1])
        elif len(head) > 1:
            head = head[-1:]
        elif panels:
            panels.pop()
        else:
            emit(out)
            return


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
    w = max(48, min(shutil.get_terminal_size((90, 30)).columns - 1, 100))
    lines = [c(raw, color) for raw in body.splitlines()]
    print("\n".join(banner("S C   N E X U S   ·   S C F T", w)))
    print("\n".join(box(title, lines, w, center=True)))
    print()


def show_out(title, rc, out):
    body = out.strip() or "(tidak ada output)"
    show(title, body, GR if rc == 0 else RD)
    pause()


# ---------------------------------------------------------------- submenu

def pick(prompt="  » pilih: "):
    return ask(c(prompt, CY)).lower()


def opt(num, label, last=False):
    kcol = DM if last else CY
    return "%s[%s%02d%s]%s %s%s%s" % (DM, kcol, num, RESET + DM, RESET, WH, label, RESET)


def screen(title, lines):
    w = max(48, min(shutil.get_terminal_size((90, 30)).columns - 1, 100))
    sys.stdout.write("\033[2J\033[H")
    print("\n".join(banner("S C   N E X U S   ·   S C F T", w)))
    print("\n".join(box(title, lines, w, center=True)))
    print()
    return w


def acct_menu():
    while True:
        db, users, aktif, expired = accounts()
        screen("MENU AKUN", [
            kv("DOMAIN", db.get("domain") or "-"),
            kv("AKUN", "%s (aktif %d · expired %d)" % (len(users), len(aktif), expired)),
            "",
            opt(1, "Daftar akun"),
            opt(2, "Tambah akun"),
            opt(3, "Hapus akun"),
            opt(4, "Perpanjang akun"),
            opt(5, "Tautan / detail akun"),
            opt(6, "Expire akun (kunci kedaluwarsa)"),
            opt(0, "Kembali", True),
        ])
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
        rows = []
        for label, unit in UNITS:
            rc, out = run("systemctl is-active %s" % unit, 5)
            state = out.strip() or "unknown"
            rows.append(kv(label, c(state, GR if state == "active" else RD)))
        enc_on = load_db().get("vless_enc", True)
        rows.append(kv("VLESS ENC", c("●ON", GR) if enc_on else c("●OFF", RD)))
        screen("SERVICE MENU", rows + [
            "",
            opt(1, "Restart semua layanan SCFT"),
            opt(2, "Cek nginx -t"),
            opt(3, "VLESS enkripsi /vless-enc: %s -> %s" % ("ON" if enc_on else "OFF", "OFF" if enc_on else "ON")),
            opt(0, "Kembali", True),
        ])
        ch = pick()
        if ch in ("0", "x", ""):
            return
        if ch == "1":
            rc, out = run("systemctl restart scft-xray scft-sshws scft-dropbear scft-udpgw scft-zivpn scft-udpcustom scft-dnstt nginx", 60)
            show_out("RESTART", rc, out or "semua layanan direstart")
        elif ch == "2":
            rc, out = run("nginx -t")
            show_out("NGINX -T", rc, out)
        elif ch == "3":
            act = "off" if enc_on else "on"
            if pick("  %s VLESS enkripsi? [y/n]: " % act.upper()) == "y":
                rc, out = run("scft vlessenc %s" % act, 90)
                show_out("VLESS ENKRIPSI", rc, out)


def backup_menu():
    while True:
        files = sorted(glob.glob(BACKUP_DIR + "/scft-*.tar.gz"))
        listing = ["%s%d.%s %s %s(%s)%s" % (DM, i + 1, RESET, os.path.basename(f), DM,
                                            human(os.path.getsize(f)), RESET)
                   for i, f in enumerate(files[-8:])] or [c("(belum ada backup)", DM)]
        w = max(48, min(shutil.get_terminal_size((90, 30)).columns - 1, 100))
        screen("BACKUP/RESTORE", [
            opt(1, "Buat backup sekarang"),
            opt(2, "Restore dari backup"),
            sep("BACKUP TERAKHIR", w),
        ] + listing + [
            "",
            opt(0, "Kembali", True),
        ])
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
                "/etc/systemd/system/scft-dnstt.service.d",
                "/etc/systemd/system/scft-traffic.service", "/etc/systemd/system/scft-traffic.timer",
                "/usr/local/bin/scft", "/usr/local/sbin/menu", "/usr/local/lib/scft",
                "/etc/profile.d/scft-menu-hint.sh",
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
        db = load_db()
        dom = db.get("domain") or "-"
        nsdom, nspub, nsact = slowdns()
        screen("CHANGE DOMAIN", [
            kv("DOMAIN", dom),
            kv("NS", "%s  %s" % (nsdom or "-", c("●ON", GR) if nsact else c("●OFF", RD))),
            kv("PUBKEY", c((nspub[:34] + "…") if len(nspub) > 34 else (nspub or "-"), DM)),
            "",
            opt(1, "Ubah domain (Host/SNI)"),
            opt(2, "Ubah NS domain SlowDNS"),
            opt(3, "Aktifkan / restart SlowDNS (dnstt)"),
            opt(4, "Matikan SlowDNS"),
            opt(0, "Kembali", True),
        ])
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
                show_out("SLOWDNS", 1, "NS domain belum diset — pilih [02] dulu")
                continue
            rc, out = run("scft dnstt --ns %s" % nsdom, 60)
            show_out("SLOWDNS", rc, out)
        elif ch == "4":
            rc, out = run("scft dnstt --disable", 30)
            show_out("SLOWDNS", rc, out or "SlowDNS dimatikan")
        pick("  tekan enter...")


def monitor_menu():
    while True:
        _, who = run("who 2>/dev/null || true", 5)
        _, last = run("last -n 8 -w 2>/dev/null | head -9 || true", 5)
        _, locked = run("passwd -S -a 2>/dev/null | awk '$2==\"L\"{print $1}' | head -10", 5)
        _, failed = run("journalctl -u ssh --no-pager -n 200 2>/dev/null | grep -c 'Failed password' || true", 5)
        w = max(48, min(shutil.get_terminal_size((90, 30)).columns - 1, 100))
        screen("MONITOR USER", [sep("LOGIN AKTIF", w)] +
               ["  " + x for x in (who.strip().splitlines() or [c("(tidak ada)", DM)])] +
               [sep("RIWAYAT LOGIN", w)] +
               ["  " + x for x in (last.strip().splitlines() or ["-"])[:5]] + [
                   "",
                   kv("LOCKED", locked.strip() or "-"),
                   kv("FAILED", failed.strip()),
                   "",
                   "%s[M]%s Refresh   %s[0]%s Kembali" % (MG, RESET, DM, RESET),
               ])
        ch = pick()
        if ch in ("0", "x", ""):
            return


def tools_menu():
    while True:
        screen("TOOLS MENU", [
            opt(1, "Info sistem lengkap"),
            opt(2, "Cek port listening"),
            opt(3, "Log xray terakhir"),
            opt(4, "Tes config xray"),
            opt(5, "Kunci akun expired (scft expire)"),
            opt(0, "Kembali", True),
        ])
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
        rows = ["%s %s %s" % (c("[%02d]" % (i + 1), CY), pad(label, 16),
                              c("●ON", GR) if unit_active(u) else c("●OFF", RD))
                for i, (label, u) in enumerate(UNITS)]
        screen("ON/OFF LAYANAN", rows + [
            "",
            opt(0, "Kembali", True),
        ])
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
        b = bot_cfg()
        tok = b.get("token") or ""
        admins = b.get("admins") or []
        user = b.get("username") or ""
        on = unit_active("scft-bot")
        screen("BOT TELEGRAM", [
            kv("STATUS", c("●AKTIF", GR) if on else c("●MATI", RD)),
            kv("BOT", c("@" + user, OR) if user else
               (c("@? (token tersimpan)", OR) if tok else c("belum di-bind", DM))),
            kv("TOKEN", c(tok[:6] + "…" + tok[-4:], DM) if tok else "-"),
            kv("ADMIN", ", ".join(str(a) for a in admins) or "-"),
            "",
            opt(1, "Bind / ganti bot (token @BotFather + admin chat id)"),
            opt(2, "Tambah admin chat id"),
            opt(3, "Start / restart bot"),
            opt(4, "Stop bot"),
            opt(5, "Lihat log bot"),
            opt(6, "Unbind (hapus token & matikan)"),
            opt(0, "Kembali", True),
        ])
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
        _, ss = run("ss -tulpn 2>/dev/null | awk 'NR>1{print $1,$5}' | sort -u", 8)
        listening = set()
        for line in ss.splitlines():
            parts = line.split()
            if len(parts) == 2:
                listening.add((parts[0].lower(), parts[1].rsplit(":", 1)[-1]))
        rows = []
        for port, proto, desc in PORTS:
            opened = (proto, port) in listening
            rows.append("%s %s %s %s" % (c("●OPEN", GR) if opened else c("●--  ", DM),
                                         pad(port, 6), pad(proto, 4), desc))
        nsdom, nspub, nsact = slowdns()
        w = max(48, min(shutil.get_terminal_size((90, 30)).columns - 1, 100))
        screen("INFO & CEK PORT", rows + [
            sep("SLOWDNS", w),
            kv("DOMAIN", load_db().get("domain") or "-"),
            kv("NS", "%s %s" % (nsdom or "-", c("●ON", GR) if nsact else c("●OFF", RD))),
            kv("PUBKEY", nspub or "-"),
            "",
            "%s[M]%s Refresh   %s[0]%s Kembali" % (MG, RESET, DM, RESET),
        ])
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
        {1: acct_menu, 2: service_menu, 3: backup_menu, 4: domain_menu,
         5: monitor_menu, 6: tools_menu, 7: power_menu, 8: info_menu,
         9: bot_menu}.get(num, lambda: None)()


if __name__ == "__main__":
    sys.exit(main())
