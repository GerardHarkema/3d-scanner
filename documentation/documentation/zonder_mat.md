# Object zonder mat

Handig als je geen printer hebt. De software volgt herkenbare punten in het beeld en gebruikt de
bewegingssensor (IMU) van de camera. Deze manier is minder nauwkeurig dan scannen met een mat.

1. Leg een krant of ander druk bedrukt papier plat neer, ongeveer 60 × 60 cm, en zet het object erop.
2. Kies in de app **Object scannen** en dan **Zonder mat**.
3. Richt schuin van boven op het object en start de opname.
4. Loop drie hele rondes: laag, schuin en hoog. Eindig waar je begon.
5. Zie je *Spoor kwijt*, ga dan terug naar een standpunt waar je net was.

Een OAK-D Lite zonder IMU werkt ook, maar is gevoeliger voor snelle bewegingen.

## Met losse opdrachten

Geef de opdrachten in de map `workspace`, met de Python-omgeving aan.

```bash
python scannen_vrij.py mijn_object
python reconstrueer_vrij.py mijn_object
```
