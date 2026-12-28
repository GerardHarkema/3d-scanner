# Klein object op een draaiplateau

Voor objecten tot ongeveer 17 cm. De camera staat stil en jij draait het plateau van 260 mm met de hand.

## Mat maken

1. Print `draaiplateau.pdf`: 2 vellen A4, liggend, op **100 %**.
2. Meet één helft na en vul de maten in de app in bij **Mat kalibreren**, tabblad **Draaiplateau**:
   - **A**, tussen de twee streepjes A, hoort 250 mm te zijn.
   - **B**, van de rechte kant tot streepje B, hoort 122 mm te zijn.
3. Knip de helften uit en plak ze met de rechte kanten tegen elkaar op het plateau, met het midden op de
   draaias. Plak ze over het hele oppervlak vast, bijvoorbeeld met lijmspray, zodat er geen bobbels zijn.
4. Knip de wijzer onder helft 1 uit en plak hem op de tafel, met de punt tegen de rand van het plateau.
   Langs de rand staat een schaal in graden: kleine streepjes per graad, dikke per 10 graden.

![Helft 1 van de mat, met schaalverdeling en wijzer](../../images/draaiplateau.png)

:::{warning}
Sla het nameten niet over. Bij deze mat ziet de software zelf niet dat hij verkleind geprint is.
:::

## Scannen op hoge resolutie

Dit staat standaard aan. De app gebruikt de kleurencamera op volle resolutie, ongeveer 12 megapixel. Het
plateau moet daarom bij elk beeld stilstaan.

1. Bouw [de ideale opstelling](opstelling.md) en zet het object vast met kneedgum.
2. Kies **Object scannen**, **Op een draaiplateau** en start de camera.
3. Start de opname. De app zet de scherpstelling dan vast.
4. Draai het plateau **één dik streepje verder** (10 graden, ongeveer 2 cm), laat los en wacht op de tik.
5. Herhaal dit tot de ronde compleet is: ongeveer **36 beelden**.
6. Zet de camera op de volgende hoogte, op dezelfde afstand. Maak zo drie rondes.

Een complete scan is ruim 100 beelden en 200 tot 300 MB. Het rekenen duurt daarna enkele minuten.

:::{note}
Te grote stappen zijn de meest voorkomende oorzaak van gaten in het model. Het schijfje rechtsonder moet in
elke ronde helemaal groen zijn.
:::

## Scannen op gewone resolutie

Zet het vinkje **Hoge resolutie** uit. Zet de camera op ongeveer 40 cm en draai het plateau langzaam in één
keer rond, drie keer op een andere hoogte. Dit gaat sneller, maar is veel grover.

## Met losse opdrachten

Geef de opdrachten in de map `workspace`, met de Python-omgeving aan.

```bash
python matkalibratie.py --plato 249.5 121.5     # nagemeten maten A en B
python scannen.py --plato --hoog mijn_object    # spatie = start, r = opnieuw, q = klaar
python reconstrueer.py mijn_object              # maakt mijn_object.stl
```
