# OAK-D 3D-scanner

*[Nederlands](#nederlands)*

**📖 Documentation: [mechatorium.github.io/OAK-D-3D-scanner](https://mechatorium.github.io/OAK-D-3D-scanner/)**

3D scanner in Python for the OAK-D (Lite), with one app for everything. The app is
available in English and Dutch; choose the language at the bottom left.

- **Objects** up to 30 × 30 × 30 cm, as a closed STL with dimensions in mm.
- **Rooms**, as a 3D model (PLY and STL) and as a floor plan with dimensions (PDF and FreeCAD).

An object stands on a printed marker mat and you walk around it with the camera. A small object can also
go on a 260 mm turntable, or you can scan without a mat on a patterned surface such as a newspaper.

## Getting started

The [documentation](https://mechatorium.github.io/OAK-D-3D-scanner/) explains step by step how to install, print the mat, test the camera
and scan. The same explanation is available in a single file: the [manual](MANUAL.md).

The camera software is installed along with the scanner. Luxonis also has its own instructions for
[installing DepthAI v3](https://docs.luxonis.com/software-v3/depthai/) and
[connecting the camera over USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide).

On Linux, get the code and start the app like this:

```bash
git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
cd OAK-D-3D-scanner
./start.sh
```

On Windows, double-click `start.bat`. The first time, the start script creates a Python environment and installs all
packages. Linux also needs [access to the camera](https://mechatorium.github.io/OAK-D-3D-scanner/documentation/installatie.html) once.

## Status

- **Objects:** tested with simulations and with real recordings, on the marker mat and on the turntable.
- **Rooms:** tested with a simulated room, not yet with a real camera.
- **Systems:** works on Linux and Windows.

## Folders

| Folder or file | Contents |
|---|---|
| `start.sh`, `start.bat` | Start the app on Linux and Windows, and install it first if needed |
| `workspace/` | All software, the printable mats and your own scans |
| `documentation/` | The source of the documentation site, in English and Dutch |

## Scripts in `workspace`

The names, options and messages of the separate scripts are in Dutch.

| File | What it does |
|---|---|
| `app.py`, `web/` | The app: scan, build models and view results |
| `web/talen/`, `taal.py` | The languages of the app, see *Adding a language* in `MANUAL.md` |
| `scannen.py`, `reconstrueer.py` | Record a scan and turn it into an STL |
| `hoog.py` | High-resolution scanning with the colour camera above the turntable |
| `scannen_vrij.py`, `reconstrueer_vrij.py` | The same without a marker mat, using the IMU |
| `ruimte_scannen.py`, `ruimte_model.py` | Record a room and turn it into a 3D model and floor plan |
| `markermat.py`, `markermat.pdf`, `draaiplateau.pdf` | The printable mats, for objects and for the turntable |
| `matkalibratie.py` | Stores the measured size of the printed mat |
| `cameratest.py` | Checks the camera and the accuracy of the depth |
| `meerbeeld.py` | Computes the shape from images taken from different positions |
| `mat.py`, `oakd.py`, `volgen.py`, `tafel.py`, `ruimte_*.py` | Helper modules |
| `test_*.py` | Tests that work without a camera |

## Support this project

If this scanner is useful to you, you can buy me a coffee:

<a href="https://buymeacoffee.com/gerardanneb"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="45"></a>

## Licence

© 2026 Mechatorium. Author: Gerard Harkema.

- **Software:** [MIT](LICENSE).
- **Documentation and manuals:** [Creative Commons Attribution 4.0 (CC BY 4.0)](documentation/LICENSE).
- The 3D viewer uses [three.js](https://threejs.org) (MIT, see `workspace/web/lib/three-LICENSE.txt`).

## Nederlands

**📖 Documentatie: [mechatorium.github.io/OAK-D-3D-scanner/nl](https://mechatorium.github.io/OAK-D-3D-scanner/nl/)**

Scanner in Python voor de OAK-D (Lite), met één app voor alles. De app is er in het Nederlands
en Engels; de taal kies je linksonder.

- **Objecten** tot 30 × 30 × 30 cm, als gesloten STL met maten in mm.
- **Ruimtes**, als 3D-model (PLY en STL) en als plattegrond met maten (PDF en FreeCAD).

Een object staat op een geprinte markermat en jij loopt er
met de camera omheen. Een klein object kan ook op een draaiplateau van 260 mm. Het kan ook zonder mat, op een ondergrond met patroon zoals een krant.

### Handleiding

Installeren, de mat printen, de camera testen en scannen staat stap voor stap in de
[documentatie](https://mechatorium.github.io/OAK-D-3D-scanner/nl/), in het Nederlands en Engels.
Dezelfde uitleg staat ook in één bestand: de [handleiding](HANDLEIDING.md) en de [English manual](MANUAL.md).

De camerasoftware wordt samen met de scanner geïnstalleerd. Luxonis heeft zelf ook uitleg (in het Engels) over
[DepthAI v3 installeren](https://docs.luxonis.com/software-v3/depthai/) en
[de camera aansluiten via USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide).

Op Linux haal je de code op en start je de app zo:

```bash
git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
cd OAK-D-3D-scanner
./start.sh
```

Op Windows dubbelklik je op `start.bat`. De eerste keer maakt het startscript een Python-omgeving en installeert het alle
pakketten. Op Linux moet je ook één keer [toegang geven tot de camera](https://mechatorium.github.io/OAK-D-3D-scanner/nl/documentation/installatie.html).

### Mappen

| Map of bestand | Inhoud |
|---|---|
| `start.sh`, `start.bat` | Starten de app op Linux en Windows, en installeren hem eerst als dat nodig is |
| `workspace/` | Alle software, de matten om te printen en je eigen scans |
| `documentation/` | De bron van de documentatiesite |

### Stand van zaken

- **Objecten:** getest met simulaties en met echte opnames, op de markermat en op het draaiplateau.
- **Ruimtes:** getest met een nagebootste kamer, nog niet met een echte camera.
- **Systemen:** werkt op Linux en Windows.

### Licentie

© 2026 Mechatorium. Auteur: Gerard Harkema.

De software valt onder de [MIT-licentie](LICENSE). De documentatie en handleidingen vallen onder
[Creative Commons Naamsvermelding 4.0 (CC BY 4.0)](documentation/LICENSE).
