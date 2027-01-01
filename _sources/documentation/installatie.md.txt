# Installation

You need Python 3.10 to 3.14. Choose your system:

::::{tab-set}
:sync-group: systeem

:::{tab-item} Linux
:sync: linux

1. Get the code:

   ```bash
   git clone https://github.com/Mechatorium/OAK-D-3D-scanner.git
   cd OAK-D-3D-scanner
   ```

2. Give your user access to the camera. You only do this once:

   ```bash
   echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
   sudo udevadm control --reload-rules && sudo udevadm trigger
   ```

3. Reconnect the camera, to a USB 3 port.
4. Start the app:

   ```bash
   ./start.sh
   ```
:::

:::{tab-item} Windows
:sync: windows

1. Install the [Python install manager](https://www.python.org/downloads/windows/). Then open the
   **Command Prompt** (search for `cmd` in the Start menu) and install Python 3.13:

   ```bat
   py install 3.13
   ```

2. Open [the code on GitHub](https://github.com/Mechatorium/OAK-D-3D-scanner), choose **Code** and **Download ZIP**,
   and extract the file. Rename the extracted folder `OAK-D-3D-scanner-main` to `OAK-D-3D-scanner` and put it in a
   short location without accents or other special characters, such as `C:\OAK-D-3D-scanner`. You should see
   `start.bat` and the `workspace` folder directly inside it.
3. Connect the camera to a USB 3 port. Windows does not need the udev rule that Linux uses.
4. Double-click `start.bat`. If Windows shows a warning about an unknown publisher, choose **More info** and
   **Run anyway**.
:::
::::

The start script creates a Python environment in the `.venv` folder if needed, installs the packages and opens
the app. The first time takes a few minutes and needs an internet connection. After that the app starts right away. After
an update, the script only installs the packages again if the list has changed.

(manual-install)=
## Installing by hand

You need these steps for the camera test and the other separate commands. If you have used the start script,
`.venv` already exists and you can skip the lines with `venv .venv` and `pip install`. Open a terminal in the
`OAK-D-3D-scanner` folder:

::::{tab-set}
:sync-group: systeem

:::{tab-item} Linux
:sync: linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r workspace/requirements.txt
cd workspace
```
:::

:::{tab-item} Windows
:sync: windows

```bat
py -V:3.13 -m venv .venv
.venv\Scripts\activate
pip install -r workspace\requirements.txt
cd workspace
```
:::
::::

## Camera software from Luxonis

The start script and the `pip install` step above also install the camera software, DepthAI v3. You do not have to install
anything else for the scanner. Luxonis, the maker of the camera, has its own instructions (in English):

- [Installing DepthAI v3](https://docs.luxonis.com/software-v3/depthai/) on Linux and Windows.
- [Connecting the camera over USB](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide): access on Linux, choosing a cable, and what to do if
  the camera is not found or drops out.
- [OAK Viewer](https://docs.luxonis.com/software-v3/depthai/tools/oak-viewer): an optional program for Linux and Windows to view the camera image and
  check that the camera works. Close it before you start the scanner.

Use the DepthAI **v3** pages. Older Luxonis pages describe v2, which does not work with this scanner.

## Testing the camera

First activate the Python environment and go to the `workspace` folder, as described under
[Installing by hand](#manual-install).

```bash
python cameratest.py            # with the marker mat in view, from about 50 cm
python cameratest.py --hoog     # colour camera above the turntable, from about 30 cm
```

The first test shows whether the mat is recognised and how far off the measured depth is. The second measures
how sharp the colour camera is and saves a photo as `cameratest_hoog.jpg`.

## Testing without a camera

These tests simulate a complete scan and compare the model with the true shape. Run them in the
`workspace` folder too.

```bash
pip install open3d                       # only needed for these tests
python test_simulatie_plato.py --hoog    # turntable, high resolution
python test_simulatie_plato.py           # turntable, normal resolution
python test_simulatie.py                 # marker mat
python test_simulatie_vrij.py            # without a mat
python test_simulatie_ruimte.py          # room
```

(windows-shortcut)=
## Shortcut on Windows

1. Right-click the desktop and choose **New** and **Shortcut**.
2. Enter this location: `C:\OAK-D-3D-scanner\start.bat`
3. Name it *3D-scanner*.

The `--snelkoppeling` option of `start.sh` only works on Linux.
