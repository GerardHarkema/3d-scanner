# Object met markermat

Voor objecten tot 30 × 30 × 30 cm. Het object staat op een geprinte mat en jij loopt er met de camera omheen.

## Mat maken

1. Print `markermat.pdf`: 6 vellen A4, liggend, op **100 %**.
2. Plak de vellen met de papierranden tegen elkaar op een vlakke plaat: 2 naast elkaar en 3 boven elkaar.
   Op elk vel staat waar het hoort.
3. [Kalibreer de mat](#mat-kalibreren).

Voor kleine objecten kun je een kleinere mat maken:

```bash
cd workspace
python markermat.py --kolommen 1 --rijen 2 -o klein.pdf
```

Scan daarna met losse opdrachten en geef `--kolommen 1 --rijen 2` ook mee aan `scannen.py`.

(mat-kalibreren)=
## Mat kalibreren

Een printer maakt de mat vaak iets te klein of te groot, en dan kloppen de maten van je scan niet. Meet één
vel na, van zwarte rand tot zwarte rand:

- **A, breedte:** van de linkerrand van de eerste marker tot de rechterrand van de vijfde. Hoort 258 mm te zijn.
- **B, hoogte:** van de bovenrand van de bovenste marker tot de onderrand van de onderste. Hoort 150 mm te zijn.

Vul de maten in bij **Mat kalibreren** in de app, of gebruik `python matkalibratie.py 256.5 149`. Elke scan
onthoudt de kalibratie van dat moment. Print je een nieuwe mat, meet dan opnieuw.

## Scannen

1. Zet het object midden op de mat en verplaats het daarna niet meer.
2. Loop er rustig omheen, op **45 tot 80 cm** afstand.
3. Maak drie rondes: laag, schuin en hoog.
4. Houd steeds het hele object en een deel van de mat in beeld.

## Met losse opdrachten

Geef de opdrachten in de map `workspace`, met de Python-omgeving aan.

```bash
python scannen.py mijn_object
python reconstrueer.py mijn_object
```

| Optie van `reconstrueer.py` | Betekenis |
|---|---|
| `--voxel 1.5` | Detail in mm; kleiner is fijner en langzamer |
| `--doos 150` | Kleiner scangebied, voor een klein object |
| `--onderkant 6` | Snijdt meer weg boven de tafel |
| `--marker 38.5` | Nagemeten breedte van een marker, zonder kalibratie |
| `--kalibratie 1` | Gebruikt de nu opgeslagen kalibratie |
