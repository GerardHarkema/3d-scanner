# Handscanner met OAK-D Lite

Scant objecten tot 30 × 30 × 30 cm en maakt er een gesloten STL van, met maten in mm.
Het object staat op een geprinte markermat en jij loopt er met de camera omheen. De markers
vertellen de software waar de camera is. Een IMU is daarom niet nodig.

Er is ook een variant [zonder markermat, met IMU](#scannen-zonder-markermat).

| | Met markermat | Zonder markermat |
|---|---|---|
| Opnemen | `scannen.py` | `scannen_vrij.py` |
| STL maken | `reconstrueer.py` | `reconstrueer_vrij.py` |
| Nodig | geprinte mat | ondergrond met patroon, bijvoorbeeld een krant |
| Schaal | gecontroleerd met de liniaal op de mat | uit de fabriekskalibratie van de camera |
| Spoor kwijt | gaat vanzelf verder als de mat in beeld is | even terug naar een eerder standpunt |

Gebruik de mat als de maten moeten kloppen.

## 1. Installeren (Linux)

```bash
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Sluit de camera daarna opnieuw aan, het liefst op een USB 3-poort met een USB 3-kabel.

## 2. Mat maken

1. Print `markermat.pdf`: 6 vellen A4, liggend, op **100 %** (dus niet "passend maken").
2. Meet de liniaal op een vel. Die moet precies 100 mm zijn, want de mat bepaalt de schaal.
3. Plak de vellen met de papierranden tegen elkaar op een vlakke plaat: 2 naast elkaar en
   3 boven elkaar (59 × 63 cm). Op elk vel staat waar het hoort. Een kier of scheefstand van
   een paar millimeter meet de software zelf op, maar de mat moet wel echt vlak zijn.

Voor kleine objecten is een kleinere mat genoeg. Maak die met
`python markermat.py --kolommen 1 --rijen 2 -o klein.pdf` en geef `--kolommen 1 --rijen 2`
ook mee bij `cameratest.py` en `scannen.py`.

## 3. Camera testen

```bash
python cameratest.py
```

Houd de camera ongeveer 50 cm boven de lege mat. Je ziet of de mat herkend wordt en hoeveel
de gemeten diepte afwijkt.

## 4. Scannen

```bash
python scannen.py mijn_object
```

1. Zet het object midden op de mat, binnen de gele doos in beeld. Verplaats het daarna niet.
2. Druk op **spatie** en loop er rustig omheen, op 45 tot 80 cm afstand.
3. Maak drie rondes: laag, schuin en hoog. Het schijfje rechtsonder kleurt groen waar je
   genoeg beelden hebt. De buitenste ring is laag, het midden is van bovenaf.
4. Druk op **q** als je klaar bent. Met **r** begin je opnieuw.

Blauw in beeld betekent dat daar geen diepte gemeten wordt. Zorg voor veel licht.

## 5. STL maken

```bash
python reconstrueer.py mijn_object
```

Dit geeft `mijn_object.stl`. Handige opties:

- `--voxel 1.5`: fijner, maar langzamer. Kleiner dan 1,5 heeft met deze camera weinig zin.
- `--doos 150`: kleiner scanvolume voor een klein object.
- `--onderkant 6`: snijdt meer weg boven de tafel, als er stukjes mat aan het object zitten.

## Scannen zonder markermat

De software volgt herkenbare punten in het beeld en meet met de diepte hoe de camera beweegt.
De IMU meet hoe de camera draait en wat boven is. Achteraf worden alle beelden samen precies op
elkaar gelegd. Op een IMU alleen kan dit niet: die drift binnen enkele seconden weg.

Heeft jouw OAK-D Lite geen IMU (dat geldt voor de Kickstarter-uitvoering), dan werkt deze
variant ook, maar is hij gevoeliger voor snelle bewegingen. `cameratest.py` laat zien of er een
IMU in zit.

1. Leg een krant of ander druk bedrukt papier plat op tafel, ongeveer 60 × 60 cm, en zet het
   object erop. Verplaats daarna niets meer.
2. Start de opname:

   ```bash
   python scannen_vrij.py mijn_object
   ```

3. Richt schuin van boven op het object, zodat het midden in beeld staat en je rondom tafel ziet.
   Druk op **spatie**.
4. Loop rustig drie rondes: laag, schuin en hoog. Maak elke ronde helemaal af, want dan kan de
   software kleine fouten over de hele ronde verdelen.
5. Zie je "Spoor kwijt", ga dan terug naar een standpunt waar je net was, tot het beeld weer
   groen meldt. Druk op **q** als je klaar bent.
6. Maak de STL. Dit duurt een paar minuten:

   ```bash
   python reconstrueer_vrij.py mijn_object
   ```

De tafel en het object worden vanzelf gevonden. De opties `--voxel`, `--doos` en `--onderkant`
werken hetzelfde. Met `--zonder-imu` kun je de IMU uitzetten om te vergelijken.

## Goed om te weten

- **Egale, glanzende en doorzichtige objecten** lukken slecht, want de Lite heeft geen
  infraroodprojector. Plak er stukjes bedrukte tape op of gebruik mat krijt- of scanspray.
- **De onderkant** wordt niet gescand en is vlak dichtgemaakt.
- **Diepe holtes** die de camera niet ziet, worden opgevuld.
- **Kleine objecten:** met `scannen.py --dichtbij` mag je tot ongeveer 30 cm naderen.

## Testen zonder camera

`pip install open3d` en dan `python test_simulatie.py`. Dit simuleert een complete scan en
vergelijkt de STL met de echte vorm. Het duurt een paar minuten. `python test_simulatie_vrij.py`
doet hetzelfde voor de variant zonder mat.
