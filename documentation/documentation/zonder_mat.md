# Object without a mat

Useful if you have no printer. The software follows recognisable points in the image and uses the motion sensor
(IMU) of the camera. This method is less accurate than scanning with a mat.

1. Lay a newspaper or other busily printed paper flat, about 60 × 60 cm, and put the object on it.
2. In the app, choose **Scan an object** and then **Without mat**.
3. Point the camera at the object from above at an angle and start capturing.
4. Walk three full rounds: low, at an angle and high. End where you started.
5. If you see *Lost track*, go back to a position where you just were.

An OAK-D Lite without an IMU also works, but is more sensitive to fast movements.

## With separate commands

Run the commands in the `workspace` folder, with the Python environment activated.

```bash
python scannen_vrij.py my_object
python reconstrueer_vrij.py my_object
```
