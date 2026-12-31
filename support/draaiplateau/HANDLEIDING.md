# Gemotoriseerd draaiplateau

![Opengewerkt](afbeeldingen/opengewerkt.png)

Een plateau van 260 mm met de markers van de scanner erin. Het glijdt over 3 glijlagers en wordt gedraaid door een
28BYJ-48 met tandwielen 16 : 128 (8 op 1). Een Arduino Nano (ATmega168) luistert naar G-codes over USB.

| Map | Inhoud |
| --- | --- |
| `freecad/` | `draaiplateau.FCStd` (het model), `bouw_plateau.py` (bouwt het model en de printbestanden opnieuw) |
| `print/` | STL-bestanden in printstand, en `samenstelling.step` |
| `firmware/` | PlatformIO-project voor de Nano |

**Dit is nog niet geprint of op een echte motor getest.** Meet eerst je motor na (zie hieronder) en begin met de kleine
onderdelen: rondsel, glijlagers en paspennen.

## Onderdelen

- 28BYJ-48, 5 V, met ULN2003-driver van LEOTRO (35 x 32 mm)
- Arduino Nano 3.0 met ATmega168, 5 V, 16 MHz
- Losse voeding van 5 V, minstens 1 A. De motor vraagt tot ongeveer 0,45 A; haal dat niet uit de Nano of de USB-poort.
- 12 x M3x10 verzonken kop (loopflens aan plateau), 2 x M3x10 met lage bolkop (motor)
- 7 jumperdraden vrouw-vrouw, 5 tie-wraps van hooguit 3,5 mm breed, plakvoetjes voor onder het onderstel
- Droog PTFE-smeermiddel voor het loopvlak

## Printen op de P2S

Alles past op 256 x 256 mm en kan zonder support, met een nozzle van 0,4 mm en lagen van 0,2 mm.

| Bestand | Aantal | Maat (mm) | Materiaal en instelling |
| --- | --- | --- | --- |
| `plateau_helft_1_wit` + `_zwart` | 1 | 222 x 222 x 8 | mat wit en mat zwart PLA |
| `plateau_helft_2_wit` + `_zwart` | 1 | 222 x 222 x 8 | idem |
| `loopflens_met_tandwiel` | 1 | 220 x 220 x 12 | PLA, 4 wanden, strijken (ironing) van de bovenvlakken aan |
| `onderstel` | 1 | 230 x 230 x 42 | PLA of PETG |
| `rondsel` | 1 | 23 x 23 x 8 | PETG, 100 % vulling |
| `glijlager_3x` | 3 | 16 x 16 x 17 | PETG, 100 % vulling, de brede kop op het bed |
| `paspen_2x` | 2 | 5 x 30 | PLA |

Het plateau ligt met de markers naar boven. Kies mat filament: glans maakt de markers slecht zichtbaar.

### De markers zwart maken

De markers zijn 0,8 mm verdiept (4 lagen). **Gap Fill** in Bambu Studio vult zo'n verdieping niet met materiaal. Die
functie kleurt alleen kleine plekjes die bij het verven zijn overgeslagen. Daarom zit er per helft een zwart deel bij
dat precies in de verdieping past:

1. Sleep `plateau_helft_1_wit.stl` en `plateau_helft_1_zwart.stl` **tegelijk** in Bambu Studio.
2. Antwoord **Ja** op de vraag of het één object met meerdere delen is. Dan blijven ze goed ten opzichte van elkaar liggen.
3. Geef in de objectenlijst het witte deel wit filament en het zwarte deel zwart. Draai of schuif de delen niet los.
4. Doe hetzelfde met helft 2. Het afveegblok (prime tower) past in de vrije hoek van het bed.

Alleen de bodem van de verdieping zwart verven raad ik af: de markers liggen dan 0,8 mm te laag. In een nagemaakt beeld
werd de fout in de hoekpunten 2 tot 3 keer zo groot, en bij een schuine blik lukte de plaatsbepaling helemaal niet.

## In elkaar zetten

Meet eerst de motor na. Het model gaat uit van: huis 28 mm rond en 19 mm hoog, schroefgaten 35 mm uit elkaar, as 5 mm
met twee vlakke kanten (3 mm), 8 mm uit het midden. Wijkt iets af, pas het dan aan in de spreadsheet *Parameters*.

1. Zet de motor met 2 schroeven op de twee posten, met de as naar de buitenwand. Druk het rondsel op de as, met de
   ronde kant van het gat naar de motor.
2. Druk de 3 glijlagers in de posten. Haal draadjes en braampjes van de bovenkant.
3. Leg de Nano in zijn houder met de **pinnen omhoog** en de USB-poort naar de opening. Leg de driver in de andere
   houder. Zet beide vast met een tie-wrap door de sleuven.
4. Sluit alles aan volgens de tabel hieronder en probeer de motor voordat het plateau erop gaat.
5. Leg de twee plateauhelften ondersteboven op een vlakke tafel. Schuif ze met de 2 paspennen tegen elkaar.
6. Schroef de loopflens vast met 12 schroeven. Draai ze zacht aan; er blijft maar 1 mm over onder de markers.
7. Smeer het loopvlak dun in en laat het plateau op de as zakken. Draai een beetje tot de tanden in elkaar vallen.

Ligt het plateau scheef, dan kun je een glijlager iets dikker of dunner printen (`glij_h`).

## Aansluiten

| Van | Naar |
| --- | --- |
| Nano D8 | driver IN1 |
| Nano D9 | driver IN2 |
| Nano D10 | driver IN3 |
| Nano D11 | driver IN4 |
| Nano GND | GND van de driver en min van de voeding |
| +5 V van de voeding | plus (VCC) van de driver |
| Motorstekker | motorconnector van de driver |

**Controleer de motorstekker voor je de spanning aanzet.** De rode draad moet op het contact komen dat met VCC verbonden
is. In het schema van de driver staan de kleuren andersom: bij VCC staat daar "Blue" en bij de uitgang van IN1 "Red".
Waarschijnlijk klopt alleen het bijschrift niet. Meet met een multimeter welk contact op VCC zit.

## Firmware

Open de map `firmware` in PlatformIO en kies Upload, of:

```
cd firmware
pio run -t upload
pio device monitor
```

Voor een Nano met ATmega328: `pio run -e nano328 -t upload`.

### G-codes

115200 baud, een opdracht per regel. Na elke opdracht komt `ok`, of `error: ...`. Bij een beweging komt `ok` pas als het
plateau **stilstaat**, dus een programma kan daarna meteen een foto maken.

| Code | Betekenis |
| --- | --- |
| `G0 A90 F300` | draai naar 90 graden met 300 graden per minuut (`G1` doet hetzelfde, `X` mag in plaats van `A`) |
| `G90` / `G91` | hoeken absoluut (standaard) / ten opzichte van de vorige stand |
| `G92 A0` | noem de huidige stand 0 |
| `G28` | terug naar 0. Er is geen eindschakelaar: 0 is de stand bij het inschakelen of van `G92` |
| `G4 P500` | wacht 500 ms (`S` = seconden) |
| `M114` | toon de stand |
| `M112` | stop; de lopende opdracht geeft `error: afgebroken` |
| `M17` / `M18` | motorspoelen aan / uit |
| `M84 S2` | spoelen vanzelf uit na 2 s stilstand (0 = altijd aan, dan wordt de motor warm) |
| `M92 A90.5727` | halve stappen per graad; met een minteken draait hij de andere kant op |
| `M203 A600` / `M201 A10` | hoogste snelheid (graden/min) / versnelling (graden/s²) |
| `M500` / `M501` / `M502` / `M503` | instellingen bewaren / ophalen / standaard / tonen |

Tijdens het draaien werken ook de losse tekens `?` (stand) en `!` (stop), zonder Enter.

Een ronde voor hoge resolutie, 45 beelden: `G91`, en dan 45 keer `G0 A8` met een pauze zoals `G4 S2`.

### Stappen ijken

Zet een streepje op het plateau en het onderstel en geef `G92 A0` en `G0 A3600` (10 rondes, ruim 12 minuten). Komt hij
uit op bijvoorbeeld 3590 graden, stel dan in: 90,5727 x 3600 / 3590 = `M92 A90.825`, en daarna `M500`.
De scanner zelf meet de hoek aan de markers, dus een kleine afwijking is niet erg.

## Gebruiken met de scanner

De markers hebben dezelfde nummers, maten en plaats als `draaiplateau.pdf`, dus de software hoeft niet te veranderen.
**Meet het nieuwe plateau wel opnieuw na** en vul de maten in bij de app. De opgeslagen maten (243 en 118,5 mm) horen bij
de papieren versie en zijn bij dit plateau ongeveer 3 % verkeerd. Van streepje A tot A hoort 250 mm te zijn, van de naad
tot B 122 mm, telkens het midden van het streepje.

De motor en de scansoftware weten nog niet van elkaar: je geeft de G-codes zelf, of met een eigen programma.

## Belasting

Berekend, niet gemeten: houd ongeveer 1 kg aan en zet het object in het midden. De motor levert volgens het datablad
minstens 78 mNm bij 400 stappen/s. Met 20 % verlies in de driver en 15 % in de tandwielen is dat ongeveer 0,42 Nm op het
plateau. Met 1 kg erop en een wrijving van 0,2 is ongeveer 0,28 Nm nodig. Slaat hij stappen over, draai dan
langzamer (`F150`) of smeer het loopvlak.

## Maten wijzigen

Open `draaiplateau.FCStd` in FreeCAD 1.1 en wijzig kolom B van de spreadsheet *Parameters*. Exporteer daarna de
onderdelen, of zet de waarde in `bouw_plateau.py` en start `freecad bouw_plateau.py`; dat maakt alle printbestanden
opnieuw. In FreeCAD 26.3 werden wijzigingen in de spreadsheet na het openen niet doorgevoerd; gebruik daar het script.
De plaats van de markers staat vast in het script, want die moet gelijk blijven aan `mat.py`.
