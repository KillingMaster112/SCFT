#!/usr/bin/env python3
"""SCFT ssh-ws: WebSocket -> TCP mux (stdlib only).

Melayani handshake WebSocket lalu menyalurkan aliran biner ke TCP tujuan
(dropbear). Dipakai di belakang nginx (wss/ws) atau langsung.

Pemakaian:
  sshws.py --listen 127.0.0.1:2082 --listen 0.0.0.0:8880 --target 127.0.0.1:109
"""
import argparse
import base64
import hashlib
import socket
import struct
import sys
import threading

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
LOG = []


def log(msg):
    LOG.append(msg)
    print("sshws: " + msg, flush=True)


class Buffered:
    """Socket + buffer baca kecil supaya sisa byte setelah header tidak hilang."""

    def __init__(self, sock, initial=b""):
        self.sock = sock
        self.buf = bytearray(initial)

    def read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                return None
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def read_some(self, n):
        if self.buf:
            out = bytes(self.buf[:n])
            del self.buf[:n]
            return out
        return self.sock.recv(n)


def recv_until(sock, sep, limit=65536):
    buf = b""
    while sep not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            return None, b""
        buf += chunk
        if len(buf) > limit:
            return None, b""
    head, rest = buf.split(sep, 1)
    return head, rest


def handshake_response(head):
    headers = {}
    for line in head.decode("latin1").split("\r\n")[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    key = headers.get("sec-websocket-key")
    if not key or headers.get("upgrade", "").lower() != "websocket":
        return None
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    return (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        "Sec-WebSocket-Accept: " + accept + "\r\n\r\n"
    ).encode()


def frame(opcode, payload=b""):
    n = len(payload)
    head = bytearray([0x80 | opcode])
    if n < 126:
        head.append(n)
    elif n < 65536:
        head.append(126)
        head += struct.pack("!H", n)
    else:
        head.append(127)
        head += struct.pack("!Q", n)
    return bytes(head) + payload


def read_frame(br):
    hdr = br.read(2)
    if hdr is None:
        return None
    b0, b1 = hdr[0], hdr[1]
    opcode = b0 & 0x0F
    masked = b1 & 0x80
    ln = b1 & 0x7F
    if ln == 126:
        ext = br.read(2)
        if ext is None:
            return None
        ln = struct.unpack("!H", ext)[0]
    elif ln == 127:
        ext = br.read(8)
        if ext is None:
            return None
        ln = struct.unpack("!Q", ext)[0]
    if ln > 8 * 1024 * 1024:
        return None
    mask = br.read(4) if masked else None
    data = br.read(ln) if ln else b""
    if data is None:
        return None
    if mask:
        data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
    return opcode, data


def pump_client(br, upstream, client):
    try:
        while True:
            fr = read_frame(br)
            if fr is None:
                break
            opcode, data = fr
            if opcode in (0x1, 0x2, 0x0):
                if data:
                    upstream.sendall(data)
            elif opcode == 0x8:
                try:
                    upstream.close()
                except OSError:
                    pass
                break
            elif opcode == 0x9:
                client.sendall(frame(0xA, data))
    except OSError:
        pass
    finally:
        for s in (upstream,):
            try:
                s.shutdown(socket.SHUT_WR) if False else None
            except OSError:
                pass


def pump_upstream(upstream, client, stop):
    try:
        while not stop.is_set():
            data = upstream.recv(16384)
            if not data:
                break
            client.sendall(frame(0x2, data))
    except OSError:
        pass
    finally:
        stop.set()
        try:
            client.sendall(frame(0x8))
        except OSError:
            pass
        try:
            client.close()
        except OSError:
            pass


def handle(client, target):
    client.settimeout(30)
    try:
        head, rest = recv_until(client, b"\r\n\r\n")
        if head is None:
            client.close()
            return
        resp = handshake_response(head)
        if resp is None:
            first = head.split(b"\r\n")[0][:120]
            client.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 9\r\n\r\nSCFT OK\n")
            client.close()
            log("http %s" % first.decode("latin1", "replace"))
            return
        client.sendall(resp)
        client.settimeout(None)
        upstream = socket.create_connection(target, timeout=10)
        upstream.settimeout(None)
        stop = threading.Event()
        t = threading.Thread(target=pump_upstream, args=(upstream, client, stop), daemon=True)
        t.start()
        pump_client(Buffered(client, rest), upstream, client)
        stop.set()
        try:
            upstream.close()
        except OSError:
            pass
    except OSError:
        try:
            client.close()
        except OSError:
            pass


def serve(host, port, target, ready):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(128)
    log("listen %s:%d -> %s:%d" % (host, port, target[0], target[1]))
    ready.set()
    while True:
        try:
            conn, _ = srv.accept()
        except OSError:
            continue
        threading.Thread(target=handle, args=(conn, target), daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", action="append", required=True, help="host:port (boleh berulang)")
    ap.add_argument("--target", required=True, help="host:port dropbear")
    args = ap.parse_args()
    th, tp = args.target.rsplit(":", 1)
    target = (th, int(tp))
    import threading as _t

    ready = _t.Event()
    first = True
    for lst in args.listen:
        h, p = lst.rsplit(":", 1)
        if first:
            first = False
            t = threading.Thread(target=serve, args=(h, int(p), target, ready), daemon=True)
            t.start()
            ready.wait(5)
        else:
            threading.Thread(target=serve, args=(h, int(p), target, _t.Event()), daemon=True).start()
    try:
        while True:
            _t.Event().wait(3600)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
