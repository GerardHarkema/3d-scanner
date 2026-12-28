# Small object on a turntable

For objects up to about 17 cm. The camera stays still and you turn the 260 mm turntable by hand.

## Making the mat

1. Print `draaiplateau.pdf`: 2 sheets of A4, landscape, at **100%**. The text on the mat is in Dutch.
2. Measure one half and enter the measurements in the app under **Calibrate mat**, tab **Turntable**:
   - **A**, between the two A marks, should be 250 mm.
   - **B**, from the straight edge to mark B, should be 122 mm.
3. Cut out the halves and stick them on the turntable with the straight edges touching and the centre on the
   axis. Glue down the whole surface, for example with spray adhesive, so that there are no bumps.
4. Cut out the pointer below half 1 and stick it on the table, with its tip against the edge of the turntable.
   The edge has a scale in degrees: small marks for each degree, thick ones every 10 degrees.

![Half 1 of the mat, with the scale and the pointer](../../images/draaiplateau.png)

:::{warning}
Do not skip the measuring. With this mat the software cannot tell that it was printed too small.
:::

## Scanning at high resolution

This is on by default. The app uses the colour camera at full resolution, about 12 megapixels. The turntable
therefore has to stand still for every image.

1. Build [the ideal setup](opstelling.md) and fix the object in place with adhesive putty.
2. Choose **Scan an object**, **On a turntable** and start the camera.
3. Start capturing. The app then locks the focus.
4. Turn the turntable **one thick mark** further (10 degrees, about 2 cm), let go and wait for the tick.
5. Repeat until the round is complete: about **36 images**.
6. Move the camera to the next height, at the same distance. Make three rounds this way.

A complete scan is over 100 images and 200 to 300 MB. The calculation then takes a few minutes.

:::{note}
Steps that are too large are the most common cause of holes in the model. Every ring of the disc at the bottom
right must be completely green.
:::

## Scanning at normal resolution

Turn off **High resolution**. Put the camera at about 40 cm and slowly turn the turntable all the way round in
one go, three times at different heights. This is faster, but much coarser.

## With separate commands

Run the commands in the `workspace` folder, with the Python environment activated.

```bash
python matkalibratie.py --plato 249.5 121.5     # measured values of A and B
python scannen.py --plato --hoog my_object      # space = start, r = again, q = done
python reconstrueer.py my_object                # creates my_object.stl
```
