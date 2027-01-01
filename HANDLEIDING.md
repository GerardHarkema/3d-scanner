# 3D-scanner met OAK-D (Lite)

*[English manual](MANUAL.md)*

Scant objecten tot 30 × 30 × 30 cm en hele kamers.

## De app

Voer in de map `OAK-D-3D-scanner` op Linux `./start.sh` uit, of dubbelklik op Windows op `start.bat`. De eerste keer maakt
het script een Python-omgeving en installeert het de pakketten. Geef op Linux eerst je gebruiker toegang tot de camera,
zie [Installeren](#1-installeren).

De app opent in een eigen venster. Kies **Object scannen** of **Ruimte scannen** en volg de stappen
op het scherm. Na **Klaar, maak het model** rekent de app het model uit en laat het zien.

Staat er nog een tabblad of venster van de app open van de vorige keer, dan gebruikt de app dat en opent hij geen nieuw.
De pagina maakt vanzelf weer verbinding. Een webpagina kan zichzelf niet naar voren halen: zoek het tabblad met een
stip (●) voor de naam.

- Links staan al je scans. Bij elke scan zie je het 3D-model, de opgenomen beelden en bij een
  kamer ook de plattegrond.
- In de 3D-viewer kun je draaien (slepen), zoomen (scrollen), schuiven (rechts slepen), een afstand
  meten en het model op een hoogte afsnijden.
- Andere STL- en PLY-bestanden open je met de knop linksonder of door ze in het venster te slepen.
- Met de **spatiebalk** start en pauzeer je de opname.
- Verwijderde scans staan nog in de map `.prullenbak`.
- `./start.sh --snelkoppeling` zet de app in het programmamenu van Linux.
- Linksonder kies je de taal: Nederlands of Engels. De app onthoudt je keuze.

**Een taal toevoegen.** Kopieer `workspace/web/talen/en.json` naar bijvoorbeeld `workspace/web/talen/de.json`. Zet bij `naam`
de naam van de taal, bij `opmaak` de code voor datums en getallen (`de-DE`), en vertaal steeds de tekst
rechts van de dubbele punt. Woorden tussen accolades, zoals `{n}`, laat je staan. De taal verschijnt
vanzelf in de app. `python test_talen.py` meldt welke teksten nog ontbreken; die staan zolang in het
Nederlands.

De app draait alleen op je eigen computer en is niet bereikbaar vanaf het netwerk.

Werkt de camera nog niet, doe dan eerst [Installeren](#1-installeren). Alles hieronder kan ook
zonder de app, met losse opdrachten. Geef die in de map `workspace`,
met de Python-omgeving aan.

## Een ruimte scannen

```bash
python ruimte_scannen.py woonkamer
python ruimte_model.py woonkamer
```

Je krijgt `woonkamer.ply` (met camerabeeld), `woonkamer.stl` en `woonkamer_plattegrond.pdf` met maten,
op schaal te printen. In de app staan ze in de map van de scan.

1. Doe het licht aan. Kale wanden geven geen diepte, want de camera heeft geen infraroodprojector.
   Plak er dus wat kranten of vellen met tekst op.
2. Ga in het midden staan, op 1 tot 3 m van de wanden. Dichterbij dan 65 cm meet de camera niet.
3. Loop en draai rustig drie keer rond: recht vooruit, schuin omhoog (plafond in beeld) en schuin
   omlaag (vloer in beeld). Eindig waar je begon.
4. Zie je "Spoor kwijt", richt dan weer op iets dat al gescand is.

**Plattegrond.** Een zwarte lijn is een gemeten wand, blauw is een opening zoals een open deur, en
gestippeld is niet als wand gemeten. Een hoge kast tegen de wand telt als wand.

**FreeCAD.** De plattegrond wordt ook bewaard als FreeCAD-bestand (`.FCStd`), in millimeters. Daarin staan de tekening
met maten en de wanden in 3D, tot de gemeten plafondhoogte. Verberg de groep *Wanden in 3D* met de spatiebalk om alleen
de tekening te zien. De camera ziet alleen de binnenkant van een wand, dus elke wand is 10 cm dik getekend. Een
opening loopt door tot het plafond, en een doorzichtige wand is niet gemeten. Is het plafond niet gemeten, dan zijn de wanden
2,5 m hoog. Voor een oudere scan maak je het bestand met *Opnieuw berekenen*.

**Schaal.** Meet één wand na. Wijkt die af, vul dan bij *Opnieuw berekenen* de schaalcorrectie in:
nagemeten maat gedeeld door de maat op de plattegrond (los: `--schaal 1.012`).

`python test_simulatie_ruimte.py` test dit zonder camera, met een nagebootste kamer.

# Objecten scannen met losse opdrachten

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

## 1. Installeren

**Linux.** Haal de code op, geef je gebruiker toegang tot de camera en sluit de camera opnieuw aan, het liefst op een
USB 3-poort met een USB 3-kabel:

```bash
git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
cd OAK-D-3D-scanner
```

```bash
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

**Windows.** Installeer Python 3.13. Download de code als ZIP-bestand en pak het uit. Hernoem de map naar
`OAK-D-3D-scanner` en zet hem op een korte plek zonder accenten, zoals `C:\OAK-D-3D-scanner`. Een udev-regel is niet nodig.

Start de app daarna met `./start.sh` of `start.bat`. Alle stappen staan in de
[documentatie](documentation/nl/documentation/installatie.md).

Voor de losse opdrachten hieronder zet je zelf de Python-omgeving aan, in de map `OAK-D-3D-scanner`. Heb je het
startscript al gebruikt, dan kun je de regels met `venv .venv` en `pip install` overslaan. Op Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r workspace/requirements.txt
cd workspace
```

Op Windows:

```bat
py -V:3.13 -m venv .venv
.venv\Scripts\activate
pip install -r workspace\requirements.txt
cd workspace
```

### Camerasoftware van Luxonis

Het startscript en de stap met `pip install` hierboven installeren ook de camerasoftware, DepthAI v3. Voor de scanner hoef je
verder niets te installeren. Luxonis, de maker van de camera, heeft zelf ook uitleg (in het Engels):

- [DepthAI v3 installeren](https://docs.luxonis.com/software-v3/depthai/) op Linux en Windows.
- [De camera aansluiten via USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide): toegang op Linux, de juiste kabel, en wat je doet als
  de camera niet wordt gevonden of wegvalt.
- [OAK Viewer](https://docs.luxonis.com/software-v3/depthai/tools/oak-viewer): een optioneel programma voor Linux en Windows om het camerabeeld te bekijken
  en te controleren of de camera werkt. Sluit het af voordat je de scanner start.

Gebruik de pagina's over DepthAI **v3**. Oudere pagina's van Luxonis gaan over v2, en dat werkt niet met deze scanner.

## 2. Mat maken

1. Print `markermat.pdf`: 6 vellen A4, liggend, op **100 %** (dus niet "passend maken").
2. Meet de liniaal op een vel. Die moet precies 100 mm zijn, want de mat bepaalt de schaal.
   Wijkt hij af, dan kun je de mat ook gewoon [kalibreren](#mat-kalibreren).
3. Plak de vellen met de papierranden tegen elkaar op een vlakke plaat: 2 naast elkaar en
   3 boven elkaar (59 × 63 cm). Op elk vel staat waar het hoort. Een kier of scheefstand van
   een paar millimeter meet de software zelf op, maar de mat moet wel echt vlak zijn.

Voor kleine objecten is een kleinere mat genoeg. Maak die met
`python markermat.py --kolommen 1 --rijen 2 -o klein.pdf` en geef `--kolommen 1 --rijen 2`
ook mee bij `cameratest.py` en `scannen.py`.

### Mat kalibreren

Een printer maakt de mat vaak net iets te klein of te groot. Meet daarom één keer een vel na, van
zwarte rand tot zwarte rand:

- **A, breedte:** van de linkerrand van de eerste marker tot de rechterrand van de vijfde (hoort 258 mm te zijn).
- **B, hoogte:** van de bovenrand van de bovenste marker tot de onderrand van de onderste (hoort 150 mm te zijn).

Vul de maten in de app in bij **Mat kalibreren**, of geef ze zo op:

```bash
python matkalibratie.py 256.5 149     # breedte en hoogte in mm
python matkalibratie.py               # laat de opgeslagen kalibratie zien
python matkalibratie.py --wis
```

De maten staan in `mat_kalibratie.json` en gelden voor alle nieuwe scans. Elke scan onthoudt de
kalibratie van dat moment, dus een nieuwe mat verandert je oude scans niet. Is een scan gemaakt
vóór het kalibreren, op dezelfde mat, reken hem dan opnieuw uit met *Huidige kalibratie van de mat
gebruiken* (los: `--kalibratie 1`). Scan je met een andere mat, gebruik dan
`scannen.py --zonder-kalibratie` of kalibreer opnieuw.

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

Dit geeft `mijn_object.stl`. De vorm wordt berekend door beelden uit verschillende richtingen met
elkaar te vergelijken. Beweeg daarom echt om het object heen, op verschillende hoogtes, en houd
het hele object in beeld. Egale vlakken zonder tekening en diepe schaduw blijven lastig.
Handige opties:

- `--marker 38.5`: nagemeten breedte van een zwarte marker, als de mat niet gekalibreerd is.
- `--kalibratie 1`: de nu opgeslagen kalibratie van de mat, in plaats van die van tijdens de opname.
- `--voxel 1.5`: detail in mm. Standaard 1 voor kleine tot 2 voor grote objecten.
- `--methode camera`: alleen de diepte van de camera zelf. Sneller, maar veel grover.
- `--doos 150`: kleiner scanvolume voor een klein object.
- `--onderkant 6`: snijdt meer weg boven de tafel, als er stukjes mat aan het object zitten.

## Klein object op een draaiplateau

Voor objecten tot ongeveer 17 cm, op een plateau van 260 mm dat je met de hand draait. De camera
staat stil. Kies in de app **Object scannen** en dan **Op een draaiplateau**.

**Mat maken (eenmalig)**

1. Print `draaiplateau.pdf`: 2 vellen A4, liggend, op **100 %**.
2. Meet één helft na en vul de maten in bij **Mat kalibreren**, tabblad **Draaiplateau**. A is de afstand
   tussen de twee streepjes A (hoort 250 mm te zijn), B loopt van de rechte kant tot streepje B
   (hoort 122 mm te zijn). Los: `python matkalibratie.py --plato 249.5 121.5`.
   Sla dit niet over: bij deze mat kan de software een verkleinde print niet zelf herkennen.
3. Knip beide helften uit en plak ze vlak op het plateau, met de rechte kanten tegen elkaar en het
   midden op de draaias. Een paar millimeter ernaast is niet erg.
4. Knip de wijzer onder helft 1 uit en plak hem op de tafel, met de punt tegen de rand van het plateau.
   Langs de rand staat een schaal in graden: kleine streepjes per graad, dikke per 10 graden.

**Scannen**

1. Zet het object in het midden en zet het vast, bijvoorbeeld met kneedgum. Het mag niet schuiven.
2. Zet de camera op een statief of een stapel boeken, schuin omlaag gericht op het midden van het plateau:
   op 30 tot 35 cm bij hoge resolutie, anders op ongeveer 40 cm. Zorg voor veel, gelijkmatig licht en een
   rustige achtergrond.
3. Kies of je met of zonder **Hoge resolutie** scant (zie hieronder) en maak een hele ronde.
4. Zet de camera hoger en maak weer een ronde. Doe er drie: laag, schuin en hoog. De app zegt
   wanneer een ronde compleet is.

![Zijaanzicht van de ideale opstelling](documentation/images/opstelling_zijaanzicht.svg)

Meer over licht, achtergrond en een goed beeld staat bij [de ideale opstelling](documentation/nl/documentation/opstelling.md).

**Hoge resolutie** (staat standaard aan)

De app gebruikt dan de kleurencamera op volle resolutie, bij een OAK-D ongeveer 12 megapixel. Die ziet
ruim zes keer fijner dan de zwart-witcamera's, maar het plateau moet bij elk beeld stilstaan.

- Kijk vóór het starten bovenin: daar staat tot hoeveel millimeter het beeld scherp is. Bij *Onscherp*
  zet je de camera iets verder weg of doe je meer licht aan.
- Draai het plateau steeds één dik streepje (10 graden, ongeveer 2 cm) verder, laat los en houd het stil. De app
  legt het beeld zelf vast en geeft een tik. Een ronde is ongeveer 36 tot 40 beelden.
- Bij het starten zet de app de scherpstelling vast. Houd daarom bij elke ronde dezelfde afstand aan.
- Doe echt meerdere rondes op verschillende hoogtes. Daaruit bepaalt de software ook de lensvervorming.
- Een scan neemt een paar honderd MB in beslag en het rekenen duurt langer.

Zonder het vinkje draai je het plateau langzaam in één keer rond. Dat gaat sneller, maar is grover.

Los gaat het met `python scannen.py --plato --hoog mijn_object` en daarna `python reconstrueer.py mijn_object`.
`python cameratest.py --hoog` meet hoe scherp de kleurencamera boven het plateau is. Laat `--hoog` weg voor
de gewone resolutie; de test heet dan `python cameratest.py --plato`.

De stilstaande achtergrond wordt weggefilterd. Dat werkt het best als de camera per ronde echt
stilstaat.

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
doet hetzelfde voor de variant zonder mat, en `python test_simulatie_plato.py` voor het draaiplateau
(met `--hoog` voor hoge resolutie).
