#!/usr/bin/env python3
"""Sampler trafik lokal SCFT (bulanan + harian, tanpa jaringan)."""
import json
import os
import time

DB = "/var/lib/scft/traffic.json"
KEEP_DAYS = 14
KEEP_MONTHS = 12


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
    data = {"months": {}, "days": {}, "last": None}
    try:
        with open(DB) as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    months = data.get("months") or {}
    days = data.get("days") or {}
    last = data.get("last") or {}
    drx = dtx = 0
    if last:
        drx = max(0, rx - last.get("rx", rx))
        dtx = max(0, tx - last.get("tx", tx))
    mkey = time.strftime("%Y-%m")
    mcur = months.get(mkey, {"rx": 0, "tx": 0})
    mcur["rx"] = mcur.get("rx", 0) + drx
    mcur["tx"] = mcur.get("tx", 0) + dtx
    months[mkey] = mcur
    dkey = time.strftime("%Y-%m-%d")
    dcur = days.get(dkey, {"rx": 0, "tx": 0})
    dcur["rx"] = dcur.get("rx", 0) + drx
    dcur["tx"] = dcur.get("tx", 0) + dtx
    days[dkey] = dcur
    for k in sorted(months)[:-KEEP_MONTHS]:
        months.pop(k, None)
    for k in sorted(days)[:-KEEP_DAYS]:
        days.pop(k, None)
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    tmp = DB + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"months": months, "days": days,
                   "last": {"rx": rx, "tx": tx, "ts": int(time.time())}}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, DB)


if __name__ == "__main__":
    main()
