#!/usr/bin/env python3
"""Podklady o pozemku z katastru ČÚZK pro 3D prohlídku.

Podle adresy stáhne z RÚIAN adresní bod, budovu, parcely v okolí a osy ulic,
k tomu ortofoto, Základní topografickou mapu (ZTM10) a výšky (terén DMR 5G,
povrch se střechami a stromy DMP). Spočítá polohu domu a SKUTEČNÝ sever, podle
kterých v prohlídce svítí slunce. Výstup je v lokálním souřadném systému domu
(osa u podél nejdelší hrany budovy, v kolmo, metry).

Použití:
    python3 katastr.py --ulice "Název ulice" --cislo 17 --out ./podklady
    python3 katastr.py --ulice "Název ulice" --cislo 17 --domovni 123 --out ./podklady

Výstupy v --out:
    site.json      parcely, ulice, obrys domu, pozemek (parcely s adresním bodem nebo zadané přes
                   --parcely), úhel natočení domu, umístění ortofota,
                   location a northDeg (poloha a azimut horního okraje plánu pro slunce),
                   terrain (výšky terénu od podlahy přízemí), sousední budovy s výškou a sklonem
                   střech a stromy (obojí z výškopisu)
    orto.jpg       ortofoto 120 × 120 m kolem adresy (sever nahoře, S-JTSK)
    mapa.jpg       ZTM10 1200 × 900 m, adresa uprostřed (pro lokalitu v prohlídce)

Závislosti: pip install shapely numpy pillow  (a curl v systému)
"""
import argparse, json, math, os, subprocess, sys, tempfile, urllib.parse

RUIAN = "https://ags.cuzk.cz/arcgis/rest/services/RUIAN/MapServer"
ORTO = "https://ags.cuzk.cz/arcgis1/rest/services/ORTOFOTO/MapServer/export"
ZTM = "https://ags.cuzk.cz/arcgis1/rest/services/ZTM/ZTM10/MapServer/export"
VYSKY = "https://ags.cuzk.cz/arcgis2/rest/services/{}/ImageServer/exportImage"   # dmr5g = terén, dmp = povrch se střechami a stromy
L_ADRESA, L_BUDOVA, L_ULICE, L_PARCELA = 1, 3, 4, 5


def get(url, params, out=None):
    q = url + "?" + urllib.parse.urlencode(params)
    cmd = ["curl", "-sS", "-m", "90", q] + (["-o", out] if out else [])
    r = subprocess.run(cmd, capture_output=True, check=True)
    return None if out else json.loads(r.stdout)


def query(layer, **kw):
    p = {"outFields": "*", "returnGeometry": "true", "f": "json"}
    p.update(kw)
    d = get(f"{RUIAN}/{layer}/query", p)
    if "error" in d:
        sys.exit(f"RÚIAN vrátil chybu: {d['error']}")
    return d.get("features", [])


def envelope(x, y, r):
    return {"geometry": f"{x - r},{y - r},{x + r},{y + r}", "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects", "inSR": 5514}


class Rastr:
    """Nadmořské výšky kolem bodu X, Y (S-JTSK): čtverec ±R metrů s krokem `krok` metrů."""

    def __init__(self, sluzba, X, Y, R, krok):
        import numpy as np
        from PIL import Image
        n = int(2 * R / krok)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "r.tif")
            get(VYSKY.format(sluzba), {"bbox": f"{X - R},{Y - R},{X + R},{Y + R}", "bboxSR": 5514, "imageSR": 5514, "size": f"{n},{n}",
                                       "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "image"}, f)
            self.a = np.array(Image.open(f), dtype=float)
        self.x0, self.y1, self.krok, self.n = X - R, Y + R, krok, n

    def __call__(self, x, y):
        i = min(max((x - self.x0) / self.krok - 0.5, 0), self.n - 1.001)
        j = min(max((self.y1 - y) / self.krok - 0.5, 0), self.n - 1.001)
        i0, j0 = int(i), int(j)
        a, b, r = i - i0, j - j0, self.a
        return float((1 - a) * (1 - b) * r[j0, i0] + a * (1 - b) * r[j0, i0 + 1] + (1 - a) * b * r[j0 + 1, i0] + a * b * r[j0 + 1, i0 + 1])


def skutecny_sever(ring, wgs, i):
    """O kolik stupňů se kladový sever S-JTSK liší od skutečného: azimut téže hrany v obou soustavách. V Česku −5 až −10°."""
    (ax, ay), (bx, by) = ring[i], ring[i + 1]
    (lo1, la1), (lo2, la2) = wgs[i], wgs[i + 1]
    pravy = math.degrees(math.atan2((lo2 - lo1) * math.cos(math.radians(la1)), la2 - la1))
    return (pravy - math.degrees(math.atan2(bx - ax, by - ay)) + 180) % 360 - 180


def obdelniky(ring):
    """Půdorys budovy → hlavní obdélník a případně křídla: [(střed, šířka, hloubka, úhel°)] v souřadnicích `ring`."""
    from shapely.geometry import Polygon, Point
    k = max(range(len(ring) - 1), key=lambda i: math.dist(ring[i], ring[i + 1]))
    a = math.atan2(ring[k + 1][1] - ring[k][1], ring[k + 1][0] - ring[k][0])
    c, s = math.cos(a), math.sin(a)
    q = [(x * c + y * s, -x * s + y * c) for x, y in ring]
    P = Polygon(q)

    def osy(vals):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1][-1] > 0.45:
                out.append([v])
            else:
                out[-1].append(v)
        return [sum(g) / len(g) for g in out]
    xs, ys = osy([p[0] for p in q]), osy([p[1] for p in q])
    uvnitr = [[P.contains(Point((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)) for j in range(len(ys) - 1)] for i in range(len(xs) - 1)]
    hotovo, out = set(), []
    while len(out) < 3:
        nej = None
        for i0 in range(len(xs) - 1):
            for i1 in range(i0 + 1, len(xs)):
                for j0 in range(len(ys) - 1):
                    for j1 in range(j0 + 1, len(ys)):
                        pole = [(i, j) for i in range(i0, i1) for j in range(j0, j1)]
                        if not all(uvnitr[i][j] for i, j in pole):
                            continue
                        nove = sum((xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) for i, j in pole if (i, j) not in hotovo)
                        cele = (xs[i1] - xs[i0]) * (ys[j1] - ys[j0])
                        if nej is None or (nove, cele) > nej[0]:
                            nej = ((nove, cele), pole, (xs[i0], xs[i1], ys[j0], ys[j1]))
        if nej is None or nej[0][0] < 6:
            break
        hotovo.update(nej[1])
        x0, x1, y0, y1 = nej[2]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        out.append(((mx * c - my * s, mx * s + my * c), x1 - x0, y1 - y0, math.degrees(a)))
    if not out:          # šikmý nebo oblý půdorys: opsaný obdélník
        r = list(P.minimum_rotated_rectangle.exterior.coords)
        mx, my = sum(p[0] for p in r[:4]) / 4, sum(p[1] for p in r[:4]) / 4
        b = math.atan2(r[1][1] - r[0][1], r[1][0] - r[0][0])
        out.append(((mx * c - my * s, mx * s + my * c), math.dist(r[0], r[1]), math.dist(r[1], r[2]), math.degrees(a + b)))
    return out


def strecha(rect, vyskaNad, jiny=None, hlavni=None):
    """Tvar střechy nad obdélníkem z výškopisu: okap, sklon a směr hřebene. `vyskaNad(x, y)` = výška nad terénem, `jiny(x, y)` = bod vynechat.
    `hlavni` = střecha hlavní hmoty: křídlo z ní vystupuje jen kousek, proto má hřeben kolmo a stejný sklon (nižší přístavek je plochý)."""
    import numpy as np
    (mx, my), w, d, uhel = rect
    c, s = math.cos(math.radians(uhel)), math.sin(math.radians(uhel))
    lx, lz, h = [], [], []
    for i in np.arange(-w / 2 + 0.5, w / 2 - 0.4, 0.5):
        for j in np.arange(-d / 2 + 0.5, d / 2 - 0.4, 0.5):
            x, y = mx + i * c - j * s, my + i * s + j * c
            v = vyskaNad(x, y)
            if v > 1.8 and not (jiny and jiny(x, y)):
                lx.append(i), lz.append(j), h.append(v)
    if len(h) < 8:
        return {"eave": 3.0, "pitch": 0}
    lx, lz, h = np.array(lx), np.array(lz), np.array(h)
    if hlavni:
        if not hlavni["pitch"] or np.median(h) < hlavni["eave"] - 0.8:
            return {"eave": round(float(np.median(h)), 2), "pitch": 0}
        osa, tan = "z" if hlavni["ridge"] == "x" else "x", math.tan(math.radians(hlavni["pitch"]))
        pul, vzd = (d / 2, np.abs(lz)) if osa == "x" else (w / 2, np.abs(lx))
        return {"eave": round(float(np.median(h + tan * vzd)) - tan * pul, 2), "pitch": hlavni["pitch"], "ridge": osa}
    nej = None
    for osa, vzd, pul in (("x", np.abs(lz), d / 2), ("z", np.abs(lx), w / 2)):
        m = np.ones(len(h), bool)
        for _ in range(4):               # proložení roviny s vyřazením komínů, vikýřů a stromů
            B, A = np.polyfit(vzd[m], h[m], 1)
            e = np.abs(h - (A + B * vzd))
            m = e <= max(0.25, 2.2 * np.median(e[m]))
        chyba = float(np.median(e))
        if nej is None or chyba < nej[0]:
            nej = (chyba, osa, float(A), float(-B), pul)
    _, osa, top, tan, pul = nej
    sklon = math.degrees(math.atan(tan))
    if sklon < 7:
        return {"eave": round(float(np.median(h)), 2), "pitch": 0}
    sklon = min(sklon, 60)
    return {"eave": round(max(2.0, top - math.tan(math.radians(sklon)) * pul), 2), "pitch": round(sklon, 1), "ridge": osa}


def stromy(dmp, dmr, X, Y, R, budovy, nejvys=60):
    """Vrcholy zeleně: místní maxima povrchu nad terénem mimo budovy → [(x, y, výška, poloměr koruny)]."""
    import numpy as np
    from shapely.geometry import Point
    from shapely.ops import unary_union
    from shapely.prepared import prep
    dum = prep(unary_union([b.buffer(1.2) for b in budovy]))
    k = 1.0
    n = int(2 * R / k)
    g = np.array([[dmp(X - R + (i + 0.5) * k, Y + R - (j + 0.5) * k) - dmr(X - R + (i + 0.5) * k, Y + R - (j + 0.5) * k) for i in range(n)] for j in range(n)])
    out = []
    for j in range(2, n - 2):
        for i in range(2, n - 2):
            h = g[j, i]
            if not 2.2 < h < 30 or h < g[j - 2:j + 3, i - 2:i + 3].max():
                continue
            x, y = X - R + (i + 0.5) * k, Y + R - (j + 0.5) * k
            if dum.contains(Point(x, y)):
                continue
            # koruna: kam až je povrch aspoň na polovině výšky
            sirka = []
            for a in range(8):
                r = 0.5
                while r < 6 and dmp(x + math.cos(a * math.pi / 4) * r, y + math.sin(a * math.pi / 4) * r) - dmr(x, y) > h * 0.5:
                    r += 0.5
                sirka.append(r)
            out.append((x, y, round(float(h), 1), round(min(0.55 * h, max(0.6, sorted(sirka)[2])), 1)))
    out.sort(key=lambda t: math.hypot(t[0] - X, t[1] - Y) - 2 * t[2])
    vybrane = []
    for t in out:
        if all(math.hypot(t[0] - o[0], t[1] - o[1]) > 2 for o in vybrane):
            vybrane.append(t)
    return vybrane[:nejvys]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ulice", required=True)
    ap.add_argument("--cislo", type=int, help="číslo orientační")
    ap.add_argument("--domovni", type=int, help="číslo popisné (když orientační nestačí)")
    ap.add_argument("--parcely", help="čísla parcel pozemku oddělená čárkou, např. 123/4,123/5")
    ap.add_argument("--okoli", type=float, default=60, help="poloměr okolí v metrech")
    ap.add_argument("--podlaha", type=float, help="nadmořská výška podlahy přízemí z projektu (bez ní 20 cm nad terénem u domu)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from shapely.geometry import Polygon, Point
    from shapely.ops import unary_union
    os.makedirs(a.out, exist_ok=True)

    ulice = query(L_ULICE, where=f"nazev='{a.ulice}'", returnGeometry="false")
    if not ulice:
        sys.exit("Ulici jsem v RÚIAN nenašel.")
    kody = ",".join(str(u["attributes"]["kod"]) for u in ulice)
    w = f"ulice in ({kody})"
    if a.cislo is not None:
        w += f" and cisloorientacni={a.cislo}"
    if a.domovni is not None:
        w += f" and cislodomovni={a.domovni}"
    adresy = query(L_ADRESA, where=w)
    if len(adresy) != 1:
        for f in adresy:
            print("  ", f["attributes"]["adresa"])
        sys.exit(f"Adresa není jednoznačná ({len(adresy)} výsledků). Upřesni --domovni.")
    ad = adresy[0]
    X, Y = ad["geometry"]["x"], ad["geometry"]["y"]
    print("Adresa:", ad["attributes"]["adresa"])

    budovy = query(L_BUDOVA, **envelope(X, Y, a.okoli))
    parcely = query(L_PARCELA, **envelope(X, Y, a.okoli))
    ulice_geo = query(L_ULICE, **envelope(X, Y, a.okoli))
    bod = Point(X, Y)
    dum = next((b for b in budovy if b["attributes"].get("kod") == ad["attributes"]["stavebniobjekt"]), None)
    if dum is None:
        dum = min(budovy, key=lambda b: Polygon(b["geometry"]["rings"][0]).distance(bod))
    ring = dum["geometry"]["rings"][0]

    # natočení domu podle nejdelší hrany obrysu
    best = max(range(len(ring) - 1), key=lambda i: math.dist(ring[i], ring[i + 1]))
    (ax, ay), (bx, by) = ring[best], ring[best + 1]
    ang = math.atan2(by - ay, bx - ax)
    ang = (ang + math.pi / 4) % (math.pi / 2) - math.pi / 4   # nejbližší ±45° k ose východ
    c, s = math.cos(ang), math.sin(ang)
    # poloha a skutečný sever: slunce se počítá ze zeměpisného azimutu, kladový sever S-JTSK by ho v Praze posunul o půl hodiny
    ad84 = query(L_ADRESA, where=f"kod={ad['attributes']['kod']}", outSR=4326)[0]["geometry"]
    ring84 = query(L_BUDOVA, where=f"kod={dum['attributes']['kod']}", outSR=4326)[0]["geometry"]["rings"][0]
    sever = round(-math.degrees(ang) + skutecny_sever(ring, ring84, best), 2)
    to_h = lambda x, y: ((x * c + y * s), (-x * s + y * c))
    hu = [to_h(x, y) for x, y in ring]
    u0, v0 = min(p[0] for p in hu), min(p[1] for p in hu)
    ox, oy = u0 * c - v0 * s, u0 * s + v0 * c                  # počátek = JZ roh obrysu v rámci domu

    def H(p):
        u, v = to_h(p[0], p[1])
        return [round(u - u0, 3), round(v - v0, 3)]

    def Lw(p):
        return [round(p[0] - ox, 3), round(p[1] - oy, 3)]

    if a.parcely:
        chci = {x.strip() for x in a.parcely.split(",")}
        pozemek = [Polygon(f["geometry"]["rings"][0]) for f in parcely if f["attributes"]["cisloparcely"] in chci]
    else:
        pozemek = [Polygon(f["geometry"]["rings"][0]) for f in parcely if Polygon(f["geometry"]["rings"][0]).contains(bod)]
    poz = unary_union(pozemek).simplify(0.05)
    poz_ring = list(poz.exterior.coords)

    # výškopis: terén do 190 m od domu, výšky a střechy sousedů, stromy
    dmr, dmp = Rastr("dmr5g", X, Y, 280, 1.0), Rastr("dmp", X, Y, a.okoli + 25, 0.5)
    obrys = Polygon(ring)
    okraj = obrys.buffer(1.0).exterior
    u_domu = sorted(dmr(*okraj.interpolate(t / 40, normalized=True).coords[0]) for t in range(40))
    podlaha = a.podlaha if a.podlaha is not None else u_domu[20] + 0.2
    sx, sy = obrys.centroid.x, obrys.centroid.y
    body = [(sx, sy)] + [(sx + r * math.cos(2 * math.pi * (i + (n % 3) / 3) / n), sy + r * math.sin(2 * math.pi * (i + (n % 3) / 3) / n))
                         for r, n in ((8, 8), (14, 12), (22, 14), (33, 16), (50, 16), (75, 16), (110, 16), (150, 16), (190, 16)) for i in range(n)]
    teren = [H(p) + [round(dmr(*p) - podlaha, 2)] for p in body]

    def soused(f):
        r = f["geometry"]["rings"][0]
        casti, hotove = [], []
        for o in obdelniky(r):
            mx, my = o[0]
            zem = dmr(mx, my)
            jiny = unary_union(hotove).contains if hotove else None
            t = strecha(o, lambda x, y: dmp(x, y) - zem, (lambda x, y: jiny(Point(x, y))) if jiny else None, casti[0] if casti else None)
            casti.append({"at": H((mx, my)), "size": [round(o[1], 2), round(o[2], 2)], "rot": round(o[3] - math.degrees(ang), 1), **t})
            co, si = math.cos(math.radians(o[3])), math.sin(math.radians(o[3]))
            hotove.append(Polygon([(mx + i * o[1] / 2 * co - j * o[2] / 2 * si, my + i * o[1] / 2 * si + j * o[2] / 2 * co) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
        return {"r": [Lw(p) for p in r], "fl": f["attributes"].get("pocetpodlazi") or 2, "casti": casti}

    site = {
        "adresa": ad["attributes"]["adresa"],
        "location": {"lat": round(ad84["y"], 3), "lon": round(ad84["x"], 3), "tz": "Europe/Prague"},
        "northDeg": sever, "podlaha": round(podlaha, 2), "terrain": teren,
        "trees": [H((x, y)) + [h, r] for x, y, h, r in stromy(dmp, dmr, X, Y, min(a.okoli, 45), [Polygon(b["geometry"]["rings"][0]) for b in budovy])],
        "angle": ang, "origin": [ox, oy], "addr": Lw((X, Y)),
        "ortho": {"cx": X - ox, "cy": Y - oy, "R": 60},
        "budova": {"attrs": {k: dum["attributes"].get(k) for k in ("cisladomovni", "zastavenaplocha", "podlahovaplocha", "pocetpodlazi", "dokonceni")},
                   "world": [Lw(p) for p in ring], "house": [H(p) for p in ring]},
        "plot": [Lw(p) for p in poz_ring], "plotHouse": [H(p) for p in poz_ring],
        "plotArea": round(poz.area, 1),
        "plotEdges": [round(math.dist(poz_ring[i], poz_ring[i + 1]), 2) for i in range(len(poz_ring) - 1)],
        "parcels": [{"c": f["attributes"]["cisloparcely"], "a": f["attributes"]["vymeraparcely"],
                     "r": [Lw(p) for p in f["geometry"]["rings"][0]]} for f in parcely],
        "neighbors": [soused(f) for f in budovy if f is not dum],
        "streets": [{"n": f["attributes"]["nazev"], "p": [Lw(p) for p in cara]} for f in ulice_geo for cara in f["geometry"]["paths"]],
    }
    json.dump(site, open(os.path.join(a.out, "site.json"), "w"), ensure_ascii=False, indent=1)

    R = 60
    get(ORTO, {"bbox": f"{X - R},{Y - R},{X + R},{Y + R}", "bboxSR": 5514, "imageSR": 5514, "size": "2048,2048",
               "format": "jpg", "f": "image"}, os.path.join(a.out, "orto.jpg"))
    get(ZTM, {"bbox": f"{X - 600},{Y - 450},{X + 600},{Y + 450}", "bboxSR": 5514, "imageSR": 5514, "size": "1600,1200",
              "format": "jpg", "f": "image"}, os.path.join(a.out, "mapa.jpg"))
    print(f"Poloha {site['location']['lat']} s. š., {site['location']['lon']} v. d.; horní okraj plánu míří na azimut {sever}° (skutečný sever)")
    print(f"Podlaha přízemí {site['podlaha']} m n. m. ({'zadaná' if a.podlaha is not None else 'odhad, upřesni přes --podlaha'}), sousedů {len(site['neighbors'])}, stromů {len(site['trees'])}")
    print(f"Pozemek {site['plotArea']} m², hrany {site['plotEdges']}")
    print(f"Natočení domu {math.degrees(ang):.1f}°, obrys v rámci domu: {site['budova']['house']}")
    print("Hotovo:", a.out)


if __name__ == "__main__":
    main()
