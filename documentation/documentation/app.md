# De app

```bash
source .venv/bin/activate
python app.py
```

De app opent in een eigen venster. Hij draait alleen op je eigen computer en is niet bereikbaar vanaf het
netwerk. Met `python app.py --snelkoppeling` komt hij in het programmamenu van Linux.

## Een scan maken

1. Kies **Object scannen** of **Ruimte scannen** en daarna de manier van scannen.
2. Klik op **Camera starten**. Bovenin staat steeds wat je moet doen.
3. Start de opname met de knop of de **spatiebalk**.
4. Klik op **Klaar, maak het model**. Het rekenen duurt enkele minuten.

![Voorbereiden van een scan op het draaiplateau](../images/app_voorbereiden.png)

![Tijdens de opname, met het schijfje rechtsonder](../images/app_opname.png)

Het schijfje rechtsonder toont van bovenaf waar je al beelden hebt. De buitenste ring is de lage ronde, het
midden is de hoge. Groen is genoeg, geel is te weinig en grijs is nog niets.

## Het resultaat bekijken

- **3D-model:** slepen draait, scrollen zoomt en slepen met de rechtermuisknop schuift.
- **Meten:** klik twee punten aan voor de afstand.
- **Afsnijden op:** snijdt het model op een hoogte door, zodat je erin kijkt.
- **Beelden:** alle opgenomen foto's. Kijk hier als eerste als een model tegenvalt.
- **Opnieuw berekenen:** met meer detail, een ander scangebied of een andere onderkant.

Andere STL- en PLY-bestanden open je door ze in het venster te slepen.

## Taal

Linksonder kies je Nederlands of Engels. Een taal toevoegen doe je zo:

1. Kopieer `web/talen/en.json` naar bijvoorbeeld `web/talen/de.json`.
2. Pas `naam` en `opmaak` aan en vertaal de tekst rechts van elke dubbele punt. Laat woorden tussen
   accolades staan, zoals `{n}`.
3. Controleer het met `python test_talen.py`.
