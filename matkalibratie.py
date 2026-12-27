#!/usr/bin/env python3
"""Bewaart de nagemeten maten van de geprinte markermat, zodat de schaal van scans klopt.

Meet op een vel van zwarte rand tot zwarte rand:
  breedte  linkerrand van de eerste marker tot rechterrand van de vijfde (hoort 258 mm te zijn)
  hoogte   bovenrand van de bovenste marker tot onderrand van de onderste (hoort 150 mm te zijn)
Voor het draaiplateau (--plato) meet je op een helft:
  breedte  tussen de twee streepjes A (hoort 250 mm te zijn)
  hoogte   van de rechte kant tot streepje B (hoort 122 mm te zijn)
Zonder maten zie je de opgeslagen kalibratie.
"""
import argparse

from mat import bewaar_kalibratie, kalibratiebestand, laad_kalibratie, wis_kalibratie


def mm(tekst):
    return float(tekst.replace(",", "."))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("maten", type=mm, nargs="*", metavar="mm", help="breedte en hoogte in mm")
    ap.add_argument("--wis", action="store_true", help="verwijder de opgeslagen kalibratie")
    ap.add_argument("--plato", action="store_true", help="de ronde mat van het draaiplateau")
    a = ap.parse_args()
    soort = "plato" if a.plato else "mat"
    if a.wis:
        wis_kalibratie(soort)
    elif a.maten:
        if len(a.maten) != 2:
            ap.error("geef twee maten op: breedte en hoogte")
        try:
            bewaar_kalibratie(*a.maten, soort)
        except ValueError as e:
            ap.error(str(e))
    k = laad_kalibratie(soort)
    if not k:
        return print("De mat is niet gekalibreerd.")
    print(f"Mat: {k['breedte']:g} x {k['hoogte']:g} mm, dus geprint op {100 * k['schaal'][0]:.1f} % (breedte) "
          f"en {100 * k['schaal'][1]:.1f} % (hoogte)\nOpgeslagen in {kalibratiebestand(soort)}")


if __name__ == "__main__":
    main()
