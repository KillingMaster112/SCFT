#!/usr/bin/env python3
"""Bot Telegram SCFT (stdlib saja, long polling).

Konfigurasi di /etc/scft/bot.json:
  {"token": "...", "admins": ["12345"], "username": "namabot"}

Perintah:
  /start /help
  /trial [jam]        buat akun trial (default 1 jam)
  /add NAMA [HARI]    buat akun
  /list               daftar akun
  /info NAMA          kartu akun
  /link [NAMA]        kartu akun + link (alias /info; tanpa NAMA = akun terbaru)
  /renew NAMA [HARI]  perpanjang akun
  /del NAMA           hapus akun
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


def load_scft():
    loader = importlib.machinery.SourceFileLoader("scftmod", SCFT_BIN)
    spec = importlib.util.spec_from_loader("scftmod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


scft = load_scft()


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
    for part in texts:
        params = {"chat_id": chat_id, "text": part, "disable_web_page_preview": True}
        if html:
            params["parse_mode"] = "HTML"
        if keyboard:
            params["reply_markup"] = {"inline_keyboard": keyboard}
        try:
            api(token, "sendMessage", **params)
        except Exception as exc:  # noqa: BLE001
            log("send gagal: %s" % exc)


def chunk_html(text, limit=4000):
    """Pecah teks HTML di batas baris agar tag <code> tidak terpotong."""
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


MENU = [
    [{"text": "🎁 Trial 1 Jam", "callback_data": "trial"}],
    [{"text": "📋 Daftar Akun", "callback_data": "list"}, {"text": "❓ Bantuan", "callback_data": "help"}],
]


def help_text(admin):
    t = ("SCFT Bot — manajemen akun VPN.\n\n"
         "/trial [jam] — buat akun trial (default 1 jam)\n"
         "/add NAMA [HARI] — buat akun baru\n"
         "/list — daftar akun\n"
         "/info NAMA — kartu akun + link\n"
         "/renew NAMA [HARI] — perpanjang\n"
         "/del NAMA — hapus akun\n")
    if not admin:
        t += "\nPerintah manajemen hanya untuk admin."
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
        send(token, chat, "Bot siap. Anda didaftarkan sebagai admin (ID %s).\n\n%s"
             % (chat, help_text(True)), MENU)
        return
    if chat not in admins:
        if cmd == "/start":
            send(token, chat, "Akses ditolak. Minta admin menambahkan chat ID Anda: %s" % chat)
        else:
            send(token, chat, "Akses ditolak. Chat ID: %s" % chat)
        return

    try:
        if cmd in ("/start", "/menu"):
            send(token, chat, "SCFT Bot — silakan pilih menu.\n\n" + help_text(True), MENU)
        elif cmd == "/help":
            send(token, chat, help_text(True), MENU)
        elif cmd == "/trial":
            hours = int(args[0]) if args and args[0].isdigit() else 1
            name = trial_name(db)
            scft.create_user(db, name, hours=hours, plan="trial")
            send(token, chat, scft.card(db, name, html=True), html=True)
            log("trial dibuat: %s (%dj)" % (name, hours))
        elif cmd == "/add":
            if not args:
                send(token, chat, "Format: /add NAMA [HARI]")
                return
            name = args[0]
            days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
            scft.create_user(db, name, days=days)
            send(token, chat, scft.card(db, name, html=True), html=True)
            log("akun dibuat: %s (%dh)" % (name, days))
        elif cmd == "/list":
            users = db.get("users", {})
            if not users:
                send(token, chat, "Belum ada akun.")
                return
            rows = ["%-14s %-16s %-7s %s" % ("NAMA", "EXPIRY", "STATUS", "PASSWORD")]
            for n, u in sorted(users.items()):
                rows.append("%-14s %-16s %-7s %s" % (
                    n, scft.expires_dt(u).strftime("%Y-%m-%d %H:%M"),
                    "aktif" if scft.active(u, db) else "expired", u["password"]))
            send(token, chat, "\n".join(rows))
        elif cmd in ("/info", "/link"):
            name = args[0] if args else None
            if name is None and cmd == "/link" and db.get("users"):
                name = max(db["users"], key=lambda n: db["users"][n].get("created_at") or "")
            if not name or name not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: %s NAMA" % cmd)
                return
            send(token, chat, scft.card(db, name, html=True), html=True)
        elif cmd == "/renew":
            if not args or args[0] not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: /renew NAMA [HARI]")
                return
            days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
            scft.renew_user(db, args[0], days=days)
            send(token, chat, scft.card(db, args[0], html=True), html=True)
        elif cmd == "/del":
            if not args or args[0] not in db["users"]:
                send(token, chat, "Akun tidak ditemukan. Format: /del NAMA")
                return
            scft.delete_user(db, args[0])
            send(token, chat, "Akun %s dihapus." % args[0])
        else:
            send(token, chat, "Perintah tidak dikenal.\n\n" + help_text(True))
    except SystemExit as exc:
        send(token, chat, "Gagal: %s" % exc)
    except Exception as exc:  # noqa: BLE001
        log("error: %s\n%s" % (exc, traceback.format_exc()))
        send(token, chat, "Terjadi kesalahan: %s" % exc)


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
    if data == "trial":
        handle(token, cf, {"chat": {"id": chat}, "text": "/trial"})
    elif data == "list":
        handle(token, cf, {"chat": {"id": chat}, "text": "/list"})
    elif data == "help":
        send(token, chat, help_text(True), MENU)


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
