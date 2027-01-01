# De app

Open een terminal in de map `OAK-D-3D-scanner` en start de app:

::::{tab-set}
:sync-group: systeem

:::{tab-item} Linux
:sync: linux

```bash
./start.sh
```

Met `./start.sh --snelkoppeling` komt de app in het programmamenu.
:::

:::{tab-item} Windows
:sync: windows

Dubbelklik op `start.bat`, of typ dit in de Opdrachtprompt:

```bat
start.bat
```

Laat het zwarte venster open staan zolang je de app gebruikt. Zo maak je een
[snelkoppeling op het bureaublad](#windows-snelkoppeling).
:::
::::

De app opent in een eigen venster of in je browser. Hij draait alleen op je eigen computer en is niet
bereikbaar vanaf het netwerk.

Staat er nog een tabblad of venster van de app open van de vorige keer, dan gebruikt de app dat en opent hij geen nieuw.
De pagina maakt vanzelf weer verbinding. Een webpagina kan zichzelf niet naar voren halen: zoek het tabblad met een
stip (●) voor de naam.

## Een scan maken

1. Kies **Object scannen** of **Ruimte scannen** en daarna de manier van scannen.
2. Klik op **Camera starten**. Bovenin staat steeds wat je moet doen.
3. Start de opname met de knop of de **spatiebalk**.
4. Klik op **Klaar, maak het model**. Het rekenen duurt enkele minuten.

![Voorbereiden van een scan op het draaiplateau](../../images/app_voorbereiden.png)

![Tijdens de opname, met het schijfje rechtsonder](../../images/app_opname.png)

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

1. Kopieer in de map `workspace` het bestand `web/talen/en.json` naar bijvoorbeeld `web/talen/de.json`.
2. Pas `naam` en `opmaak` aan en vertaal de tekst rechts van elke dubbele punt. Laat woorden tussen
   accolades staan, zoals `{n}`.
3. Controleer het met `python test_talen.py`.
