# OAK-D 3D-scanner

*[English](#english)*

**📖 Documentatie: [mechatorium.github.io/OAK-D-3D-scanner](https://mechatorium.github.io/OAK-D-3D-scanner/)**

Scanner in Python voor de OAK-D (Lite), met één app voor alles.

- **Objecten** tot 30 × 30 × 30 cm, als gesloten STL met maten in mm.
- **Ruimtes**, als 3D-model (PLY en STL) en als plattegrond met maten (PDF).

Een object staat op een geprinte markermat en jij loopt er
met de camera omheen. Een klein object kan ook op een draaiplateau van 260 mm. Het kan ook zonder mat, op een ondergrond met patroon zoals een krant.

## Handleiding

Installeren, de mat printen, de camera testen en scannen staat stap voor stap in de
[documentatie](https://mechatorium.github.io/OAK-D-3D-scanner/), in het Nederlands en Engels.
Dezelfde uitleg staat ook in één bestand: de [handleiding](HANDLEIDING.md) en de [English manual](MANUAL.md).

Is alles geïnstalleerd, dan start je de app zo:

```bash
source .venv/bin/activate
cd workspace
python app.py
```

## Mappen

| Map | Inhoud |
|---|---|
| `workspace/` | Alle software, de matten om te printen en je eigen scans |
| `documentation/` | De bron van de documentatiesite |

## Scripts in `workspace`

| Bestand | Wat het doet |
|---|---|
| `app.py`, `web/` | De app: scannen, modellen maken en resultaten bekijken |
| `web/talen/`, `taal.py` | De talen van de app, zie *Een taal toevoegen* in `HANDLEIDING.md` |
| `test_talen.py` | Controleert of elke taal compleet is |
| `ruimte_scannen.py` | Neemt een scan van een kamer op |
| `ruimte_model.py` | Maakt van een kamerscan een 3D-model en een plattegrond |
| `test_simulatie_ruimte.py` | Test de ruimtescanner zonder camera |
| `ruimte_camera.py`, `ruimte_volgen.py`, `ruimte_plattegrond.py` | Hulpmodules voor de ruimtescanner |
| `markermat.py` | Maakt de PDF van de markermat om te printen |
| `hoog.py` | Scannen op hoge resolutie, met de kleurencamera boven het draaiplateau |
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

## English

3D scanner in Python for the OAK-D (Lite), with one app for everything. The app is
available in Dutch and English; choose the language at the bottom left.

- **Objects** up to 30 × 30 × 30 cm, as a closed STL with dimensions in mm.
- **Rooms**, as a 3D model (PLY and STL) and as a floor plan with dimensions (PDF).

An object stands on a printed marker mat and you walk around it with the camera. A small object can also
go on a 260 mm turntable, or you can scan without a mat on a patterned surface such as a newspaper.

**📖 Documentation: [mechatorium.github.io/OAK-D-3D-scanner](https://mechatorium.github.io/OAK-D-3D-scanner/en/)**

All software is in the `workspace` folder. Start the app there with `python app.py`.

The [English manual](MANUAL.md) explains step by step how to install, print the mat, test the camera
and scan. Objects have been tested with simulations and real recordings on the marker mat; rooms only
with a simulated room so far. The licence is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

If this scanner is useful to you, you can buy me a coffee:

<a href="https://buymeacoffee.com/gerardanneb"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="45"></a>

## Steun dit project

Heb je iets aan deze scanner? Trakteer me dan op een kop koffie.

<a href="https://buymeacoffee.com/gerardanneb"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="45"></a>

## Licentie

De 3D-viewer gebruikt [three.js](https://threejs.org) (MIT, zie `workspace/web/lib/three-LICENSE.txt`).

© 2026 Gerard Harkema

Dit project valt onder de licentie
[Creative Commons Naamsvermelding 4.0 Internationaal (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.nl).
Je mag het gebruiken, delen en aanpassen, ook commercieel, zolang je de maker noemt, naar de
licentie verwijst en aangeeft wat je hebt veranderd. De volledige tekst
staat in [LICENSE](LICENSE).
