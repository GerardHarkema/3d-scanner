# Installatie

Je hebt Python 3.10 tot en met 3.14 nodig. Kies je systeem:

::::{tab-set}
:sync-group: systeem

:::{tab-item} Linux
:sync: linux

1. Haal de code op:

   ```bash
   git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
   cd OAK-D-3D-scanner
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
   pip install -r workspace/requirements.txt
   ```

4. Sluit de camera opnieuw aan, op een USB 3-poort.
:::

:::{tab-item} Windows
:sync: windows

**Nog niet op een echte Windows-computer getest.** Alle pakketten zijn er voor 64-bit Windows, maar de
scanner zelf is alleen op Linux gebruikt.

1. Installeer de [Python install manager](https://www.python.org/downloads/windows/). Open daarna de
   **Opdrachtprompt** (zoek in het startmenu op `cmd`) en installeer Python 3.13:

   ```bat
   py install 3.13
   ```

2. Open [de code op GitHub](https://github.com/Mechatorium/OAK-D-3D-scanner), kies **Code** en **Download ZIP**, en
   pak het bestand uit. Kies een korte map zonder accenten of andere bijzondere tekens, zoals `C:\3d-scanner`.
   In die map moet de map `workspace` direct te zien zijn.

3. Maak een Python-omgeving en installeer de pakketten:

   ```bat
   cd /d C:\3d-scanner
   py -V:3.13 -m venv .venv
   .venv\Scripts\activate
   pip install -r workspace\requirements.txt
   ```

4. Sluit de camera aan op een USB 3-poort. De udev-regel van Linux is op Windows niet nodig.
:::
::::

## Camerasoftware van Luxonis

De stap met `pip install` hierboven installeert ook de camerasoftware, DepthAI v3. Voor de scanner hoef je
verder niets te installeren. Luxonis, de maker van de camera, heeft zelf ook uitleg (in het Engels):

- [DepthAI v3 installeren](https://docs.luxonis.com/software-v3/depthai/) op Linux en Windows.
- [De camera aansluiten via USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide): toegang op Linux, de juiste kabel, en wat je doet als
  de camera niet wordt gevonden of wegvalt.
- [OAK Viewer](https://docs.luxonis.com/software-v3/depthai/tools/oak-viewer): een optioneel programma voor Linux en Windows om het camerabeeld te bekijken
  en te controleren of de camera werkt. Sluit het af voordat je de scanner start.

Gebruik de pagina's over DepthAI **v3**. Oudere pagina's van Luxonis gaan over v2, en dat werkt niet met deze scanner.

## Camera testen

Zet eerst de Python-omgeving aan, zoals bij het installeren, en ga naar de map met de software.

```bash
cd workspace
python cameratest.py            # met de markermat in beeld, van ongeveer 50 cm
python cameratest.py --hoog     # kleurencamera boven het draaiplateau, van ongeveer 30 cm
```

De eerste test laat zien of de mat herkend wordt en hoeveel de gemeten diepte afwijkt. De tweede meet hoe
scherp de kleurencamera is en bewaart een foto als `cameratest_hoog.jpg`.

## Testen zonder camera

Deze tests bootsen een complete scan na en vergelijken het model met de echte vorm. Geef ze ook in de map
`workspace`.

```bash
pip install open3d                       # alleen nodig voor deze tests
python test_simulatie_plato.py --hoog    # draaiplateau, hoge resolutie
python test_simulatie_plato.py           # draaiplateau, gewone resolutie
python test_simulatie.py                 # markermat
python test_simulatie_vrij.py            # zonder mat
python test_simulatie_ruimte.py          # kamer
```

(windows-snelkoppeling)=
## Snelkoppeling op Windows

1. Klik met rechts op het bureaublad en kies **Nieuw** en **Snelkoppeling**.
2. Vul als locatie in: `C:\3d-scanner\.venv\Scripts\python.exe C:\3d-scanner\workspace\app.py`
3. Geef hem de naam *3D-scanner*.

De optie `--snelkoppeling` van `app.py` werkt alleen op Linux.
