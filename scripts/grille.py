"""Un morceau du plan agrandi avec une grille en pixels, pour relever des positions à l'œil.

  python scripts/grille.py plan.png x0 y0 x1 y1 [zoom] [sortie.png]

Lignes fines tous les 10 px, épaisses et numérotées tous les 50 px (rouge en x, bleu en y), en pixels de l'image
d'origine. Les images sont écrites à côté du plan. Sans coordonnées (python scripts/grille.py plan.png), affiche la taille de l'image et produit la grille
de l'image entière en zoom 2.
"""
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from PIL import Image, ImageDraw


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    im0 = Image.open(src).convert("RGB")
    if len(sys.argv) < 6:
        x0, y0, (x1, y1), k, out = 0, 0, im0.size, 2, os.path.join(os.path.dirname(os.path.abspath(src)), "grille_plan.png")
        print("image", im0.size[0], "x", im0.size[1], "px")
    else:
        x0, y0, x1, y1 = map(int, sys.argv[2:6])
        k = int(sys.argv[6]) if len(sys.argv) > 6 else 3
        out = sys.argv[7] if len(sys.argv) > 7 else os.path.join(os.path.dirname(os.path.abspath(src)), f"grille_{x0}_{y0}_{x1}_{y1}.png")
    im = im0.crop((x0, y0, x1, y1))
    im = im.resize((im.width * k, im.height * k), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for v in range(x0 - x0 % 10 + 10, x1, 10):
        X = (v - x0) * k
        d.line([(X, 0), (X, im.height)], fill=(255, 0, 0) if v % 50 == 0 else (255, 190, 190), width=1)
        if v % 50 == 0:
            d.text((X + 2, 2), str(v), fill=(200, 0, 0))
    for v in range(y0 - y0 % 10 + 10, y1, 10):
        Y = (v - y0) * k
        d.line([(0, Y), (im.width, Y)], fill=(0, 0, 255) if v % 50 == 0 else (190, 190, 255), width=1)
        if v % 50 == 0:
            d.text((2, Y + 2), str(v), fill=(0, 0, 200))
    im.save(out)
    print(out)


if __name__ == "__main__":
    main()
