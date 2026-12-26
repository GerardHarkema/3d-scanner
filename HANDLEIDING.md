# Handscanner met OAK-D Lite

Scant objecten tot 30 × 30 × 30 cm en maakt er een gesloten STL van, met maten in mm.
Het object staat op een geprinte markermat en jij loopt er met de camera omheen. De markers
vertellen de software waar de camera is. Een IMU is daarom niet nodig.

## 1. Installeren (Linux)

```bash
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
python3 -m venv venv && source venv/bin/activate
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

## Goed om te weten

- **Egale, glanzende en doorzichtige objecten** lukken slecht, want de Lite heeft geen
  infraroodprojector. Plak er stukjes bedrukte tape op of gebruik mat krijt- of scanspray.
- **De onderkant** wordt niet gescand en is vlak dichtgemaakt.
- **Diepe holtes** die de camera niet ziet, worden opgevuld.
- **Kleine objecten:** met `scannen.py --dichtbij` mag je tot ongeveer 30 cm naderen.

## Testen zonder camera

`pip install open3d` en dan `python test_simulatie.py`. Dit simuleert een complete scan en
vergelijkt de STL met de echte vorm. Het duurt een paar minuten.
