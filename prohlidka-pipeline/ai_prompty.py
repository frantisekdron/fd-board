#!/usr/bin/env python3
"""Zadání AI fotek pro každou pozici v tour.json.

Z tour.json a souboru se styly místností vytvoří ai_zadani.json: pro každou fotku render (podklad
kompozice), předlohu materiálů a prompt. Generuje se v Higgsfieldu modelem Nano Banana 2 (2k, 3:2,
2 kredity za fotku): obrázek 1 = render z render_pozice.js, obrázek 2 = předloha.

    python3 ai_prompty.py tour.json styly.json rendery/ [ai_vystup/] > ai_zadani.json

Fotky se dělají ve dvou vlnách. První fotka místnosti (vlna 1) má za předlohu skutečnou fotku z inzerátu,
když nějaká je. Další fotky téže místnosti (vlna 2) mají za předlohu hotovou první fotku z ai_vystup/,
jinak by v nich AI vyměnila postel, podlahu nebo barvu kuchyně. Vlnu 2 proto pusť, až je vlna 1 schválená.

styly.json (klíč = roomId nebo id fotky z tour.json, "*" = výchozí; id fotky má přednost):
{
  "*":       {"popis": "light oak laminate floor, white walls, white PVC windows"},
  "obyvak":  {"popis": "blue-grey velvet sofa, oak wood-panelled TV wall", "reference": "inzerat/obyvak.jpg"},
  "foto-07": {"zaber": "the open door to the living room in the middle, the brown wardrobe on the left"}
}
popis = materiály, zaber = co je na snímku vidět (anglicky). Do záběru piš jen to, co na renderu opravdu je:
zmínka o zábradlí za rohem stačí, aby ho AI dokreslila.
"""
import json, os, sys

tour = json.load(open(sys.argv[1], encoding="utf-8"))
styly = json.load(open(sys.argv[2], encoding="utf-8"))
rendery = sys.argv[3]
vystup = sys.argv[4] if len(sys.argv) > 4 else "ai_vystup"
rooms = {r["id"]: r["name"] for r in tour["apartment"]["rooms"]}

SABLONA = ("Turn image 1, a 3D render of {mistnost} in a Czech family house, into a professional real-estate photograph. "
           "Keep exactly the camera angle and framing, the room shape, the walls, the flat or sloped ceiling, every window and door, "
           "{zaber}the furniture and everything reflected in mirrors, all in the position and size of image 1. "
           "Do not add or remove any window, door or furniture. {predloha}Interior: {popis}. "
           "Outside the windows the same view and season as in image 1. Bright natural daylight, high dynamic range, "
           "straight verticals, realistic textures and soft natural shadows, tidy staged look. "
           "No people, no text, no watermark, no round UI markers.")
SKUTECNA = "Use image 2, a real photo from the same house, only for materials. "
PRVNI = ("Image 2 is a finished photo of the same room from another side: use the same furniture, floor, "
         "window frames and colours as in image 2, but the camera angle of image 1. ")

out, prvni = [], {}
for ph in tour["photos"]:
    room = ph["roomId"]
    st = {**styly.get("*", {}), **styly.get(room, {}), **styly.get(ph["id"], {})}
    vlna = 2 if room in prvni else 1
    ref = os.path.join(vystup, prvni[room] + ".png") if vlna == 2 else st.get("reference")
    prvni.setdefault(room, ph["id"])
    out.append({
        "id": ph["id"],
        "vlna": vlna,
        "render": os.path.join(rendery, ph["id"] + ".png"),
        "reference": ref,
        "model": "nano_banana_2", "resolution": "2k", "aspect_ratio": "3:2",
        "prompt": SABLONA.format(mistnost=f"the room '{rooms.get(room, room)}' ({ph.get('title', '')})",
                                 zaber=st["zaber"].strip().rstrip(",") + ", " if st.get("zaber") else "",
                                 predloha=(PRVNI if vlna == 2 else SKUTECNA) if ref else "",
                                 popis=st.get("popis", "light oak floor, white walls")),
    })
json.dump(sorted(out, key=lambda z: z["vlna"]), sys.stdout, ensure_ascii=False, indent=1)
