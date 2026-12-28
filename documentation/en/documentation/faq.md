# Frequently asked questions (FAQ)

## The camera

**The app cannot find a camera.**
Check the cable, set up the [udev rule](installatie.md) on Linux and close other programs that use the camera.

**The app reports USB 2.**
Use a USB 3 cable in a USB 3 port. The large images arrive more slowly over USB 2.

**The app keeps saying *Not sharp*.**
Put the camera at 30 to 35 cm, add more soft light and start again. The camera then refocuses.

## The model

**There are holes or vertical stripes in the model.**
No surface was measured there. Take smaller steps (2 cm at the edge), complete all three rounds and avoid
overexposure. See [the ideal setup](opstelling.md).

**The dimensions are wrong.**
[Calibrate the mat](#calibrate-mat) and recalculate the scan with *Use the current mat calibration*.

**The app says that the mat is not flat.**
The paper has bumps. The software corrects for this, but for a better result stick the mat down again, over its
whole surface.

**Part of the mat is attached to the object.**
Under **Recalculate**, increase the value of *Trim bottom*.

**The bottom is flat.**
That is correct. The camera cannot see the bottom, so it is closed with a flat surface.

## Windows

**Does the scanner work on Windows?**
The software and all packages are suitable for it, but it has only been tested on Linux. So after
[installing](installatie.md), start with the camera test.

**The scan fails or no images are saved.**
Do not use accents or other special characters in the scanner's folder or in the name of a scan.

**Python reports *DLL load failed*.**
Install the latest [Visual C++ Redistributable (X64)](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
from Microsoft and restart the computer.

## Other

**Where are my scans?**
In the `workspace` folder, each in its own folder starting with `scan_`. Deleted scans are in `.prullenbak`.

**Can I use another camera, such as a RealSense?**
Not now. The code in `oakd.py` is made for Luxonis cameras.
