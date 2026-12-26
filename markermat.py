#!/usr/bin/env python3
"""Maakt een PDF van de markermat om op A4 te printen (100 %, liggend)."""
import argparse

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from mat import DICT, MARKER, Mat, PER_VEL, VEL_B, VEL_H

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


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kolommen", type=int, default=2, help="vellen naast elkaar")
    ap.add_argument("--rijen", type=int, default=3, help="vellen boven elkaar")
    ap.add_argument("-o", "--uit", default="markermat.pdf")
    a = ap.parse_args()
    mat = Mat(a.kolommen, a.rijen)
    vellen = [teken_vel(mat, v) for v in range(mat.vellen)]
    vellen[0].save(a.uit, save_all=True, append_images=vellen[1:], resolution=DPI)
    print(f"{a.uit}: {mat.vellen} vellen, samen "
          f"{mat.kolommen * VEL_B:.0f} x {mat.rijen * VEL_H:.0f} mm")
