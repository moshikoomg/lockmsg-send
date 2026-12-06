"""Fetch every building outline in Eilat from OpenStreetMap once, into one compact file
(data/eilat-buildings.json), so the flyer map never has to scan the city again for each user."""
import json, sys, time, urllib.request, urllib.parse

BBOX = (29.490, 34.880, 29.600, 34.995)  # south, west, north, east — Eilat
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
Q = '[out:json][timeout:180];(way["building"](%s);relation["building"](%s);way["highway"]["name"](%s););out geom tags;'

def fetch():
    b = ",".join(str(x) for x in BBOX)
    data = urllib.parse.urlencode({"data": Q % (b, b, b)}).encode()
    for attempt in range(6):
        url = SERVERS[attempt % len(SERVERS)]
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "lockmsg-flyers/1.0 (github.com/moshikoomg)"})
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.load(r)
        except Exception as e:
            print("fail", url, e, file=sys.stderr); time.sleep(20)
    sys.exit(1)

def main():
    j = fetch()
    streets, sidx, out = [], {}, []
    # named streets, for "which street is this building on" when the building itself has no address
    import math
    K = 111320 * math.cos(math.radians(29.55)); segs = {}
    def gk(la, lo): return (int(la * 1000), int(lo * 1000))
    for el in j.get("elements", []):
        t = el.get("tags", {})
        if "highway" in t and t.get("name") and el.get("geometry"):
            nm = t.get("name:he") or t["name"]; g = el["geometry"]
            for a, c in zip(g, g[1:]):
                seg = (a["lat"], a["lon"], c["lat"], c["lon"], nm)
                for la in range(int(min(a["lat"], c["lat"]) * 1000) - 1, int(max(a["lat"], c["lat"]) * 1000) + 2):
                    for lo in range(int(min(a["lon"], c["lon"]) * 1000) - 1, int(max(a["lon"], c["lon"]) * 1000) + 2):
                        segs.setdefault((la, lo), []).append(seg)
    def nearest_street(la, lo):
        best, bd = "", 70.0  # meters
        for s in segs.get(gk(la, lo), []):
            ax, ay = (s[1] - lo) * K, (s[0] - la) * 110540; bx, by = (s[3] - lo) * K, (s[2] - la) * 110540
            dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy or 1
            t_ = max(0, min(1, -(ax * dx + ay * dy) / L)); cx, cy = ax + t_ * dx, ay + t_ * dy
            d = math.hypot(cx, cy)
            if d < bd: bd, best = d, s[4]
        return best
    for el in j.get("elements", []):
        if "building" not in el.get("tags", {}): continue
        geom = el.get("geometry")
        if el["type"] == "relation":
            geom = None
            for m in el.get("members", []):
                g = m.get("geometry")
                if m.get("role") == "outer" and g and (geom is None or len(g) > len(geom)): geom = g
        if not geom or len(geom) < 4 or any(p is None or "lat" not in p for p in geom): continue
        pts = [(round(p["lat"] * 1e6), round(p["lon"] * 1e6)) for p in geom]
        if pts[0] == pts[-1]: pts.pop()
        flat = [pts[0][0], pts[0][1]]
        for a, c in zip(pts, pts[1:]): flat += [c[0] - a[0], c[1] - a[1]]  # delta-encoded micro-degrees
        t = el.get("tags", {})
        st = t.get("addr:street", "")
        if not st:
            cla = sum(p[0] for p in pts) / len(pts) / 1e6; clo = sum(p[1] for p in pts) / len(pts) / 1e6
            st = nearest_street(cla, clo)
        if st and st not in sidx: sidx[st] = len(streets); streets.append(st)
        def num(k):
            try: return int(str(t.get(k, "")).split(";")[0])
            except ValueError: return None
        out.append([("r" if el["type"] == "relation" else "w") + str(el["id"]), t.get("building", "yes"),
                    num("building:flats") or num("building:units"), num("building:levels"), sidx.get(st, -1), flat])
    if len(out) < 500: print("too few buildings, keeping old file", len(out)); sys.exit(1)
    import os; os.makedirs("data", exist_ok=True)
    json.dump({"v": 1, "bbox": BBOX, "at": int(time.time()), "streets": streets, "b": out}, open("data/eilat-buildings.json", "w"), ensure_ascii=False, separators=(",", ":"))
    print("buildings:", len(out))

main()
