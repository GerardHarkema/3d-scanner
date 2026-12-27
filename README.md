# 3D-scanner

Scanner in Python voor de OAK-D (Lite), met één app voor alles: `python app.py`.

- **Objecten** tot 30 × 30 × 30 cm, als gesloten STL met maten in mm.
- **Ruimtes**, als 3D-model (PLY en STL) en als plattegrond met maten (PDF).

Een object staat op een geprinte markermat en jij loopt er
met de camera omheen. Een klein object kan ook op een draaiplateau van 260 mm. Het kan ook zonder mat, op een ondergrond met patroon zoals een krant.

## Handleiding

Installeren, de mat printen, de camera testen en scannen staat stap voor stap in de
[handleiding](HANDLEIDING.md).

## Scripts

| Bestand | Wat het doet |
|---|---|
| `app.py`, `web/` | De app: scannen, modellen maken en resultaten bekijken |
| `ruimte_scannen.py` | Neemt een scan van een kamer op |
| `ruimte_model.py` | Maakt van een kamerscan een 3D-model en een plattegrond |
| `test_simulatie_ruimte.py` | Test de ruimtescanner zonder camera |
| `ruimte_camera.py`, `ruimte_volgen.py`, `ruimte_plattegrond.py` | Hulpmodules voor de ruimtescanner |
| `markermat.py` | Maakt de PDF van de markermat om te printen |
| `draaiplateau.pdf` | Ronde mat voor een draaiplateau (maken: `markermat.py --plato`) |
| `matkalibratie.py` | Bewaart de nagemeten maten van de geprinte mat |
| `cameratest.py` | Controleert de camera en de nauwkeurigheid van de diepte |
| `scannen.py` | Neemt een scan op |
| `reconstrueer.py` | Maakt van een opname een STL |
| `test_simulatie.py` | Test de hele keten zonder camera |
| `test_simulatie_plato.py` | Test het scannen op een draaiplateau zonder camera |
| `scannen_vrij.py` | Neemt een scan op zonder markermat, met IMU |
| `reconstrueer_vrij.py` | Maakt van een opname zonder markermat een STL |
| `test_simulatie_vrij.py` | Test de variant zonder markermat, zonder camera |
| `meerbeeld.py` | Berekent de vorm uit beelden van verschillende standpunten |
| `mat.py`, `oakd.py` | Hulpmodules voor de markermat en de camera |
| `volgen.py`, `tafel.py` | Hulpmodules voor de variant zonder markermat |

## Stand van zaken

Objecten: getest met simulaties en met echte opnames op de markermat.
Ruimtes: getest met een nagebootste kamer, nog niet met een echte camera.

## Licentie

De 3D-viewer gebruikt [three.js](https://threejs.org) (MIT, zie `web/lib/three-LICENSE.txt`).

© 2026 Gerard Harkema

Dit project valt onder de licentie
[Creative Commons Naamsvermelding 4.0 Internationaal (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.nl).
Je mag het gebruiken, delen en aanpassen, ook commercieel, zolang je de maker noemt, naar de
licentie verwijst en aangeeft wat je hebt veranderd. De volledige tekst
staat in [LICENSE](LICENSE).
