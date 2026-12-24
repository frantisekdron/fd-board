"""Pomocné funkce pro stavbu tour.json pro FD 3D prohlídku (engine z „Mezonet 4+kk 3D“).

Kreslí se v rámci domu: u = metry na východ podél fasády, v = metry na sever,
počátek v JZ rohu obrysu (stejně jako katastr.py). Engine má plán x doprava,
z dolů (sever nahoře), převod je x = u + X0, z = Z0 - v.

Výšky otvorů (sill, hi) se zadávají od podlahy daného podlaží.
Otvory: offset v enginu = střed otvoru měřený od bodu a stěny.

Příklad použití je v priklad_dum.py.
"""
import json, math

SKLADBA = 0.3      # tloušťka střechy (m): stejná pro podhled uvnitř i krytinu zvenku, jinak štíty prorazí tašky


class Tour:
    def __init__(self, X0=10.0, Z0=20.0):
        self.X0, self.Z0 = X0, Z0
        self.rooms, self.walls, self.furniture, self.railings = [], [], [], []
        self.stairs, self.photos, self.waypoints, self.hotspots = [], [], [], []
        self.roof_planes, self.roof_windows, self.screens = [], [], []
        self.krytiny = []          # tytéž střechy zvenku (tašky, okapy) pro okoli()
        self.switches = []

    # ---------- souřadnice ----------
    def P(self, u, v):
        return [round(u + self.X0, 3), round(self.Z0 - v, 3)]

    def poly(self, pts):
        return [self.P(u, v) for u, v in pts]

    # ---------- místnosti ----------
    def room(self, id, name, level, pts, floor, area=None, lights=(), **kw):
        r = {"id": id, "name": name, "level": level, "polygon": self.poly(pts), "floor": floor}
        if area:
            r["areaM2"] = area
        if lights:
            r["lights"] = [self.light(*l) for l in lights]
        r.update(kw)
        self.rooms.append(r)

    def light(self, u, v, y=2.45, intensity=8, distance=5, fixture="ceiling"):
        x, z = self.P(u, v)
        return {"x": x, "z": z, "y": y, "intensity": intensity, "distance": distance, "fixture": fixture}

    # ---------- stěny ----------
    @staticmethod
    def win(a, b, sill, hi):
        return (a, b, sill, hi, "window", None)

    @staticmethod
    def door(a, b, id, hi=2.02, hinge="a", swing=1, open=True, **extra):
        return (a, b, 0, hi, "door", {"id": id, "hinge": hinge, "swing": swing, "open": open, **extra})

    @staticmethod
    def vstup(a, b, hi=2.1, label="Vstupní dveře"):
        """Vchodové dveře: pevné, návštěvník podle nich pozná, kudy se vchází."""
        return (a, b, 0, hi, "door", {"label": label})

    @staticmethod
    def passage(a, b, hi=2.05):
        return (a, b, 0, hi, "passage", {"frame": False})

    def _openings(self, items, center):
        out = []
        for a, b, lo, hi, kind, extra in items:
            o = {"offset": round(center(a, b), 3), "width": round(b - a, 3), "sill": round(lo, 3), "height": round(hi - lo, 3), "kind": kind}
            o.update(extra or {})
            out.append(o)
        return out

    def wall_u(self, id, level, u0, u1, v0, v1, openings=(), exterior=False, height=None):
        """Stěna podél osy u (v rozsahu tloušťky v0..v1). Otvory v souřadnici u."""
        vc = (v0 + v1) / 2
        w = {"id": id, "level": level, "a": self.P(u0, vc), "b": self.P(u1, vc), "thickness": round(v1 - v0, 3),
             "exterior": exterior, "openings": self._openings(openings, lambda a, b: (a + b) / 2 - u0)}
        if height:
            w["height"] = height
        self.walls.append(w)

    def wall_v(self, id, level, v0, v1, u0, u1, openings=(), exterior=False, height=None):
        """Stěna podél osy v (v rozsahu tloušťky u0..u1). Otvory v souřadnici v. Bod a = severní konec."""
        uc = (u0 + u1) / 2
        w = {"id": id, "level": level, "a": self.P(uc, v1), "b": self.P(uc, v0), "thickness": round(u1 - u0, 3),
             "exterior": exterior, "openings": self._openings(openings, lambda a, b: v1 - (a + b) / 2)}
        if height:
            w["height"] = height
        self.walls.append(w)

    def rail(self, level, a, b, h=1.0, style="bars", color="#f2f2f0"):
        self.railings.append({"level": level, "a": self.P(*a), "b": self.P(*b), "h": h, "style": style, "color": color})

    # ---------- nábytek ----------
    def item(self, id, kind, roomId, u, v, facing, w, d, **kw):
        """facing = kam míří čelo: N (k ulici na sever), S, E, W v rámci domu."""
        x, z = self.P(u, v)
        it = {"id": id, "kind": kind, "roomId": roomId, "x": x, "z": z, "facing": facing, "w": w, "d": d}
        it.update(kw)
        self.furniture.append(it)

    def tv(self, id, roomId, u, v, facing, size=65, y=0.95, title="Fotky a informace", slideSeconds=6):
        """Televize s kanálem fotek, informací z inzerátu, půdorysu a mapy lokality (program mix)."""
        x, z = self.P(u, v)
        self.screens.append({"id": id, "roomId": roomId, "x": x, "z": z, "facing": facing, "y": y, "size": size,
                             "title": title, "program": "mix", "slideSeconds": slideSeconds})

    def vypinac(self, room_id, u, v, facing, id=None):
        """Vypínač na stěně, čelem do místnosti (N/S/E/W). Místnost dostane `lightId`, její světla se jím přepínají."""
        n = {"N": [0, -1], "S": [0, 1], "E": [1, 0], "W": [-1, 0]}[facing]
        sw = id or f"sw-{room_id}"
        self.switches.append({"id": sw, "roomId": room_id, "position": self.P(u, v), "normal": n})
        next(r for r in self.rooms if r["id"] == room_id)["lightId"] = sw

    # ---------- schody ----------
    def straight_flight(self, u0, u1, v_start, run, steps, direction=+1):
        """Rovné rameno: vrátí seznam stupňů (polygonů) od spodního. direction +1 = stoupá na sever."""
        out = []
        for i in range(steps):
            a, b = v_start + direction * run * i, v_start + direction * run * (i + 1)
            lo, hi = min(a, b), max(a, b)
            out.append(self.poly([(u0, lo), (u1, lo), (u1, hi), (u0, hi)]))
        return out

    def stair(self, id, frm, to, room_from, room_to, treads, risers, opening, **kw):
        s = {"id": id, "from": frm, "to": to, "roomFrom": room_from, "roomTo": room_to, "treads": treads,
             "risers": risers, "opening": self.poly(opening), "finish": "oakGreige"}
        s.update(kw)
        self.stairs.append(s)

    # ---------- střecha ----------
    def roof_plane(self, id, ridge_a, ridge_b, ridge_h, pitch, toward, polygon):
        """Rovina střechy: hřeben (u,v)–(u,v) ve výšce ridge_h od podlahy 1.NP, toward = bod na straně okapu."""
        self.roof_planes.append({"id": id, "line": [self.P(*ridge_a), self.P(*ridge_b)], "height": round(ridge_h, 3),
                                 "pitchDeg": pitch, "toward": self.P(*toward), "polygon": self.poly(polygon)})

    def gable_roof(self, prefix, u0, u1, v0, v1, eave_h, pitch, overhang=0.5, ridge_along="v", cover="tile", color="#7a4a3a"):
        """Sedlová střecha nad obdélníkem (hřeben podél v nebo u). `cover` = tile (taška), metalTile, felt, shingle, sheet."""
        t = math.tan(math.radians(pitch))
        um, vm = (u0 + u1) / 2, (v0 + v1) / 2
        hreben = [(um, v0 - overhang), (um, v1 + overhang)] if ridge_along == "v" else [(u0 - overhang, vm), (u1 + overhang, vm)]
        pul = (u1 - u0 if ridge_along == "v" else v1 - v0) / 2
        self.krytiny.append({"id": prefix, "ridge": self.poly(hreben), "y": round(eave_h + pul * t + SKLADBA / math.cos(math.atan(t)), 3), "pitch": pitch,
                             "runs": [round(pul + overhang, 3)] * 2, "cover": cover, "color": color, "thickness": SKLADBA, "gutter": True})
        if ridge_along == "v":
            um = (u0 + u1) / 2; h = eave_h + (um - u0) * t
            V0, V1 = v0 - overhang, v1 + overhang
            self.roof_plane(f"{prefix}-zapad", (um, V0), (um, V1), h, pitch, (u0, (v0 + v1) / 2), [(u0 - overhang, V0), (um, V0), (um, V1), (u0 - overhang, V1)])
            self.roof_plane(f"{prefix}-vychod", (um, V0), (um, V1), h, pitch, (u1, (v0 + v1) / 2), [(um, V0), (u1 + overhang, V0), (u1 + overhang, V1), (um, V1)])
        else:
            vm = (v0 + v1) / 2; h = eave_h + (vm - v0) * t
            U0, U1 = u0 - overhang, u1 + overhang
            self.roof_plane(f"{prefix}-jih", (U0, vm), (U1, vm), h, pitch, ((u0 + u1) / 2, v0), [(U0, v0 - overhang), (U1, v0 - overhang), (U1, vm), (U0, vm)])
            self.roof_plane(f"{prefix}-sever", (U0, vm), (U1, vm), h, pitch, ((u0 + u1) / 2, v1), [(U0, vm), (U1, vm), (U1, v1 + overhang), (U0, v1 + overhang)])

    # ---------- fotky a průvodce ----------
    def shot(self, room_id, elevation, pos, target, title, caption, eye=1.5, hfov=90, aspect=1.5, waypoint=False, doors=None):
        """Pozice fotky = pozice kamery pro render i pro AI fotku. Vrací id fotky."""
        n = len(self.photos) + 1
        pid = f"foto-{n:02d}"
        x, z = self.P(*pos); tx, tz = self.P(*target)
        yaw = round(math.degrees(math.atan2(-(tx - x), -(tz - z))), 2)
        ph = {"id": pid, "url": f"fotky/{pid}.jpg", "thumb": f"fotky/mini-{n:02d}.jpg", "roomId": room_id,
              "position": [x, round(elevation + eye, 3), z], "yaw": yaw, "pitch": -3, "hfov": hfov, "aspect": aspect,
              "title": title, "caption": caption}
        if doors:
            ph["doors"] = doors
        self.photos.append(ph)
        if waypoint:
            self.waypoints.append({"id": f"wp-{n:02d}", "position": [x, elevation, z], "yaw": yaw, "pitch": -3,
                                   "roomId": room_id, "caption": caption, "dwellS": 5, "photoId": pid})
        return pid

    def info(self, id, u, v, y, title, text):
        x, z = self.P(u, v)
        self.hotspots.append({"id": id, "position": [x, y, z], "title": title, "text": text, "kind": "info"})

    # ---------- vnějšek z katastru ----------
    def okoli(self, site, fasada="#e9e2d4", sirka_ulice=5.5, plot=1.5, vjezd=(), stromy=True, okraj=7.0, orto=None):
        """Pozemek a okolí domu ze site.json (katastr.py) → `apartment.site`: terén podle výškopisu, ulice, plot po hranici pozemku,
        sousední domy se skutečnou výškou a střechou (stíní i ve výpočtu slunce) a stromy.
        `vjezd` = místa (u, v), kde má být v plotu 3,5 m široká mezera; `plot` = výška plotu (0 = bez plotu);
        `orto` = orto.jpg, podle kterého dostanou sousední střechy barvu. Střechy z gable_roof() se přidají samy; dlažby, vjezd, odstíny fasády
        a zeleň podle fotek doplň do výsledku ručně (`grounds`, `facade`, `plants`, `hedges`)."""
        from shapely.geometry import LineString, Polygon, Point
        site = nacti(site)
        c, s = math.cos(site["angle"]), math.sin(site["angle"])
        H = lambda p: (p[0] * c + p[1] * s, -p[0] * s + p[1] * c)          # lokální S-JTSK → rámec domu
        W = lambda p: (p[0] * c - p[1] * s, p[0] * s + p[1] * c)
        pozemek = Polygon(site["plotHouse"])
        x0, v0, x1, v1 = pozemek.buffer(okraj).bounds
        a, b = self.P(x0, v1), self.P(x1, v0)
        out = {"bounds": [*a, *b], "terrain": [[*self.P(u, v), y] for u, v, y in site["terrain"]], "facade": {"color": fasada, "plinth": {"y": 0.15, "color": "#8f8f8b"}},
               "lawn": {"kind": "grass", "color": "#535e2c"}, "grounds": [], "roofs": list(self.krytiny), "houses": []}
        for ulice in site["streets"]:
            tvar = LineString([H(p) for p in ulice["p"]]).buffer(sirka_ulice / 2, cap_style=2, join_style=2).difference(pozemek.buffer(0.6)).simplify(0.1)
            for g in getattr(tvar, "geoms", [tvar]):
                if g.area > 4 and len(g.exterior.coords) <= 120:
                    out["grounds"].append({"kind": "asphalt", "polygon": self.poly(list(g.exterior.coords)[:-1]), "color": "#6f6e6a"})
        if plot:
            linka = LineString(pozemek.exterior.coords)
            for m in vjezd:
                linka = linka.difference(Point(linka.interpolate(linka.project(Point(m)))).buffer(1.75))
            for g in getattr(linka, "geoms", [linka]):
                out.setdefault("fences", []).append({"kind": "plank", "path": self.poly(g.coords), "h": plot, "color": "#7a5236"})
        barva = barvy_strech(orto, site, W) if orto else lambda *_: None
        steny = ("#ece9e2", "#e8dfcb", "#e6dcb4", "#dfe1e2", "#e9e4da")
        for i, n in enumerate(site["neighbors"]):
            for k in n.get("casti", []):
                if min(k["size"]) < 2:
                    continue
                strecha = barva(k["at"], min(k["size"]) * 0.3) or ("#7a4a3a", "#5a5552", "#6b5240")[i % 3]
                d = {"at": self.P(*k["at"]), "size": k["size"], "rot": (k["rot"] + 180) % 360 - 180, "eave": k["eave"], "pitch": k["pitch"],
                     "wall": steny[i % len(steny)], "roof": strecha, "windows": 0.6 if k["size"][0] * k["size"][1] > 40 else 0}
                if k.get("ridge"):
                    d["ridge"] = k["ridge"]
                out["houses"].append(d)
        if stromy and site.get("trees"):
            dum = Polygon(site["budova"]["house"]).buffer(0.8)
            out["plants"] = [{"kind": "tree", "at": self.P(u, v), "h": h, "r": max(0.8, r), "seed": i}
                             for i, (u, v, h, r) in enumerate(site["trees"]) if not dum.contains(Point(u, v))]
        return {k: v for k, v in out.items() if v}

    def _stity(self, levels):
        """Štíty a nadezdívky: stěny nejvyššího podlaží pod střechou sahají až ke krytině (engine je podle rovin střechy sám seřízne)
        a místnosti dostanou rovný strop v původní výšce. Stěny mimo střechu zůstanou, jak byly. Vrací upravený seznam podlaží."""
        def pod_strechou(p):
            r = False
            for poly in (x["polygon"] for x in self.roof_planes):
                for (x0, z0), (x1, z1) in zip(poly, poly[1:] + poly[:1]):
                    if (z0 > p[1]) != (z1 > p[1]) and p[0] < (x1 - x0) * (p[1] - z0) / (z1 - z0) + x0:
                        r = not r
            return r
        horni = dict(levels[-1])
        strop = horni.get("wallHeight", 2.6)
        hreben = max(r["height"] for r in self.roof_planes) - horni.get("elevation", 0)
        if hreben <= strop + 0.05:
            return levels
        horni["wallHeight"] = min(6, round(hreben + 0.1, 2))
        na = lambda x: x.get("level", horni["id"]) == horni["id"]
        for r in self.rooms:
            if na(r) and not r.get("outdoor"):
                r.setdefault("ceilingHeight", strop)
        for w in self.walls:
            if na(w) and not (pod_strechou(w["a"]) and pod_strechou(w["b"])):
                w.setdefault("height", strop)
        return [*levels[:-1], horni]

    # ---------- výstup ----------
    def build(self, title, levels, listing, branding, floor_plan=None, backdrop=None, north_deg=None, surroundings="none",
              street_side="N", roof_color="#6b4536", extra_apartment=None, site=None, slunce=None, vnejsek=None):
        """`site` = site.json z katastr.py: poloha a skutečný sever, podle nich v prohlídce svítí slunce podle data a hodiny.
        `slunce` = výchozí chvíle po otevření, např. {"date": "today", "time": "14:00", "weather": "clear"}; `vnejsek` = výsledek okoli()."""
        site = nacti(site) if site else {}
        if self.roof_planes:
            levels = self._stity(levels)
        if north_deg is None:
            north_deg = site.get("northDeg", 0)
        ap = {"kind": "house", "wallHeight": levels[0].get("wallHeight", 2.6), "railingHeight": 1,
              "rooms": self.rooms, "walls": self.walls, "railings": self.railings, "stairs": self.stairs,
              "northDeg": north_deg, "surroundings": surroundings, "streetSide": street_side,
              "furniture": self.furniture}
        if len(levels) >= 2:          # engine chce 2–4 podlaží, přízemní dům je bez "levels"
            ap["levels"] = levels
        else:                         # a pak nesmí mít ani klíč "level" u místností a stěn
            for coll in (ap["rooms"], ap["walls"], ap["railings"]):
                for x in coll:
                    x.pop("level", None)
        if self.switches:
            ap["switches"] = self.switches
        if self.screens:
            ap["screens"] = self.screens
        if site.get("location"):
            ap["location"] = site["location"]
            ap["sun"] = {"date": "today", "time": "14:00", "weather": "clear", **(slunce or {})}
        if vnejsek:
            ap["site"] = vnejsek
        if self.roof_planes:
            ap["roof"] = {"planes": self.roof_planes, "thickness": SKLADBA, "color": roof_color, "overhang": 0, "headroom": 1.6}
        if self.roof_windows:
            ap["roofWindows"] = self.roof_windows
        ap.update(extra_apartment or {})
        first = self.photos[0] if self.photos else {"position": [self.X0, 1.5, self.Z0], "yaw": 0}
        t = {"version": 1, "title": title, "source": "demo", "units": "m",
             "spawn": {"position": [first["position"][0], 0, first["position"][2]], "yaw": first["yaw"], "pitch": -3},
             "settings": {"eyeHeight": 1.65, "walkSpeed": 1.4, "runMultiplier": 2.2},
             "waypoints": self.waypoints, "hotspots": self.hotspots, "apartment": ap, "photos": self.photos,
             "listing": listing, "branding": branding}
        if floor_plan:
            t["floorPlan"] = floor_plan
        if backdrop:
            t["backdrop"] = backdrop
        return t

    def plan_overlay(self, level_id, url, img_center_px, ref_px, ref_uv, m_per_px, rotation_deg=0):
        """Podklad půdorysu: ref_px = pixel v obrázku, který odpovídá bodu ref_uv (u,v) v domě.
        Pro výkres otočený o 180° (jih nahoře) zadej rotation_deg=180."""
        cx, cy = img_center_px; rx, ry = ref_px
        dx, dy = (cx - rx) * m_per_px, (cy - ry) * m_per_px
        if rotation_deg == 180:
            du, dv = -dx, dy
        else:
            du, dv = dx, -dy
        u, v = ref_uv[0] + du, ref_uv[1] + dv
        return {"id": level_id, "image": {"url": url}, "imageTransform": {"position": self.P(u, v), "rotationDeg": rotation_deg, "scale": m_per_px}}


def nacti(site):
    """site.json jako cesta nebo už načtený slovník."""
    return site if isinstance(site, dict) else json.load(open(site, encoding="utf-8"))


def barvy_strech(orto, site, W):
    """Barva střechy souseda z ortofota (medián kolem středu); mimo snímek None."""
    from PIL import Image
    im = Image.open(orto).convert("RGB")
    o = site["ortho"]

    def barva(uv, r):
        x, y = W(uv)
        px, py = (x - o["cx"] + o["R"]) / (2 * o["R"]) * im.width, (o["cy"] + o["R"] - y) / (2 * o["R"]) * im.height
        k = max(2, r / (2 * o["R"]) * im.width)
        if not (k < px < im.width - k and k < py < im.height - k):
            return None
        d = sorted(im.crop((int(px - k), int(py - k), int(px + k), int(py + k))).resize((12, 12)).getdata(), key=sum)
        return "#%02x%02x%02x" % tuple(min(255, int(v * 1.08)) for v in d[len(d) // 2])
    return barva


def save(tour, path):
    json.dump(tour, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
