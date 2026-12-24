#!/usr/bin/env python3
"""Kontrolní list AI fotek: render a hotová fotka vedle sebe, ať je hned vidět, co AI změnila.

    python3 porovnej.py rendery/ ai_vystup/ porovnani.jpg [foto-01 foto-02 …]

Závislosti: pip install pillow
"""
import os, sys
from PIL import Image, ImageDraw

rendery, vystup, cil, jen = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4:])
W, H, MEZ = 900, 600, 10


def soubory(slozka):
    return {os.path.splitext(f)[0]: os.path.join(slozka, f) for f in sorted(os.listdir(slozka))
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))}


a, b = soubory(rendery), soubory(vystup)
ids = [i for i in a if i in b and (not jen or i in jen)]
for i in sorted(set(a) - set(b)):
    if not jen or i in jen:
        print("chybí fotka", i)
if not ids:
    sys.exit("Není co porovnat.")
lst = Image.new("RGB", (2 * W + MEZ, len(ids) * (H + MEZ) - MEZ), "white")
for r, i in enumerate(ids):
    for s, cesta in enumerate((a[i], b[i])):
        im = Image.open(cesta).convert("RGB").resize((W, H))
        ImageDraw.Draw(im).text((8, 8), f"{i} {'render' if s == 0 else 'AI'}", fill="red")
        lst.paste(im, (s * (W + MEZ), r * (H + MEZ)))
lst.save(cil, quality=85)
print(f"{cil}: {len(ids)} dvojic")
