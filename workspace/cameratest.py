#!/usr/bin/env python3
"""Controleert de camera, en met de mat in beeld ook de nauwkeurigheid van de diepte."""
import argparse

import cv2
import numpy as np

from mat import Mat, Plato, bepaal_pose, detecteer, laad_schaal, maak_detector, marker_dieptes
from oakd import LINKS, Camera, KleurCamera


def test_hoog(mat):
    """Laat zien of de kleurencamera op deze afstand scherp genoeg is."""
    from hoog import randbreedte, zoek_markers, zoek_pose
    with KleurCamera() as cam:
        print("USB:         ", cam.device.getUsbSpeed().name)
        for _ in range(25):                                   # belichting en scherpstelling laten instellen
            grijs, _, K = cam.lees()
        lens, autofocus = cam.lens, cam.autofocus
    print(f"Beeld:        {grijs.shape[1]} x {grijs.shape[0]} pixels")
    print(f"Scherpstelling: {f'automatisch, stand {lens}' if autofocus else 'vast'}")
    cv2.imwrite("cameratest_hoog.jpg", grijs, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print("Beeld opgeslagen als cameratest_hoog.jpg")
    ids, hoeken = zoek_markers(maak_detector(mat), grijs, mat)
    pose = zoek_pose(ids, hoeken, K, cam.vervorming, mat, grijs.shape[1])[0]
    rand = randbreedte(grijs, hoeken)
    if pose is None or rand is None:
        print("LET OP: de mat is niet herkend. Richt de camera van ongeveer 30 cm op het plateau.")
        return
    afstand = np.linalg.norm(pose.camera)
    print(f"Afstand:      {afstand:.0f} mm, één pixel is {afstand / K[0, 0]:.2f} mm")
    print(f"Scherp tot:   {rand * afstand / K[0, 0]:.2f} mm (markerranden zijn {rand:.1f} pixels breed)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kolommen", type=int, default=2)
    ap.add_argument("--rijen", type=int, default=3)
    ap.add_argument("--dichtbij", action="store_true")
    ap.add_argument("--plato", action="store_true", help="test met de ronde mat van het draaiplateau")
    ap.add_argument("--hoog", action="store_true", help="test de kleurencamera op volle resolutie, boven het plateau")
    a = ap.parse_args()
    if a.hoog:
        return test_hoog(Plato(schaal=laad_schaal("plato")))
    mat = Plato(schaal=laad_schaal("plato")) if a.plato else Mat(a.kolommen, a.rijen, schaal=laad_schaal())
    det = maak_detector(mat)

    with Camera(dichtbij=a.dichtbij or a.plato) as cam:
        dev = cam.device
        print("Camera:   ", dev.getDeviceName(), "/", dev.getProductName())
        print("USB:      ", dev.getUsbSpeed().name)
        print("IMU:      ", dev.getConnectedIMU() or "geen", "(niet nodig voor deze scanner)")
        print("Sensoren: ", {str(k).split(".")[-1]: v for k, v in dev.getCameraSensorNames().items()})
        for _ in range(20):                                   # belichting laten instellen
            cam.lees()
        paren, vulling, posities = [], [], 0
        for _ in range(40):
            grijs, diepte, K = cam.lees()
            vulling.append((diepte > 0).mean())
            pose = bepaal_pose(*detecteer(det, grijs, mat), K, mat)
            if pose is not None:
                posities += 1
                paren.append(marker_dieptes(pose, diepte, mat))
        f_cal = dev.readCalibration().getCameraIntrinsics(LINKS, 640, 480)[0][0]

    print(f"Brandpunt: {K[0, 0]:.1f} px (fabriekskalibratie linkercamera: {f_cal:.1f} px)")
    print(f"Diepte:    {100 * np.mean(vulling):.0f} % van het beeld heeft een meting")
    kleur = cv2.applyColorMap(cv2.convertScaleAbs(diepte, alpha=255 / 1200), cv2.COLORMAP_JET)
    kleur[diepte == 0] = 0
    cv2.imwrite("cameratest.png", np.hstack([cv2.cvtColor(grijs, cv2.COLOR_GRAY2BGR), kleur]))
    print("Beeld opgeslagen als cameratest.png")

    paren = np.vstack(paren) if paren else np.empty((0, 2))
    if len(paren) < 50:
        print("LET OP: te weinig markers met diepte. Richt de camera van ongeveer 50 cm op de mat.")
        return
    fout = paren[:, 1] - paren[:, 0]
    print(f"Mat herkend in {posities} van 40 beelden, afstand {np.median(paren[:, 0]):.0f} mm")
    print(f"Dieptefout: gemiddeld {np.median(fout):+.1f} mm, spreiding {np.std(fout):.1f} mm")
    rel = abs(np.median(fout)) / np.median(paren[:, 0])
    if rel > 0.04:
        print("LET OP: afwijking boven 4 %. Meet de mat na met: python matkalibratie.py")
    else:
        print("OK: een kleine vaste afwijking wordt bij het reconstrueren automatisch gecorrigeerd.")


if __name__ == "__main__":
    main()
