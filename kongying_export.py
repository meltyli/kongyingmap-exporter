#!/usr/bin/env python3
"""Export Kong Ying Tavern map progress to a file Teyvat GPS can import.

Teyvat GPS stores progress as HoYoLAB point ids. Kong Ying uses its own ids,
so each marked Kong Ying marker is placed on the HoYoLAB map by coordinates
and paired with the nearest HoYoLAB point of the same kind.

The output is a HoYoLAB-style response, so it goes in Teyvat GPS's
Transfer -> HoYoLAB import box.  Standard library only.
"""
import argparse
import collections
import glob
import json
import math
import os
import statistics
import sys
import urllib.request

CDN = "https://cdn.teyvatgps.com"

# Kong Ying area code -> (Teyvat GPS map, scale, offset x, offset y).
# hoyo = scale * kongying + offset, fitted on teleport waypoints.
# shortcut: fixed fit, re-fit if a region's match rate drops after a map update.
SUBMAPS = {
    "A:DQ:YUANXIAGONG": ("enkanomiya", 0.25, 891.8, 1573.8),
    "A:LY:CENGYAN_UG": ("chasm", 0.25, 1405.2, 2089.1),
    "A:FD:ANCIENT_SEA": ("bygone", 0.5, 2801.2, 4253.8),
    "A:NT:NATA4": ("sacredMountain", 0.5, 1782.9, 3150.3),
    "A:NDKL:SY": ("frostMoon", 0.5742, 2171.4, 5058.9),
    "A:MD:SHENDIAN": ("templeOfSpace", 0.4814, 1850.0, 3028.4),
}
TEYVAT = ("teyvat", 0.75, 23064.0, 19356.0)
# Event maps Teyvat GPS does not have.
UNSUPPORTED = ("A:APPLE", "A:VELURIYAM", "A:SIMULANKA", "A:DQ:SANJIE")

RADIUS = 10.0  # max pairing distance, HoYoLAB map units; ~1.5% false pairs, more past this


def default_dir():
    pattern = os.path.expanduser(
        "~/Games/*/drive_c/users/*/AppData/LocalLow/空荧酒馆/Map/Resources")
    hits = glob.glob(pattern) + glob.glob(os.path.expandvars(
        r"%USERPROFILE%\AppData\LocalLow\空荧酒馆\Map\Resources"))
    return max(hits, key=os.path.getmtime) if hits else None


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fetch(path):
    # The CDN rejects urllib's default User-Agent.
    req = urllib.request.Request(CDN + path, headers={"User-Agent": "kongyingmap-exporter"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def load_kongying(res):
    poi = os.path.join(res, "POI_JSON_API")
    items = {i["id"]: i for i in load_json(os.path.join(poi, "item.json"))}
    areas = {a["id"]: a["code"] for a in load_json(os.path.join(poi, "area.json"))}
    markers = {}
    for f in glob.glob(os.path.join(poi, "[0-9]*.json")):
        for m in load_json(f):
            if "position" in m:
                markers[m["id"]] = m
    saved = set()
    for name in ("item_selected.json", "item_selected_web.json"):
        p = os.path.join(res, name)
        if os.path.exists(p):
            saved.update(load_json(p))
    return items, areas, markers, saved


def place(marker, items, areas):
    """Return (map, x, y, item ids, area code) on the HoYoLAB map, or None."""
    ids = [i["itemId"] for i in marker["itemList"] if i["itemId"] in items]
    if not ids:
        return None
    code = areas.get(items[ids[0]]["areaId"], "")
    if code.startswith(UNSUPPORTED):
        return None
    mp, s, ox, oy = SUBMAPS.get(code, TEYVAT)
    x, y = map(float, marker["position"].split(","))
    return mp, s * x + ox, s * y + oy, ids, code


def load_hoyo():
    points = {}  # id -> (map, x, y, label)
    groups = fetch("/data/markerGroups.json?v=4")
    for mp, src in {(g["mapId"], g["source"]) for g in groups if g.get("source")}:
        for p in fetch(src + "?v=5")["point_list"]:
            points[p["id"]] = (mp, p["x"], p["y"], p["label_id"])
    return points


def match(placed, hoyo):
    """placed: kongying id -> place() result. Returns kongying id -> hoyo id."""
    cell = 20.0  # grid cell, >= any search radius
    grid = collections.defaultdict(list)
    for hid, (mp, x, y, _) in hoyo.items():
        grid[mp, int(x // cell), int(y // cell)].append(hid)

    def near(mp, x, y, r=RADIUS):
        gx, gy = int(x // cell), int(y // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for hid in grid.get((mp, gx + dx, gy + dy), ()):
                    d = math.hypot(hoyo[hid][1] - x, hoyo[hid][2] - y)
                    if d <= r:
                        yield d, hid

    # Each Kong Ying area sits a few units off the fixed fit: shift each one
    # by the median offset to its nearest neighbours, coarse then fine.
    for r in (20, 10, 5):
        shifts = collections.defaultdict(lambda: ([], []))
        for mp, x, y, _, code in placed.values():
            best = min(near(mp, x, y, r), default=None)
            if best:
                shifts[code][0].append(hoyo[best[1]][1] - x)
                shifts[code][1].append(hoyo[best[1]][2] - y)
        fix = {c: (statistics.median(a), statistics.median(b)) for c, (a, b) in shifts.items()}
        placed = {k: (mp, x + fix.get(c, (0, 0))[0], y + fix.get(c, (0, 0))[1], its, c)
                  for k, (mp, x, y, its, c) in placed.items()}

    # Learn which HoYoLAB labels each Kong Ying item corresponds to,
    # from the nearest neighbour of every marker of that item.
    votes = collections.defaultdict(collections.Counter)
    for mp, x, y, its, _ in placed.values():
        best = min(near(mp, x, y), default=None)
        if best:
            for it in its:
                votes[it][hoyo[best[1]][3]] += 1
    labels = {it: {lab for lab, n in c.items() if n >= 2 and n >= 0.2 * c.total()}
              for it, c in votes.items()}

    # Greedy one-to-one pairing, closest first, among same-kind points.
    pairs = []
    for kid, (mp, x, y, its, _) in placed.items():
        ok = set().union(*(labels.get(it, ()) for it in its))
        pairs += [(d, kid, hid) for d, hid in near(mp, x, y) if hoyo[hid][3] in ok]
    pairs.sort()
    out, used = {}, set()
    for _, kid, hid in pairs:
        if kid not in out and hid not in used:
            out[kid] = hid
            used.add(hid)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default=default_dir(),
                    help="Kong Ying Map Resources folder (auto-detected)")
    ap.add_argument("--out", default="teyvatgps-import.json")
    a = ap.parse_args()
    if not a.dir or not os.path.isdir(a.dir):
        sys.exit("Kong Ying Map data not found; pass --dir .../LocalLow/空荧酒馆/Map/Resources")

    items, areas, markers, saved = load_kongying(a.dir)
    if not saved:
        sys.exit("No marked items found in " + a.dir)
    placed = {k: p for k, m in markers.items() if (p := place(m, items, areas))}
    print(f"Kong Ying: {len(saved)} marked, {len(markers)} markers known", file=sys.stderr)
    hoyo = load_hoyo()
    print(f"Teyvat GPS: {len(hoyo)} points", file=sys.stderr)

    table = match(placed, hoyo)
    ids = sorted({table[k] for k in saved if k in table})

    missing = collections.Counter()
    for k in saved:
        if k not in table:
            m = markers.get(k)
            why = "unknown id" if not m else "no Teyvat GPS map" if k not in placed else "no matching point"
            missing[why] += 1
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"data": {"list": [{"point_id": i} for i in ids]}}, f)
    print(f"Wrote {len(ids)} points to {a.out}", file=sys.stderr)
    for why, n in missing.most_common():
        print(f"  skipped {n}: {why}", file=sys.stderr)


if __name__ == "__main__":
    main()
