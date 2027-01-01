# The app

Open a terminal in the `OAK-D-3D-scanner` folder and start the app:

::::{tab-set}
:sync-group: systeem

:::{tab-item} Linux
:sync: linux

```bash
./start.sh
```

`./start.sh --snelkoppeling` adds the app to the application menu.
:::

:::{tab-item} Windows
:sync: windows

Double-click `start.bat`, or type this in the Command Prompt:

```bat
start.bat
```

Leave the black window open while you use the app. You can also make a
[shortcut on the desktop](#windows-shortcut).
:::
::::

The app opens in its own window or in your browser. It only runs on your own computer and cannot be reached from
the network. The app starts in Dutch the first time: choose **English** at the bottom left.

If a tab or window of the app is still open from last time, the app uses that one instead of opening a new one. The
page reconnects by itself. A web page cannot bring itself to the front, so look for the tab with a dot (●) before
its name.

## Making a scan

1. Choose **Scan an object** or **Scan a room**, and then how you want to scan.
2. Click **Start camera**. The top of the screen always tells you what to do.
3. Start capturing with the button or the **space bar**.
4. Click **Done, build the model**. The calculation takes a few minutes.

![Preparing a scan on the turntable](../images/en/app_voorbereiden.png)

![While capturing, with the disc at the bottom right](../images/en/app_opname.png)

The disc at the bottom right shows from above where you already have images. The outer ring is the low round, the
centre is the high one. Green is enough, yellow is too few and grey is nothing yet.

## Viewing the result

- **3D model:** drag to rotate, scroll to zoom and drag with the right mouse button to pan.
- **Measure:** click two points to get the distance.
- **Cut off at:** cuts the model at a height so you can look inside.
- **Images:** all captured photos. Look here first if a model is disappointing.
- **Recalculate:** with more detail, a different scan area or a different bottom.

Open other STL and PLY files by dragging them into the window.

## Language

Choose Dutch or English at the bottom left. To add a language:

1. In the `workspace` folder, copy `web/talen/en.json` to, for example, `web/talen/de.json`.
2. Change `naam` (the name of the language) and `opmaak` (the format code, such as `de-DE`), and translate the
   text to the right of each colon. Keep words in braces, such as `{n}`.
3. Check it with `python test_talen.py`.
