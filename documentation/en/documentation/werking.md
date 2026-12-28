# How it works

## From photos to model

1. **Finding the position.** The software recognises the markers and uses them to work out where the camera was.
2. **Calibrating the mat and lens.** All images together give the focal length, the lens distortion and the true
   position of each marker, even if the paper has bumps.
3. **Measuring the shape.** Each image is compared with images from a slightly different direction. The further a
   point shifts, the closer it is.
4. **Refining.** At high resolution, the depth is determined once more, precisely, for each pixel.
5. **Merging.** All depth maps are combined in one volume. Its surface becomes the STL.

The depth that the camera calculates itself is too coarse for small objects, because the two lenses are only
75 mm apart. At a distance $Z$, focal length $f$, lens spacing $B$ and a measuring error of $\Delta d$ pixels, the
error is:

$$
\Delta Z \approx \frac{Z^2}{f \cdot B} \, \Delta d
$$

Comparing images that were taken further apart makes $B$ larger and the error smaller.

## Accuracy

Measured with simulated scans, so under ideal conditions. A real object will turn out less accurate.

| Method | Half of the points within | 90% of the points within |
|---|---|---|
| Turntable, high resolution | 0.02 mm | 0.15 mm |
| Turntable, normal resolution | 0.17 mm | 0.72 mm |
| Marker mat (larger object) | 0.43 mm | 1.85 mm |

![Five views from left to right: normal resolution at the top, high resolution at the bottom](../../images/vergelijking.png)

*Top: a simulated house at normal resolution. Bottom: the same house with 1 mm ridges, at high resolution.*

## Files

All software is in the `workspace` folder.

| File | What it does |
|---|---|
| `app.py`, `web/` | The app |
| `scannen.py`, `hoog.py` | Capturing with a mat, and at high resolution |
| `mat.py`, `markermat.py`, `matkalibratie.py` | Recognising markers, printing and calibrating the mat |
| `reconstrueer.py`, `meerbeeld.py` | From images to STL |
| `scannen_vrij.py`, `reconstrueer_vrij.py`, `volgen.py`, `tafel.py` | Scanning without a mat |
| `ruimte_*.py` | Room scanner and floor plan |
| `oakd.py`, `cameratest.py` | Controlling and testing the camera |
| `test_*.py` | Tests without a camera |
