"""Fetch every building outline in Eilat from OpenStreetMap once, into one compact file
(data/eilat-buildings.json), so the flyer map never has to scan the city again for each user."""
import json, sys, time, urllib.request, urllib.parse

BBOX = (29.490, 34.880, 29.600, 34.995)  # south, west, north, east — Eilat
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
Q = '[out:json][timeout:180];(way["building"](%s);relation["building"](%s););out geom tags;'

def fetch():
    b = ",".join(str(x) for x in BBOX)
    data = urllib.parse.urlencode({"data": Q % (b, b)}).encode()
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
    for el in j.get("elements", []):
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
