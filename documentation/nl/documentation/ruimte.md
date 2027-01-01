# Een ruimte scannen

Je krijgt een 3D-model van de kamer en een plattegrond met maten, op schaal te printen of te openen in FreeCAD.

:::{note}
De ruimtescanner is getest met een nagebootste kamer. Meet bij een echte kamer altijd een paar maten na.
:::

1. Doe het licht aan. Hang op kale wanden wat kranten of vellen met tekst, anders meet de camera daar niets.
2. Kies **Ruimte scannen**. Ga in het midden staan, op 1 tot 3 m van de wanden, en richt op een hoek met spullen.
3. Loop en draai rustig drie keer rond: recht vooruit, schuin omhoog en schuin omlaag.
4. Eindig waar je begon. Verplaats onderweg niets.

![Plattegrond van een nagebootste kamer](../../images/plattegrond.png)

Op de plattegrond is een zwarte lijn een gemeten wand. Blauw is een opening, zoals een deur. Gestippeld is niet
als wand gemeten.

**FreeCAD.** De plattegrond wordt ook bewaard als FreeCAD-bestand (`.FCStd`), in millimeters. Daarin staan de tekening
met maten en de wanden in 3D, tot de gemeten plafondhoogte. Verberg de groep *Wanden in 3D* met de spatiebalk om alleen
de tekening te zien. De camera ziet alleen de binnenkant van een wand, dus elke wand is 10 cm dik getekend. Een
opening loopt door tot het plafond, en een doorzichtige wand is niet gemeten. Is het plafond niet gemeten, dan zijn de wanden
2,5 m hoog. Voor een oudere scan maak je het bestand met *Opnieuw berekenen*.

**Schaal.** Meet één wand na. Klopt die niet, vul dan bij **Opnieuw berekenen** de schaalcorrectie in: de
nagemeten maat gedeeld door de maat op de plattegrond.

## Met losse opdrachten

Geef de opdrachten in de map `workspace`, met de Python-omgeving aan.

```bash
python ruimte_scannen.py woonkamer
python ruimte_model.py woonkamer
```
