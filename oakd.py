"""Aansturing van de OAK-D Lite (DepthAI v3).

We gebruiken alleen de twee zwart-witcamera's: die hebben een global shutter en vaste
focus. Het gerectificeerde linkerbeeld en de dieptekaart delen dezelfde pixels, dus
markers en diepte passen altijd precies op elkaar. Kleur is voor STL niet nodig.
"""
from datetime import timedelta

import depthai as dai
import numpy as np

BREED, HOOG = 640, 480
LINKS, RECHTS = dai.CameraBoardSocket.CAM_B, dai.CameraBoardSocket.CAM_C


class Camera:
    def __init__(self, fps=20, dichtbij=False, max_belichting_ms=6.0):
        self.fps, self.dichtbij, self.belichting = fps, dichtbij, max_belichting_ms

    def __enter__(self):
        self.pipeline = p = dai.Pipeline()
        p.__enter__()
        try:
            self._start(p)
        except BaseException:
            p.__exit__(None, None, None)
            raise
        return self

    def _start(self, p):
        self.device = p.getDefaultDevice()
        uit = []
        for socket in (LINKS, RECHTS):
            cam = p.create(dai.node.Camera).build(socket)
            # korte belichting voorkomt bewegingsonscherpte bij scannen uit de hand
            cam.initialControl.setAutoExposureLimit(int(self.belichting * 1000))
            uit.append(cam.requestOutput((BREED, HOOG), fps=self.fps))

        stereo = p.create(dai.node.StereoDepth)
        stereo.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.DEFAULT)
        uit[0].link(stereo.left)
        uit[1].link(stereo.right)
        stereo.setDepthAlign(dai.StereoDepthConfig.AlgorithmControl.DepthAlign.RECTIFIED_LEFT)
        stereo.setLeftRightCheck(True)
        stereo.setSubpixel(True)
        stereo.setSubpixelFractionalBits(3)
        stereo.setExtendedDisparity(self.dichtbij)
        cfg = stereo.initialConfig
        cfg.setMedianFilter(dai.MedianFilter.KERNEL_5x5)
        cfg.setDepthUnit(dai.StereoDepthConfig.AlgorithmControl.DepthUnit.MILLIMETER)
        # filters die gaten opvullen of beelden mengen vervalsen de vorm: uit
        cfg.postProcessing.temporalFilter.enable = False
        cfg.postProcessing.spatialFilter.enable = False
        cfg.postProcessing.holeFilling.enable = False
        cfg.postProcessing.decimationFilter.decimationFactor = 1
        cfg.postProcessing.speckleFilter.enable = True

        sync = p.create(dai.node.Sync)
        sync.setSyncThreshold(timedelta(seconds=0.5 / self.fps))
        stereo.rectifiedLeft.link(sync.inputs["links"])
        stereo.depth.link(sync.inputs["diepte"])
        self.rij = sync.out.createOutputQueue(maxSize=2, blocking=False)
        p.start()

    def __exit__(self, *a):
        self.pipeline.__exit__(*a)

    def lees(self):
        """Geeft (grijsbeeld uint8, diepte uint16 in mm, K 3x3)."""
        g = self.rij.get()
        links, diepte = g["links"], g["diepte"]
        K = np.array(diepte.getTransformation().getIntrinsicMatrix(), float)
        grijs = links.getCvFrame()
        if grijs.ndim == 3:
            grijs = grijs[..., 0]
        d = diepte.getFrame()
        if grijs.shape != d.shape:
            raise RuntimeError(f"Beeld {grijs.shape} en diepte {d.shape} verschillen in maat")
        return np.ascontiguousarray(grijs), np.array(d, np.uint16), K
