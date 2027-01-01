# Scanning a room

You get a 3D model of the room and a floor plan with dimensions, which you can print to scale or open in FreeCAD.

:::{note}
The room scanner has been tested with a simulated room. In a real room, always check a few dimensions.
:::

1. Turn on the lights. Hang newspapers or sheets of text on bare walls, otherwise the camera measures nothing
   there.
2. Choose **Scan a room**. Stand in the middle, 1 to 3 m from the walls, and aim at a corner with things in it.
3. Walk and turn calmly around three times: straight ahead, angled up and angled down.
4. End where you started. Do not move anything along the way.

![Floor plan of a simulated room](../images/en/plattegrond.png)

On the floor plan, a black line is a measured wall. Blue is an opening, such as a door. Dashed means it was not
measured as a wall.

**FreeCAD.** The floor plan is also saved as a FreeCAD file (`.FCStd`), in millimetres. It contains the drawing
with dimensions and the walls in 3D, up to the measured ceiling height. Hide the group *Walls in 3D* with the space bar to
see only the drawing. The camera only sees the inside of a wall, so every wall is drawn 10 cm thick. An opening runs
up to the ceiling, and a transparent wall was not measured. If the ceiling was not measured, the walls are
2.5 m high. For an older scan, use *Recalculate* to create the file.

**Scale.** Measure one wall. If it is not right, enter the **Scale correction** under **Recalculate**: the measured
length divided by the length on the floor plan.

## With separate commands

Run the commands in the `workspace` folder, with the Python environment activated.

```bash
python ruimte_scannen.py living_room
python ruimte_model.py living_room
```
