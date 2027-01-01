# 3D scanner with OAK-D (Lite)

*[Nederlandse handleiding](HANDLEIDING.md)*

Scans objects up to 30 × 30 × 30 cm and whole rooms.

The app is available in English. The separate commands further down have Dutch names and options, and
print their messages in Dutch. This manual explains what they mean.

## The app

In the `OAK-D-3D-scanner` folder, run `./start.sh` on Linux or double-click `start.bat` on Windows. The first time, the
script creates a Python environment and installs the packages. On Linux, first give your user access to the camera,
see [Installing](#1-installing).

The app opens in its own window. Choose **English** in the language list at the bottom left. The app
remembers your choice. Then choose **Scan an object** or **Scan a room** and follow the steps on the
screen. After **Done, build the model** the app calculates the model and shows it.

If a tab or window of the app is still open from last time, the app uses that one instead of opening a new one. The
page reconnects by itself. A web page cannot bring itself to the front, so look for the tab with a dot (●) before
its name.

- All your scans are listed on the left. For each scan you can see the 3D model, the recorded images
  and, for a room, the floor plan.
- In the 3D viewer you can rotate (drag), zoom (scroll), pan (right-drag), measure a distance and cut
  the model off at a chosen height.
- Open other STL and PLY files with the button at the bottom left, or by dragging them into the window.
- The **space bar** starts and pauses the recording.
- Deleted scans are kept in the `.prullenbak` folder (the bin).
- `./start.sh --snelkoppeling` adds the app to the Linux application menu.

**Adding a language.** Copy `workspace/web/talen/en.json` to, for example, `workspace/web/talen/de.json`. Set `naam` to the
name of the language and `opmaak` to the code for dates and numbers (`de-DE`), then translate the text
to the right of each colon. Leave words in braces, such as `{n}`, as they are. The language appears in
the app automatically. `python test_talen.py` reports which texts are still missing; until then those
are shown in Dutch.

The app runs only on your own computer and cannot be reached from the network.

If the camera does not work yet, start with [Installing](#1-installing). Everything below can
also be done without the app, using separate commands. Run those in the
`workspace` folder, with the Python environment activated.

## Scanning a room

```bash
python ruimte_scannen.py living_room
python ruimte_model.py living_room
```

You get `living_room.ply` (with the camera image), `living_room.stl` and `living_room_plattegrond.pdf`,
a floor plan with dimensions that can be printed to scale. In the app these files are in the scan's folder.

1. Turn on the lights. Bare walls give no depth, because the camera has no infrared projector.
   Stick up some newspapers or sheets of printed text.
2. Stand in the middle, 1 to 3 m from the walls. The camera cannot measure anything closer than 65 cm.
3. Walk and turn around slowly three times: straight ahead, tilted up (ceiling in view) and tilted
   down (floor in view). Finish where you started.
4. If you see "Lost track" ("Spoor kwijt" with the separate command), point again at something that has
   already been scanned.

**Floor plan.** A black line is a measured wall, blue is an opening such as an open door, and dashed was
not measured as a wall. A tall cupboard against the wall counts as wall.

**FreeCAD.** The floor plan is also saved as a FreeCAD file (`.FCStd`), in millimetres. It contains the drawing
with dimensions and the walls in 3D, up to the measured ceiling height. Hide the group *Walls in 3D* with the space bar to
see only the drawing. The camera only sees the inside of a wall, so every wall is drawn 10 cm thick. An opening runs
up to the ceiling, and a transparent wall was not measured. If the ceiling was not measured, the walls are
2.5 m high. For an older scan, use *Recalculate* to create the file.

**Scale.** Measure one wall. If it is off, enter the scale correction under *Recalculate*: measured
length divided by the length on the floor plan (separate command: `--schaal 1.012`).

`python test_simulatie_ruimte.py` tests this without a camera, using a simulated room.

# Scanning objects with separate commands

Scans objects up to 30 × 30 × 30 cm and turns them into a closed STL, with dimensions in mm.
The object stands on a printed marker mat and you walk around it with the camera. The markers tell
the software where the camera is, so no IMU is needed.

There is also a variant [without marker mat, with IMU](#scanning-without-a-marker-mat).

| | With marker mat | Without marker mat |
|---|---|---|
| Record | `scannen.py` | `scannen_vrij.py` |
| Make STL | `reconstrueer.py` | `reconstrueer_vrij.py` |
| You need | a printed mat | a patterned surface, such as a newspaper |
| Scale | checked with the ruler on the mat | from the camera's factory calibration |
| Lost track | continues by itself once the mat is in view | go back to an earlier position |

Use the mat if the dimensions have to be right.

## 1. Installing

**Linux.** Get the code, give your user access to the camera and reconnect the camera, preferably to a USB 3 port with
a USB 3 cable:

```bash
git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
cd OAK-D-3D-scanner
```

```bash
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

**Windows.** Install Python 3.13. Download the code as a ZIP file and extract it. Rename the folder to `OAK-D-3D-scanner`
and put it in a short location without accents, such as `C:\OAK-D-3D-scanner`. You do not need a udev rule.

Then start the app with `./start.sh` or `start.bat`. All steps are in the
[documentation](documentation/documentation/installatie.md).

For the separate commands below, activate the Python environment in the `OAK-D-3D-scanner` folder yourself. If you have
already used the start script, you can skip the lines with `venv .venv` and `pip install`. On Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r workspace/requirements.txt
cd workspace
```

On Windows:

```bat
py -V:3.13 -m venv .venv
.venv\Scripts\activate
pip install -r workspace\requirements.txt
cd workspace
```

### Camera software from Luxonis

The start script and the `pip install` step above also install the camera software, DepthAI v3. You do not have to install
anything else for the scanner. Luxonis, the maker of the camera, has its own instructions (in English):

- [Installing DepthAI v3](https://docs.luxonis.com/software-v3/depthai/) on Linux and Windows.
- [Connecting the camera over USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide): access on Linux, choosing a cable, and what to do if
  the camera is not found or drops out.
- [OAK Viewer](https://docs.luxonis.com/software-v3/depthai/tools/oak-viewer): an optional program for Linux and Windows to view the camera image and
  check that the camera works. Close it before you start the scanner.

Use the DepthAI **v3** pages. Older Luxonis pages describe v2, which does not work with this scanner.

## 2. Making the mat

1. Print `markermat.pdf`: 6 sheets of A4, landscape, at **100%** (not "fit to page").
2. Measure the ruler on a sheet. It should be exactly 100 mm, because the mat determines the scale.
   If it is off, you can simply [calibrate the mat](#calibrating-the-mat).
3. Tape the sheets to a flat board with the paper edges touching: 2 side by side and 3 high
   (59 × 63 cm). Each sheet states its place in Dutch: *rij … van boven* is the row from the top,
   *kolom … van links* the column from the left. The software measures gaps or tilts of a few
   millimetres by itself, but the mat does have to be really flat.

For small objects a smaller mat is enough. Make one with
`python markermat.py --kolommen 1 --rijen 2 -o small.pdf` (columns and rows) and pass
`--kolommen 1 --rijen 2` to `cameratest.py` and `scannen.py` as well.

### Calibrating the mat

Printers often make the mat slightly too small or too large. So measure one sheet once, from black
edge to black edge:

- **A, width:** from the left edge of the first marker to the right edge of the fifth (should be 258 mm).
- **B, height:** from the top edge of the top marker to the bottom edge of the bottom one (should be 150 mm).

Enter the measurements in the app under **Calibrate mat**, or like this:

```bash
python matkalibratie.py 256.5 149     # width and height in mm
python matkalibratie.py               # shows the saved calibration
python matkalibratie.py --wis         # clears it
```

The measurements are stored in `mat_kalibratie.json` and apply to all new scans. Each scan remembers
the calibration of that moment, so a new mat does not change your old scans. If a scan was made before
calibrating, on the same mat, recalculate it with *Use the current mat calibration* (separate command:
`--kalibratie 1`). If you scan with a different mat, use `scannen.py --zonder-kalibratie` (without
calibration) or calibrate again.

## 3. Testing the camera

```bash
python cameratest.py
```

Hold the camera about 50 cm above the empty mat. You will see whether the mat is recognised and how
far off the measured depth is.

## 4. Scanning

```bash
python scannen.py my_object
```

1. Put the object in the middle of the mat, inside the yellow box on the screen. Do not move it after that.
2. Press the **space bar** and walk around it slowly, at a distance of 45 to 80 cm.
3. Make three rounds: low, at an angle and high. The disc at the bottom right turns green where you
   have enough images. The outer ring is low, the centre is from above.
4. Press **q** when you are done. Press **r** to start over.

Blue in the image means that no depth is measured there. Use plenty of light.

## 5. Making the STL

```bash
python reconstrueer.py my_object
```

This gives `my_object.stl`. The shape is calculated by comparing images taken from different
directions. So really move around the object, at different heights, and keep the whole object in view.
Plain surfaces without any pattern and deep shadows remain difficult. Useful options:

- `--marker 38.5`: measured width of a black marker, if the mat is not calibrated.
- `--kalibratie 1`: use the mat calibration saved now, instead of the one from the time of recording.
- `--voxel 1.5`: detail in mm. By default 1 for small to 2 for large objects.
- `--methode camera`: use only the camera's own depth. Faster, but much coarser.
- `--doos 150`: smaller scan area (in mm) for a small object.
- `--onderkant 6`: trims more (in mm) above the table, if bits of the mat stick to the object.

## Small object on a turntable

For objects up to about 17 cm, on a 260 mm turntable that you turn by hand. The camera stays still. In
the app, choose **Scan an object** and then **On a turntable**.

**Making the mat (once)**

1. Print `draaiplateau.pdf`: 2 sheets of A4, landscape, at **100%**.
2. Measure one half and enter the measurements under **Calibrate mat**, tab **Turntable**. A is the
   distance between the two A marks (should be 250 mm), B runs from the straight edge to mark B (should
   be 122 mm). Separate command: `python matkalibratie.py --plato 249.5 121.5`.
   Do not skip this: with this mat the software cannot detect a reduced print by itself.
3. Cut out both halves and stick them flat on the turntable, with the straight edges touching and the
   centre on the axis. A few millimetres off is fine.
4. Cut out the pointer below half 1 and stick it on the table, with its tip against the edge of the
   turntable. The edge has a scale in degrees: small marks for each degree, thick ones every 10 degrees.

**Scanning**

1. Put the object in the middle and fix it in place, for example with adhesive putty. It must not slide.
2. Put the camera on a tripod or a stack of books, pointing down at an angle at the centre of the
   turntable: 30 to 35 cm away for high resolution, otherwise about 40 cm. Use plenty of even light and a
   plain background.
3. Choose whether to scan with or without **High resolution** (see below) and make a full round.
4. Move the camera higher and make another round. Do three: low, at an angle and high. The app tells
   you when a round is complete.

The [setup drawings](documentation/documentation/opstelling.md) show the camera heights, lighting and
what a good image looks like.

**High resolution** (on by default)

The app then uses the colour camera at full resolution, about 12 megapixels on an OAK-D. It sees more than
six times finer than the black-and-white cameras, but the turntable has to stand still for every image.

- Look at the top before you start: it shows down to how many millimetres the image is sharp. If it says
  *Not sharp*, move the camera slightly further away or add more light.
- Each time, turn the turntable one thick mark (10 degrees, about 2 cm) further, let go and keep it still. The app
  captures the image by itself and ticks. One round is about 36 to 40 images.
- When you start, the app locks the focus. So keep the same distance for every round.
- Do make several rounds at different heights. The software also uses them to work out the lens distortion.
- A scan takes up a few hundred MB, and the calculation takes longer.

Without this option you turn the turntable slowly in one go. That is faster, but coarser.

With separate commands: `python scannen.py --plato --hoog my_object`, then `python reconstrueer.py my_object`.
`python cameratest.py --hoog` measures how sharp the colour camera is above the turntable. Leave out `--hoog`
for the normal resolution; the test is then `python cameratest.py --plato`.

The stationary background is filtered out. That works best if the camera really stays still during
each round.

## Scanning without a marker mat

The software follows recognisable points in the image and uses the depth to measure how the camera
moves. The IMU measures how the camera turns and which way is up. Afterwards all images are aligned
precisely with each other. This cannot be done with an IMU alone: it drifts away within seconds.

If your OAK-D Lite has no IMU (this applies to the Kickstarter edition), this variant still works, but it
is more sensitive to fast movements. `cameratest.py` shows whether there is an IMU.

1. Lay a newspaper or other densely printed paper flat on the table, about 60 × 60 cm, and put the
   object on it. Do not move anything after that.
2. Start recording:

   ```bash
   python scannen_vrij.py my_object
   ```

3. Point at the object from above at an angle, so that its middle is in view and you can see table
   all around it. Press the **space bar**.
4. Walk three slow rounds: low, at an angle and high. Complete every round, because then the software
   can spread small errors over the whole round.
5. If you see "Spoor kwijt" (lost track), go back to a position where you just were, until the message
   turns green again. Press **q** when you are done.
6. Make the STL. This takes a few minutes:

   ```bash
   python reconstrueer_vrij.py my_object
   ```

The table and the object are found automatically. The options `--voxel`, `--doos` and `--onderkant`
work the same way. With `--zonder-imu` you can switch the IMU off to compare.

## Good to know

- **Plain, shiny and transparent objects** scan poorly, because the Lite has no infrared projector.
  Stick on bits of printed tape or use matt chalk or scanning spray.
- **The bottom** is not scanned and is closed off flat.
- **Deep cavities** that the camera cannot see are filled in.
- **Small objects:** with `scannen.py --dichtbij` (close by) you can go as near as about 30 cm.

## Testing without a camera

`pip install open3d`, then `python test_simulatie.py`. This simulates a complete scan and compares the
STL with the real shape. It takes a few minutes. `python test_simulatie_vrij.py` does the same for the
variant without a mat, and `python test_simulatie_plato.py` for the turntable
(add `--hoog` for high resolution).
