# 3D-scanner

Handscanner in Python voor de OAK-D Lite. Scant objecten tot 30 × 30 × 30 cm en maakt er een
gesloten STL van, met maten in mm. Het object staat op een geprinte markermat en jij loopt er
met de camera omheen. Het kan ook zonder mat, op een ondergrond met patroon zoals een krant.

## Handleiding

Installeren, de mat printen, de camera testen en scannen staat stap voor stap in de
[handleiding](HANDLEIDING.md).

## Scripts

| Bestand | Wat het doet |
|---|---|
| `markermat.py` | Maakt de PDF van de markermat om te printen |
| `cameratest.py` | Controleert de camera en de nauwkeurigheid van de diepte |
| `scannen.py` | Neemt een scan op |
| `reconstrueer.py` | Maakt van een opname een STL |
| `test_simulatie.py` | Test de hele keten zonder camera |
| `scannen_vrij.py` | Neemt een scan op zonder markermat, met IMU |
| `reconstrueer_vrij.py` | Maakt van een opname zonder markermat een STL |
| `test_simulatie_vrij.py` | Test de variant zonder markermat, zonder camera |
| `mat.py`, `oakd.py` | Hulpmodules voor de markermat en de camera |
| `volgen.py`, `tafel.py` | Hulpmodules voor de variant zonder markermat |

## Stand van zaken

Getest met een gesimuleerde scan, nog niet met een echte camera.

## Licentie

© 2026 Gerard Harkema

Dit project valt onder de licentie
[Creative Commons Naamsvermelding 4.0 Internationaal (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.nl).
Je mag het gebruiken, delen en aanpassen, ook commercieel, zolang je de maker noemt, naar de
licentie verwijst en aangeeft wat je hebt veranderd. De volledige tekst
staat in [LICENSE](LICENSE).
