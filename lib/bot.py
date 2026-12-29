#!/usr/bin/env python3
"""Bot Telegram SCFT (stdlib saja, long polling).

Konfigurasi di /etc/scft/bot.json:
  {"token": "...", "admins": ["12345"], "username": "namabot"}

Perintah:
  /start /menu /help
  /trial [jam]        buat akun trial (default 1 jam)
  /add NAMA [HARI]    buat akun
  /list               daftar akun
  /info NAMA          kartu akun
  /link [NAMA]        kartu akun + link (alias /info; tanpa NAMA = akun terbaru)
  /renew NAMA [HARI]  perpanjang akun
  /del NAMA           hapus akun
  /server             info server
"""
import importlib.machinery
import importlib.util
import json
import os
import random
import string
import sys
import time
import traceback
from urllib import request as urlreq

CF = "/etc/scft/bot.json"
SCFT_BIN = "/usr/local/bin/scft"
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]


def load_scft():
    loader = importlib.machinery.SourceFileLoader("scftmod", SCFT_BIN)
    spec = importlib.util.spec_from_loader("scftmod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


scft = load_scft()


def esc(v):
    return scft._hesc(str(v), quote=False)


def load_cfg():
    with open(CF) as f:
        return json.load(f)


def save_cfg(cf):
    with open(CF, "w") as f:
        json.dump(cf, f, indent=1)
    os.chmod(CF, 0o600)


def api(token, method, http_timeout=45, **params):
    data = json.dumps(params).encode()
    req = urlreq.Request("https://api.telegram.org/bot%s/%s" % (token, method),
                         data=data, headers={"Content-Type": "application/json"})
    with urlreq.urlopen(req, timeout=http_timeout) as r:
        return json.loads(r.read().decode())


def send(token, chat_id, text, keyboard=None, html=False):
    texts = chunk_html(text) if html else [text[:4000]]
    for i, part in enumerate(texts):
        params = {"chat_id": chat_id, "text": part, "disable_web_page_preview": True}
        if html:
            params["parse_mode"] = "HTML"
        if keyboard and i == len(texts) - 1:
            params["reply_markup"] = {"inline_keyboard": keyboard}
        try:
            api(token, "sendMessage", **params)
        except Exception as exc:  # noqa: BLE001
            log("send gagal: %s" % exc)


def chunk_html(text, limit=4000):
    """Pecah teks HTML di batas baris agar tag <code>/<blockquote> tidak terpotong."""
    if len(text) <= limit:
        return [text]
    parts, buf = [], []
    size = 0
    for line in text.split("\n"):
        add = len(line) + 1
        if buf and size + add > limit:
            parts.append("\n".join(buf))
            buf, size = [], 0
        buf.append(line)
        size += add
    if buf:
        parts.append("\n".join(buf))
    return parts


def log(msg):
    sys.stdout.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    sys.stdout.flush()


def btn(text, data, style=None):
    b = {"text": text, "callback_data": data}
    if style:
        b["style"] = style
    return b


MENU = [
    [btn("👤 Menu Akun", "acct", "primary"), btn("📋 Daftar Akun", "list", "primary")],
    [btn("🎁 Trial 1 Jam", "trial", "success"), btn("➕ Buat Akun", "add", "success")],
    [btn("🌐 Info Server", "server", "primary"), btn("❓ Bantuan", "help", "primary")],
]


def bar10(pct):
    """Bar 10 kotak; nilai di atas nol selalu dapat minimal satu kotak terisi."""
    pct = max(0, min(100, int(pct)))
    fill = int(pct * 10 / 100 + 0.5)
    if pct > 0 and fill == 0:
        fill = 1
    return "▰" * fill + "▱" * (10 - fill)


def greet():
    h = time.localtime().tm_hour
    if h < 4:
        return "Selamat dini hari"
    if h < 11:
        return "Selamat pagi"
    if h < 15:
        return "Selamat siang"
    if h < 18:
        return "Selamat sore"
    return "Selamat malam"


def stamp():
    t = time.localtime()
    return "%s, %d %s %d • %s WIB" % (HARI[t.tm_wday], t.tm_mday, BULAN[t.tm_mon - 1],
                                      t.tm_year, time.strftime("%H:%M"))


def sisa_bar(u):
    """(bar 10 kotak, teks sisa HTML) — sisa < 3 hari ditebalkan seperti bot asli."""
    end = scft.expires_dt(u)
    left = (end - scft.now()).total_seconds()
    pct = max(0, min(100, int(left / (30 * 86400) * 100)))
    days = int(left // 86400)
    if days >= 1:
        txt = "%d hari lagi" % days
    else:
        txt = "%d jam lagi" % max(1, int(-(-left // 3600)))
    if days < 3:
        txt = "<b>%s</b>" % txt
    return bar10(pct), txt


def server_label(db):
    geo = scft.ensure_geo(db)
    return geo.get("city") or "-"


def server_text(db):
    ns, pub = scft.slowdns(db)
    geo = scft.ensure_geo(db)
    lines = [
        "<b>◆ DOMAIN</b>",
        "Host › <code>%s</code>" % esc(db.get("domain") or "-"),
        "NS › <code>%s</code>" % esc(ns or "-"),
        "Bot › @%s" % esc(scft.bot_name(db)),
        "",
        "<b>◆ LOKASI</b>",
        "City › %s" % esc(geo.get("city") or "-"),
        "ISP › %s" % esc(geo.get("isp") or "-"),
    ]
    if ns and pub:
        lines += ["", "<b>◆ SLOWDNS</b>",
                  "NS › <code>%s</code>" % esc(ns),
                  "Pubkey › <code>%s</code>" % esc(pub),
                  "Tipe › 1FT5 (TXT)"]
    return "\n".join(lines)


def home_text(db, chat):
    users = db.get("users") or {}
    aktif = [(n, u) for n, u in users.items() if scft.active(u, db)]
    ns, _ = scft.slowdns(db)
    srv = server_label(db)
    parts = []
    parts.append("<b>◆ PROFIL</b>")
    parts.append("Status › <b>ADMIN</b>")
    parts.append("ID › <code>%s</code>" % esc(chat))
    parts.append("Bot › ●AKTIF")
    parts.append("")
    parts.append("<b>◆ AKUN VPN SAYA%s</b>" % (" · %d aktif" % len(aktif) if aktif else ""))
    if not aktif:
        parts.append("Belum ada akun aktif.")
    for n, u in aktif[:3]:
        bar, left = sisa_bar(u)
        parts.append("▸ VLESS %s · %s" % (esc(n), esc(srv)))
        parts.append("   %s %s" % (bar, left))
    if len(aktif) > 3:
        parts.append("+%d akun lain, lihat di Daftar Akun" % (len(aktif) - 3))
    parts.append("")
    parts.append("<b>◆ INFO SERVER</b>")
    parts.append("Domain › <code>%s</code>" % esc(db.get("domain") or "-"))
    parts.append("NS › <code>%s</code>" % esc(ns or "nonaktif"))
    parts.append("Bot › @%s" % esc(scft.bot_name(db)))
    body = "\n".join(parts)
    return ("<b>SC NEXUS</b>\n<i>%s, Admin</i>\n\n"
            "<blockquote>%s</blockquote>\n\n<i>%s</i>" % (greet(), body, stamp()))


def list_text(db):
    users = db.get("users") or {}
    if not users:
        return "<b>DAFTAR AKUN</b>\n\n<i>Belum ada akun.</i>"
    aktif = n_aktif = 0
    for n, u in users.items():
        if scft.active(u, db):
            n_aktif += 1
    aktif = n_aktif
    out = ["<b>DAFTAR AKUN</b>",
           "<i>total %d · aktif %d · expired %d</i>" % (len(users), aktif, len(users) - aktif)]
    for i, (n, u) in enumerate(sorted(users.items()), 1):
        if i > 20:
            out.append("\n<i>… dan %d akun lain (pakai /info NAMA)</i>" % (len(users) - 20))
            break
        end = scft.expires_dt(u)
        live = scft.active(u, db)
        if live:
            bar, left = sisa_bar(u)
        else:
            bar, left = bar10(0), "<b>kedaluwarsa</b>"
        out.append("<blockquote><b>%d. %s</b> · VLESS · %s\n"
                   "   %s %s\n"
                   "Exp › <code>%s</code></blockquote>" % (
                       i, esc(n), esc(server_label(db)), bar, left,
                       esc(end.strftime("%Y-%m-%d %H:%M"))))
    return "\n".join(out)


def help_text(admin):
    t = ("<b>SC NEXUS · SCFT</b>\n"
         "<blockquote><b>◆ PERINTAH</b>\n"
         "/trial [jam] — buat akun trial (default 1 jam)\n"
         "/add NAMA [HARI] — buat akun baru\n"
         "/list — daftar akun\n"
         "/info NAMA — kartu akun + link\n"
         "/link [NAMA] — link akun terbaru\n"
         "/renew NAMA [HARI] — perpanjang\n"
         "/del NAMA — hapus akun\n"
         "/server — info server</blockquote>")
    if not admin:
        t += "\n<i>Perintah manajemen hanya untuk admin.</i>"
    return t


def trial_name(db):
    for _ in range(50):
        n = "trial" + "".join(random.choice(string.digits) for _ in range(4))
        if n not in db["users"]:
            return n
    return "trial" + str(int(time.time()))[-6:]


def handle(token, cf, msg):
    chat = str(msg.get("chat", {}).get("id", ""))
    text = (msg.get("text") or "").strip()
    if not chat:
        return
    if not text.startswith("/"):
        if text.lower().split()[0:1] == ["link"]:
            send(token, chat, "Pakai /link NAMA (contoh: /link trial1234) atau /list untuk daftar akun.")
        return
    cmd = text.split()[0].split("@")[0].lower()
    args = text.split()[1:]
    admins = [str(a) for a in cf.get("admins", [])]
    db = scft.load()

    # bootstrap: admin pertama yang /start saat admins kosong
    if not admins and cmd in ("/start", "/help"):
        cf["admins"] = [chat]
        save_cfg(cf)
        admins = [chat]
        send(token, chat, "<b>Bot siap.</b> Anda didaftarkan sebagai admin (ID <code>%s</code>).\n\n%s"
             % (esc(chat), home_text(db, chat)), MENU, html=True)
        return
    if chat not in admins:
        if cmd == "/start":
            send(token, chat, "⛔ <b>Akses ditolak.</b>\n\nMinta admin menambahkan chat ID Anda:\n<code>%s</code>"
                 % esc(chat), html=True)
        else:
            send(token, chat, "⛔ <b>Akses ditolak.</b>\n<code>%s</code>" % esc(chat), html=True)
        return

    try:
        if cmd in ("/start", "/menu"):
            send(token, chat, home_text(db, chat), MENU, html=True)
        elif cmd == "/help":
            send(token, chat, help_text(True), MENU, html=True)
        elif cmd == "/server":
            send(token, chat, "<blockquote>%s</blockquote>\n\n<i>%s</i>" % (server_text(db), stamp()),
                 MENU, html=True)
        elif cmd == "/trial":
            hours = int(args[0]) if args and args[0].isdigit() else 1
            name = trial_name(db)
            scft.create_user(db, name, hours=hours, plan="trial")
            send(token, chat, scft.card(db, name, html=True), html=True)
            log("trial dibuat: %s (%dj)" % (name, hours))
        elif cmd == "/add":
            if not args:
                send(token, chat, "Format: <code>/add NAMA [HARI]</code>", html=True)
                return
            name = args[0]
            days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
            scft.create_user(db, name, days=days)
            send(token, chat, scft.card(db, name, html=True), html=True)
            log("akun dibuat: %s (%dh)" % (name, days))
        elif cmd == "/list":
            send(token, chat, list_text(db), html=True)
        elif cmd in ("/info", "/link"):
            name = args[0] if args else None
            if name is None and cmd == "/link" and db.get("users"):
                name = max(db["users"], key=lambda n: db["users"][n].get("created_at") or "")
            if not name or name not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: <code>%s NAMA</code>" % cmd, html=True)
                return
            send(token, chat, scft.card(db, name, html=True), html=True)
        elif cmd == "/renew":
            if not args or args[0] not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: <code>/renew NAMA [HARI]</code>", html=True)
                return
            days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
            scft.renew_user(db, args[0], days=days)
            send(token, chat, scft.card(db, args[0], html=True), html=True)
        elif cmd == "/del":
            if not args or args[0] not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: <code>/del NAMA</code>", html=True)
                return
            scft.delete_user(db, args[0])
            send(token, chat, "🗑 <b>Akun dihapus</b> › <code>%s</code>" % esc(args[0]), html=True)
        else:
            send(token, chat, "Perintah tidak dikenal.\n\n" + help_text(True), MENU, html=True)
    except SystemExit as exc:
        send(token, chat, "⚠️ Gagal: %s" % esc(exc), html=True)
    except Exception as exc:  # noqa: BLE001
        log("error: %s\n%s" % (exc, traceback.format_exc()))
        send(token, chat, "⚠️ Terjadi kesalahan: %s" % esc(exc), html=True)


def handle_cb(token, cf, cb):
    chat = str(cb.get("message", {}).get("chat", {}).get("id", ""))
    data = cb.get("data", "")
    admins = [str(a) for a in cf.get("admins", [])]
    try:
        api(token, "answerCallbackQuery", callback_query_id=cb.get("id", ""))
    except Exception:  # noqa: BLE001
        pass
    if chat not in admins:
        return
    db = scft.load()
    if data == "trial":
        handle(token, cf, {"chat": {"id": chat}, "text": "/trial"})
    elif data == "list":
        handle(token, cf, {"chat": {"id": chat}, "text": "/list"})
    elif data == "add":
        send(token, chat, "<b>BUAT AKUN</b>\n\n"
             "Ketik: <code>/add NAMA [HARI]</code>\nContoh: <code>/add budi 30</code>", html=True)
    elif data == "acct":
        send(token, chat, home_text(db, chat), MENU, html=True)
    elif data == "server":
        send(token, chat, "<blockquote>%s</blockquote>\n\n<i>%s</i>" % (server_text(db), stamp()),
             MENU, html=True)
    elif data == "help":
        send(token, chat, help_text(True), MENU, html=True)


def main():
    cf = load_cfg()
    token = cf.get("token", "")
    if not token:
        log("token belum diset di %s" % CF)
        sys.exit(1)
    me = {}
    for _ in range(3):
        try:
            me = api(token, "getMe", http_timeout=15).get("result", {})
            break
        except Exception as exc:  # noqa: BLE001
            log("getMe gagal: %s" % exc)
            time.sleep(3)
    if me.get("username") and cf.get("username") != me["username"]:
        cf["username"] = me["username"]
        save_cfg(cf)
    log("bot mulai sebagai @%s" % me.get("username", "?"))
    offset = 0
    while True:
        try:
            cf = load_cfg()
            res = api(token, "getUpdates", http_timeout=45, offset=offset, limit=20, timeout=25,
                      allowed_updates=["message", "callback_query"])
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                try:
                    if "message" in upd:
                        handle(token, cf, upd["message"])
                    elif "callback_query" in upd:
                        handle_cb(token, cf, upd["callback_query"])
                except Exception as exc:  # noqa: BLE001
                    log("update error: %s" % exc)
        except Exception as exc:  # noqa: BLE001
            log("poll error: %s" % exc)
            time.sleep(3)


if __name__ == "__main__":
    main()
