# Introduction

This scanner makes 3D models with a Luxonis OAK-D or OAK-D Lite camera. The software is written in Python and
was built and tested on Linux. It can also be installed on [Windows](installatie.md). You do everything from a
single app, in Dutch or English.

## What can you scan?

| What | Method | Result |
|---|---|---|
| Small object, up to about 17 cm | [On a turntable](draaiplateau.md) | STL, the most detail |
| Object up to 30 × 30 × 30 cm | [With a marker mat](markermat.md) | STL |
| Object, no printer needed | [Without a mat](zonder_mat.md) | STL, less accurate |
| Room | [Scan a room](ruimte.md) | PLY, STL and a floor plan in PDF |

## What do you need?

- An OAK-D or OAK-D Lite with a USB 3 cable.
- A computer with Linux or Windows (64-bit) and Python 3.10 to 3.14.
- A printer for the marker mat. The mat tells the software where the camera is.
- For small objects: a 260 mm turntable and a tripod.
- Two lamps with soft light.

## Quick start

1. [Install the software](installatie.md).
2. Print the mat for your way of scanning, stick it down flat and [measure it](#calibrate-mat).
3. Build [the ideal setup](opstelling.md).
4. Start the app with `python app.py` in the `workspace` folder and follow the steps on the screen.
