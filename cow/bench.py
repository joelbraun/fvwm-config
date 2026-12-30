"""Run once per login. JSONL journals are append-only and remain after rejection."""
import argparse
import datetime
import fcntl
import json
import math
import os
from pathlib import Path
from statistics import median
import sys
import time


def sample(root=Path("/sys/class")):
    packs = {}
    for path in sorted((root / "power_supply").iterdir()):
        def read(name):
            item = path / name
            return item.read_text().strip() if item.exists() else ""
        if read("type") == "Battery" and read("scope") != "Device" and read("present") != "0":
            packs[path.name] = (read("status"), int(read("energy_now")))
        elif read("online") == "1":
            raise ValueError("external power online")
    if (not any(state == "Discharging" for state, _ in packs.values()) or
            any(state not in ("Discharging", "Not charging", "Full") or energy <= 0
                for state, energy in packs.values())):
        raise ValueError("need discharging packs with energy_now")
    raw = [int(p.read_text()) for p in sorted((root / "backlight").glob("*/brightness"))]
    if not raw or not all(raw):
        raise ValueError("no lit backlight")
    return dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                seconds=time.clock_gettime(time.CLOCK_BOOTTIME), awake=time.monotonic(), raw=raw,
                packs=list(packs), Wh=sum(e for _, e in packs.values()) / 1e6)


def watts(rows):
    elapsed = rows[-1]["seconds"] - rows[0]["seconds"]
    if not 1798 <= elapsed <= 1802 or len(rows) != 61:
        raise ValueError("incomplete run")
    drops = []
    for a, b in zip(rows, rows[1:]):
        if not 28 <= b["seconds"]-a["seconds"] <= 32 or a["packs"] != b["packs"] or a["raw"] != b["raw"]:
            raise ValueError("interruption, battery or brightness change")
        if abs((b["seconds"]-a["seconds"])-(b["awake"]-a["awake"])) > .5:
            raise ValueError("suspend during sample")
        drops.append(round((a["Wh"] - b["Wh"])*1e6))
    quantum = math.gcd(*drops)
    if min(drops) < 0 or sum(d > 0 for d in drops) < 10 or sum(drops) <= 0 or sum(drops) < 50 * quantum:
        raise ValueError("charging or insufficient resolution")
    return (rows[0]["Wh"] - rows[-1]["Wh"]) * 3600 / elapsed


def run(args):
    if os.getenv("OCTANT_TEST") or os.getenv("XDG_SESSION_TYPE") != "wayland":
        sys.exit("Use a physical Wayland login")
    if os.getenv("OCTANT_RUN"):
        guard = open(Path(os.environ["OCTANT_RUN"]) / "bench-idle", "a")
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = "cow"
    elif "GNOME" in os.getenv("XDG_CURRENT_DESKTOP", ""):
        session = "gnome"
        if not args.inhibited:
            os.execvp("gnome-session-inhibit", ["gnome-session-inhibit", "--inhibit=idle", "--reason=Battery comparison",
                      sys.executable, *sys.argv, "--inhibited"])
    else:
        sys.exit("Unknown desktop")
    sample()
    file = args.folder / f"{args.work}-{args.pair}-{session}.jsonl"
    with file.open("x", buffering=1) as log:
        def record(data):
            print(json.dumps(data), file=log)
        record(dict(session=session, work=args.work, pair=args.pair, conditions=args.conditions))
        start = time.clock_gettime(time.CLOCK_BOOTTIME)
        rows = []
        for i in range(-10, 61):
            time.sleep(max(0, start+300+i*30-time.clock_gettime(time.CLOCK_BOOTTIME)))
            row = sample()
            record(dict(index=i, **row))
            if i >= 0:
                rows.append(row)
        result = watts(rows)
        record(dict(watts=result))
        print(f"{result:.3f} W")


def report(folder):
    pairs = {}
    for path in sorted(folder.glob("*.jsonl")):
        data = [json.loads(line) for line in path.read_text().splitlines()]
        if not data or "watts" not in data[-1]:
            print("Rejected", path.name)
            continue
        header = data[0]
        rows = [r for r in data[1:-1] if r["index"] >= 0]
        value = watts(rows)
        print(path.name, round(value, 3), "W")
        key = (header["work"], header["conditions"], tuple(rows[0]["raw"]))
        pair = pairs.setdefault(key, {}).setdefault(header["pair"], {})
        if header["session"] in pair:
            raise ValueError("duplicate run")
        pair[header["session"]] = (value, rows[0]["utc"])
    for key, group in pairs.items():
        runs = [pair for _, pair in sorted(group.items()) if set(pair) == {"cow", "gnome"}]
        order = [r["cow"][1] < r["gnome"][1] for r in runs]
        if len(runs) < 3 or any(a == b for a,b in zip(order,order[1:])):
            print(key, "need three or more alternating pairs")
            continue
        values = {}
        for session in ("gnome", "cow"):
            numbers = [p[session][0] for p in runs]
            values[session] = median(numbers)
            print(key, session, "median %.3f W, range %.3f to %.3f W" %
                  (median(numbers), min(numbers), max(numbers)))
        deltas = [100*(r["cow"][0]/r["gnome"][0]-1) for r in runs]
        print("Relative to GNOME %+.2f%%" % (100*(values["cow"]/values["gnome"]-1)),
              "inconclusive" if max(deltas)-min(deltas)>5 or min(deltas)<=5<max(deltas) else
              "within target" if max(deltas)<=5 else "above target")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("work", choices=["static","scroll","report"])
    parser.add_argument("--pair", type=int)
    parser.add_argument("--conditions", help="matched machine and settings group, no serials")
    parser.add_argument("--inhibited", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.work == "report":
        report(args.folder)
    elif not args.pair or not args.conditions:
        parser.error("specify --pair and --conditions")
    else:
        args.folder.mkdir(exist_ok=True, parents=True)
        try:
            run(args)
        except (OSError, ValueError) as error:
            sys.exit(f"Rejected: {error}")
