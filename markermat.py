#!/usr/bin/env python3
"""Maakt een PDF van de markermat om op A4 te printen (100 %, liggend). Met --plato voor een draaiplateau."""
import argparse

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from mat import DICT, MARKER, Mat, PER_VEL, PLATO, Plato, VEL_B, VEL_H

DPI = 300


def px(mm):
    return int(round(mm * DPI / 25.4))


def teken_vel(mat, vel):
    im = Image.new("L", (px(VEL_B), px(VEL_H)), 255)
    d = ImageDraw.Draw(im)
    for nr in range(PER_VEL):
        x, y = mat.hoeken_op_vel(nr)[0]                      # linksboven
        zijde = px(MARKER)
        m = cv2.aruco.generateImageMarker(DICT, vel * PER_VEL + nr, zijde)
        im.paste(Image.fromarray(np.asarray(m)), (px(x + VEL_B / 2), px(VEL_H / 2 - y)))
    r, k = divmod(vel, mat.kolommen)
    f = ImageFont.load_default(size=px(4))
    d.text((px(20), px(189)), f"Vel {vel + 1}: rij {r + 1} van boven, kolom {k + 1} van links",
           fill=0, font=f)
    # controleliniaal van precies 100 mm
    x0, y0 = 170, 193
    d.line([(px(x0), px(y0)), (px(x0 + 100), px(y0))], fill=0, width=3)
    for i in range(11):
        d.line([(px(x0 + 10 * i), px(y0 - 2)), (px(x0 + 10 * i), px(y0))], fill=0, width=3)
    d.text((px(x0 - 32), px(189)), "100 mm:", fill=0, font=f)
    return im


def teken_helft(mat, vel):
    """Halve schijf voor het draaiplateau. De naad ligt 45 mm boven de onderrand van het papier."""
    def p(x, y):
        return px(VEL_B / 2 + x), px(VEL_H - 45 - y)
    im = Image.new("L", (px(VEL_B), px(VEL_H)), 255)
    d = ImageDraw.Draw(im)
    r = PLATO / 2
    d.arc([p(-r, r), p(r, -r)], 180, 360, fill=150, width=3)
    d.line([p(-r, 0), p(r, 0)], fill=150, width=3)
    for q in (15, 30, 45):                                    # hulpcirkels om het object te centreren
        d.arc([p(-q, q), p(q, -q)], 180, 360, fill=190, width=2)
    d.line([p(0, 0), p(0, 45)], fill=190, width=2)
    blad = np.array(im)
    for nr in range(mat.per_vel):
        hoek = mat.hoeken_op_vel(nr)
        n = 6 * round(np.linalg.norm(hoek[1] - hoek[0]) * DPI / 25.4 / 6)
        m = cv2.copyMakeBorder(cv2.aruco.generateImageMarker(mat.dict, mat.eerste + vel * mat.per_vel + nr, n),
                               2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
        bron = np.float32([[2, 2], [n + 2, 2], [n + 2, n + 2]]) - 0.5
        doel = np.float32([((VEL_B / 2 + x) * DPI / 25.4 - 0.5, (VEL_H - 45 - y) * DPI / 25.4 - 0.5)
                           for x, y in hoek[:3]])
        blad = np.minimum(blad, cv2.warpAffine(m, cv2.getAffineTransform(bron, doel), blad.shape[::-1],
                                               flags=cv2.INTER_LINEAR, borderValue=255))
    im = Image.fromarray(blad)
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=px(4))
    a, b = mat.meet[0] / 2, mat.meet[1]
    for x in (-a, a):
        d.line([p(x, 0), p(x, 7)], fill=0, width=3)
        d.text(p(x - np.sign(x) * 4, 7), "A", fill=0, font=f, anchor="mt")
    d.line([p(-5, b), p(5, b)], fill=0, width=3)
    d.text(p(0, b - 1.5), "B", fill=0, font=f, anchor="mt")
    teken_graden(d, p, vel)
    d.text(p(0, -5), f"Draaiplateau {PLATO:.0f} mm, helft {vel + 1} van 2. Print op 100 %. Knip langs de grijze lijn "
           "en leg de rechte kanten tegen elkaar.", fill=0, font=f, anchor="mt")
    d.text(p(0, -12), f"Nameten: A tot A hoort {mat.meet[0]:.0f} mm te zijn, van de rechte kant tot B {b:.0f} mm.",
           fill=0, font=f, anchor="mt")
    return im


def teken_graden(d, p, vel):
    """Gradenverdeling langs de rand, smal genoeg om een witte rand om de markers te laten, en een wijzer."""
    r = PLATO / 2

    def op(straal, hoek):
        a = np.radians(hoek)
        return p(straal * np.cos(a), straal * np.sin(a))
    klein, groot = ImageFont.load_default(size=px(2.6)), ImageFont.load_default(size=px(4))
    for h in range(181):
        lengte, dik = (2.6, 7) if h % 10 == 0 else (1.8, 4) if h % 5 == 0 else (1.0, 2)
        d.line([op(r, h), op(r - lengte, h)], fill=0, width=dik)
    for h in range(0, 180, 30):                               # tussen de markers is plaats voor een getal
        # bij 0 en 90 graden staan al maatstreepjes, daar schuift het getal opzij
        x, y = p(r - 15.5, 5.5) if h == 0 else op(r - 6.5, h + (4.3 if h == 90 else 0))
        tekst = Image.new("L", (px(12), px(6)), 255)
        ImageDraw.Draw(tekst).text((px(6), px(3)), f"{h + 180 * vel}°", fill=0, font=klein, anchor="mm")
        q = tekst.rotate(h - 90 if h else 0, expand=True, fillcolor=255, resample=Image.BICUBIC)
        d._image.paste(0, (x - q.width // 2, y - q.height // 2), Image.eval(q, lambda v: 255 - v))
    if vel == 0:                                              # losse wijzer voor naast het plateau
        x, y = -95, -24
        d.polygon([p(x, y + 5), p(x - 5, y - 5), p(x + 5, y - 5)], fill=0)
        d.rectangle([p(x - 9, y + 6), p(x + 9, y - 10)], outline=150, width=2)
        d.text(p(x + 13, y - 2), "Wijzer: knip uit en plak hem op de tafel, met de punt tegen de rand van het plateau.",
               fill=0, font=groot, anchor="lm")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kolommen", type=int, default=2, help="vellen naast elkaar")
    ap.add_argument("--rijen", type=int, default=3, help="vellen boven elkaar")
    ap.add_argument("--plato", action="store_true", help=f"ronde mat voor een draaiplateau van {PLATO:.0f} mm")
    ap.add_argument("-o", "--uit")
    a = ap.parse_args()
    a.uit = a.uit or ("draaiplateau.pdf" if a.plato else "markermat.pdf")
    mat = Plato() if a.plato else Mat(a.kolommen, a.rijen)
    vellen = [(teken_helft if a.plato else teken_vel)(mat, v) for v in range(mat.vellen)]
    vellen[0].save(a.uit, save_all=True, append_images=vellen[1:], resolution=DPI)
    print(f"{a.uit}: 2 helften, samen {PLATO:.0f} mm rond" if a.plato else f"{a.uit}: {mat.vellen} vellen, samen "
          f"{mat.kolommen * VEL_B:.0f} x {mat.rijen * VEL_H:.0f} mm")
