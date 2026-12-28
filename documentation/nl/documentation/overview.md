# Inleiding

Met deze scanner maak je 3D-modellen met een Luxonis OAK-D- of OAK-D Lite-camera. De software is geschreven
in Python en is gemaakt en getest op Linux. Hij is ook op [Windows](installatie.md) te installeren. Alles werkt vanuit één app, die je bedient in het Nederlands of Engels.

## Wat kun je scannen?

| Wat | Manier | Resultaat |
|---|---|---|
| Klein object, tot ongeveer 17 cm | [Op een draaiplateau](draaiplateau.md) | STL, het meeste detail |
| Object tot 30 × 30 × 30 cm | [Met markermat](markermat.md) | STL |
| Object, zonder printer | [Zonder mat](zonder_mat.md) | STL, minder nauwkeurig |
| Kamer | [Ruimte scannen](ruimte.md) | PLY, STL en plattegrond in PDF |

## Wat heb je nodig?

- Een OAK-D of OAK-D Lite met een USB 3-kabel.
- Een computer met Linux of Windows (64-bit) en Python 3.10 tot en met 3.14.
- Een printer voor de markermat. De mat vertelt de software waar de camera staat.
- Voor kleine objecten: een draaiplateau van 260 mm en een statief.
- Twee lampen met zacht licht.

## Snel beginnen

1. [Installeer de software](installatie.md).
2. Print de mat voor jouw manier van scannen, plak hem vlak op en [meet hem na](#mat-kalibreren).
3. Bouw [de ideale opstelling](opstelling.md).
4. Start de app met `python app.py` in de map `workspace` en volg de stappen op het scherm.
