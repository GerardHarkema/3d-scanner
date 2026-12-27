# Installatie

De stappen zijn voor Linux.

1. Haal de code op:

   ```bash
   git clone https://github.com/GerardHarkema/3d-scanner.git
   cd 3d-scanner
   ```

2. Geef je gebruiker toegang tot de camera. Dit is één keer nodig:

   ```bash
   echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
   sudo udevadm control --reload-rules && sudo udevadm trigger
   ```

3. Maak een Python-omgeving en installeer de pakketten:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. Sluit de camera opnieuw aan, op een USB 3-poort.

## Camera testen

```bash
python cameratest.py            # met de markermat in beeld, van ongeveer 50 cm
python cameratest.py --hoog     # kleurencamera boven het draaiplateau, van ongeveer 30 cm
```

De eerste test laat zien of de mat herkend wordt en hoeveel de gemeten diepte afwijkt. De tweede meet hoe
scherp de kleurencamera is en bewaart een foto als `cameratest_hoog.jpg`.

## Testen zonder camera

Deze tests bootsen een complete scan na en vergelijken het model met de echte vorm.

```bash
pip install open3d
python test_simulatie_plato.py --hoog    # draaiplateau, hoge resolutie
python test_simulatie_plato.py           # draaiplateau, gewone resolutie
python test_simulatie.py                 # markermat
python test_simulatie_vrij.py            # zonder mat
python test_simulatie_ruimte.py          # kamer
```
