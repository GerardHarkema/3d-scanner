# Object with a marker mat

For objects up to 30 × 30 × 30 cm. The object stands on a printed mat and you walk around it with the camera.

## Making the mat

1. Print `markermat.pdf`: 6 sheets of A4, landscape, at **100%**. The text on the mat is in Dutch.
2. Stick the sheets on a flat board with the paper edges touching: 2 side by side and 3 above each other. Each
   sheet says where it belongs.
3. [Calibrate the mat](#calibrate-mat).

You can make a smaller mat for small objects:

```bash
cd workspace
python markermat.py --kolommen 1 --rijen 2 -o small.pdf
```

Then scan with separate commands and pass `--kolommen 1 --rijen 2` to `scannen.py` as well.

(calibrate-mat)=
## Calibrating the mat

A printer often makes the mat slightly too small or too large, and then the dimensions of your scan are wrong.
Measure one sheet, from black edge to black edge:

- **A, width:** from the left edge of the first marker to the right edge of the fifth. Should be 258 mm.
- **B, height:** from the top edge of the top marker to the bottom edge of the bottom one. Should be 150 mm.

Enter the measurements under **Calibrate mat** in the app, or use `python matkalibratie.py 256.5 149`. Each scan
remembers the calibration of that moment. If you print a new mat, measure again.

## Scanning

1. Put the object in the middle of the mat and do not move it after that.
2. Walk around it calmly, at a distance of **45 to 80 cm**.
3. Make three rounds: low, at an angle and high.
4. Always keep the whole object and part of the mat in view.

## With separate commands

Run the commands in the `workspace` folder, with the Python environment activated.

```bash
python scannen.py my_object
python reconstrueer.py my_object
```

| Option of `reconstrueer.py` | Meaning |
|---|---|
| `--voxel 1.5` | Detail in mm; smaller is finer and slower |
| `--doos 150` | Smaller scan area, for a small object |
| `--onderkant 6` | Trims more above the table |
| `--marker 38.5` | Measured width of a marker, without calibration |
| `--kalibratie 1` | Uses the calibration that is stored now |
