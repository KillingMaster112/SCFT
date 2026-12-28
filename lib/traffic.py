#!/usr/bin/env python3
"""Sampler trafik bulanan SCFT (lokal, tanpa jaringan)."""
import json
import os
import time

DB = "/var/lib/scft/traffic.json"


def totals():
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


def main():
    rx, tx = totals()
    data = {"months": {}, "last": None}
    try:
        with open(DB) as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    months = data.get("months", {})
    key = time.strftime("%Y-%m")
    cur = months.get(key, {"rx": 0, "tx": 0})
    last = data.get("last") or {}
    if last:
        cur["rx"] = cur.get("rx", 0) + max(0, rx - last.get("rx", rx))
        cur["tx"] = cur.get("tx", 0) + max(0, tx - last.get("tx", tx))
    months[key] = cur
    # simpan 12 bulan terakhir saja
    for k in sorted(months)[:-12]:
        months.pop(k, None)
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with open(DB, "w") as f:
        json.dump({"months": months, "last": {"rx": rx, "tx": tx, "ts": int(time.time())}}, f)
    os.chmod(DB, 0o600)


if __name__ == "__main__":
    main()
