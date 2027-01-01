# Hoe het werkt

## Van foto's naar model

1. **Positie bepalen.** De software herkent de markers en berekent daaruit waar de camera stond.
2. **Mat en lens kalibreren.** Uit alle beelden samen volgen de brandpuntsafstand, de lensvervorming en de
   ware ligging van elke marker, ook als het papier bobbelt.
3. **Vorm meten.** Elk beeld wordt vergeleken met beelden uit een iets andere richting. Hoe verder een punt
   verschuift, hoe dichterbij het is.
4. **Verfijnen.** Bij hoge resolutie wordt de diepte per pixel nog eens nauwkeurig bepaald.
5. **Samenvoegen.** Alle dieptekaarten komen samen in één volume. Het oppervlak daarvan wordt de STL.

De diepte die de camera zelf berekent is te grof voor kleine objecten, want de twee lenzen staan maar 75 mm uit
elkaar. Bij een afstand $Z$, brandpunt $f$, lensafstand $B$ en een meetfout van $\Delta d$ pixels is de fout:

$$
\Delta Z \approx \frac{Z^2}{f \cdot B} \, \Delta d
$$

Door beelden te vergelijken die verder uit elkaar gemaakt zijn, wordt $B$ groter en de fout kleiner.

## Nauwkeurigheid

Gemeten met nagebootste scans, dus onder ideale omstandigheden. Een echt object valt minder nauwkeurig uit.

| Manier | De helft van de punten binnen | 90 % van de punten binnen |
|---|---|---|
| Draaiplateau, hoge resolutie | 0,02 mm | 0,15 mm |
| Draaiplateau, gewone resolutie | 0,17 mm | 0,72 mm |
| Markermat (groter object) | 0,43 mm | 1,85 mm |

![Links tot rechts vijf aanzichten: boven gewone resolutie, onder hoge resolutie](../../images/vergelijking.png)

*Boven een nagebootst huisje op gewone resolutie. Onder hetzelfde huisje met ribbels van 1 mm, op hoge resolutie.*

## Bestanden

Alle software staat in de map `workspace`.

| Bestand | Wat het doet |
|---|---|
| `app.py`, `web/` | De app |
| `scannen.py`, `hoog.py` | Opnemen met een mat, en op hoge resolutie |
| `mat.py`, `markermat.py`, `matkalibratie.py` | Markers herkennen, mat printen en kalibreren |
| `reconstrueer.py`, `meerbeeld.py` | Van beelden naar STL |
| `scannen_vrij.py`, `reconstrueer_vrij.py`, `volgen.py`, `tafel.py` | Scannen zonder mat |
| `ruimte_*.py` | Ruimtescanner en plattegrond |
| `oakd.py`, `cameratest.py` | Aansturen en testen van de camera |
| `test_*.py` | Tests zonder camera |
