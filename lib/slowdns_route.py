#!/usr/bin/env python3
"""Demux stream SlowDNS (dnstt) -> SSH atau VLESS WS.

dnstt hanya bisa meneruskan ke satu port TCP. Supaya satu NS domain melayani
dua-duanya, stream dari dnstt masuk ke router ini dulu:
  - diawali "SSH-"      -> dropbear 127.0.0.1:143  (link ssh://...?slowdns=)
  - selain itu (HTTP/ws)-> nginx 127.0.0.1:80     (link vless://...&slowdns=)
Client yang menunggu banner server (tanpa kirim apa-apa) dianggap SSH.
"""
import asyncio

LISTEN = ("127.0.0.1", 11433)
SSH = ("127.0.0.1", 143)
WEB = ("127.0.0.1", 80)
PEEK_TIMEOUT = 3.0


async def pipe(reader, writer):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(cr, cw):
    first = b""
    try:
        first = await asyncio.wait_for(cr.read(256), PEEK_TIMEOUT)
    except asyncio.TimeoutError:
        first = b""
    except Exception:
        cw.close()
        return
    if first is None:
        first = b""
    target = SSH if (not first or first.startswith(b"SSH-")) else WEB
    try:
        tr, tw = await asyncio.open_connection(*target)
    except Exception:
        cw.close()
        return
    if first:
        tw.write(first)
        await tw.drain()
    await asyncio.gather(pipe(cr, tw), pipe(tr, cw))


async def main():
    srv = await asyncio.start_server(handle, *LISTEN)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
