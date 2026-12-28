"""De OAK-D (Lite) met het volledige beeld van de sensor, voor de ruimtescanner.

De objectscanner gebruikt 640x480. Een kamer heeft meer aan een breder en scherper beeld: op
3 m afstand is de diepte uit 1280x800 ongeveer twee keer zo nauwkeurig.
"""
from datetime import timedelta

from oakd import LINKS, RECHTS, Camera, dai


class RuimteCamera(Camera):
    """OAK-D (Lite) met het volledige beeld van de zwart-witsensoren."""

    def __init__(self, fps=10, max_belichting_ms=8.0, imu=True):
        super().__init__(fps, False, max_belichting_ms, imu)

    def _start(self, p):
        self.device = p.getDefaultDevice()
        maat = [(c.width, c.height) for c in self.device.getConnectedCameraFeatures() if c.socket == LINKS]
        self.sensor = maat[0] if maat else (640, 480)
        # hele sensor, zonder uitsnede: 1280x800 (OAK-D) of 640x480 (Lite)
        self.maat = (1280, 800) if self.sensor[0] / self.sensor[1] > 1.5 else (640, 480)
        uit = []
        for socket in (LINKS, RECHTS):
            cam = p.create(dai.node.Camera).build(socket)
            cam.initialControl.setAutoExposureLimit(int(self.belichting * 1000))
            uit.append(cam.requestOutput(self.maat, fps=self.fps))
        stereo = p.create(dai.node.StereoDepth)
        stereo.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.DEFAULT)
        uit[0].link(stereo.left)
        uit[1].link(stereo.right)
        stereo.setDepthAlign(dai.StereoDepthConfig.AlgorithmControl.DepthAlign.RECTIFIED_LEFT)
        stereo.setLeftRightCheck(True)
        stereo.setSubpixel(True)
        stereo.setSubpixelFractionalBits(3)
        cfg = stereo.initialConfig
        cfg.setMedianFilter(dai.MedianFilter.KERNEL_5x5)
        cfg.setDepthUnit(dai.StereoDepthConfig.AlgorithmControl.DepthUnit.MILLIMETER)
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
        if self.wil_imu:
            self._start_imu(p)
        p.start()
