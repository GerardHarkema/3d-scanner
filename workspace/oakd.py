"""Aansturing van de OAK-D (Lite) (DepthAI v3).

Camera gebruikt alleen de twee zwart-witcamera's: die hebben een global shutter en vaste
focus. Het gerectificeerde linkerbeeld en de dieptekaart delen dezelfde pixels, dus
markers en diepte passen altijd precies op elkaar. Kleur is voor STL niet nodig.

KleurCamera gebruikt juist alleen de kleurencamera, op volle resolutie, voor een object dat stilstaat.
"""
import time
from datetime import timedelta

import cv2
import depthai as dai
import numpy as np

from mat import herstel_midden

BREED, HOOG = 640, 480
LINKS, RECHTS = dai.CameraBoardSocket.CAM_B, dai.CameraBoardSocket.CAM_C
KLEUR = dai.CameraBoardSocket.CAM_A


class Camera:
    def __init__(self, fps=20, dichtbij=False, max_belichting_ms=6.0, imu=False):
        self.fps, self.dichtbij, self.belichting = fps, dichtbij, max_belichting_ms
        self.wil_imu, self.imu_rij, self.R_ic = imu, None, None
        self.tijd = 0.0                                       # tijdstip van het laatste beeld (s)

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
        if self.wil_imu:
            self._start_imu(p)
        p.start()

    def _start_imu(self, p):
        """Zet de IMU aan, als deze camera er een heeft."""
        naam = self.device.getConnectedIMU()
        if not naam or naam.upper() in ("NONE", "UNKNOWN"):
            return
        imu = p.create(dai.node.IMU)
        imu.enableIMUSensor([dai.IMUSensor.ACCELEROMETER_UNCALIBRATED,
                             dai.IMUSensor.GYROSCOPE_UNCALIBRATED], 200)
        imu.setBatchReportThreshold(5)
        imu.setMaxBatchReports(20)
        self.imu_rij = imu.out.createOutputQueue(maxSize=100, blocking=False)
        try:                                                   # stand van de IMU t.o.v. de camera
            kal = self.device.readCalibration()
            R = np.array(kal.getStereoLeftRectificationRotation()) \
                @ np.array(kal.getImuToCameraExtrinsics(LINKS))[:3, :3]
            if np.allclose(R @ R.T, np.eye(3), atol=0.01) and np.linalg.det(R) > 0:
                self.R_ic = R
        except RuntimeError:
            pass                                               # wordt later uit de scan bepaald

    def lees_imu(self):
        """Nieuwe metingen: [tijd (s), gyro xyz (rad/s), versnelling xyz (m/s2)]."""
        uit = []
        while self.imu_rij is not None and (g := self.imu_rij.tryGet()) is not None:
            for q in g.packets:
                w, a = q.gyroscope, q.acceleroMeter
                uit.append([w.getTimestampDevice().total_seconds(), w.x, w.y, w.z, a.x, a.y, a.z])
        return uit

    def __exit__(self, *a):
        self.pipeline.__exit__(*a)

    def lees(self):
        """Geeft (grijsbeeld uint8, diepte uint16 in mm, K 3x3)."""
        g = self.rij.get()
        links, diepte = g["links"], g["diepte"]
        self.tijd = links.getTimestampDevice().total_seconds()
        K = np.array(diepte.getTransformation().getIntrinsicMatrix(), float)
        grijs = links.getCvFrame()
        if grijs.ndim == 3:
            grijs = grijs[..., 0]
        d = diepte.getFrame()
        if grijs.shape != d.shape:
            raise RuntimeError(f"Beeld {grijs.shape} en diepte {d.shape} verschillen in maat")
        return np.ascontiguousarray(grijs), np.array(d, np.uint16), herstel_midden(K, d.shape[1])


class KleurCamera:
    """De kleurencamera op volle resolutie. Heeft geen dieptebeeld."""

    wil_imu, imu_rij, R_ic = False, None, None

    def __init__(self, fps=5, max_belichting_ms=20.0):
        self.fps, self.belichting = fps, max_belichting_ms
        self.tijd, self.lens, self.vast = 0.0, -1, None
        self.K, self.vervorming = None, np.zeros(14)
        self.klaar_na = 0.0

    def __enter__(self):
        self.pipeline = p = dai.Pipeline()
        p.__enter__()
        try:
            self._start(p)
        except BaseException:
            p.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *a):
        self.pipeline.__exit__(*a)

    def _start(self, p):
        self.device = p.getDefaultDevice()
        eig = [f for f in self.device.getConnectedCameraFeatures() if f.socket == KLEUR]
        if not eig:
            raise RuntimeError("Deze camera heeft geen kleurencamera, dus scannen op hoge resolutie kan niet.")
        self.autofocus = eig[0].hasAutofocus
        cam = p.create(dai.node.Camera).build(KLEUR)
        c = cam.initialControl
        # het plateau staat stil, dus liever iets langer belichten dan meer ruis
        c.setAutoExposureLimit(int(self.belichting * 1000))
        c.setAntiBandingMode(dai.CameraControl.AntiBandingMode.MAINS_50_HZ)
        c.setSharpness(0)                                      # kunstmatige randen storen het vergelijken
        c.setLumaDenoise(1)
        if self.autofocus:
            c.setAutoFocusMode(dai.CameraControl.AutoFocusMode.CONTINUOUS_PICTURE)
        self.rij = cam.requestFullResolutionOutput(type=dai.ImgFrame.Type.NV12, fps=self.fps) \
            .createOutputQueue(maxSize=1, blocking=False)
        self.stuur = cam.inputControl.createInputQueue()
        p.start()

    def _lens_uit_kalibratie(self, b, h):
        """Fabriekswaarden, alleen als beginpunt: hoog.py bepaalt ze opnieuw uit de markers."""
        K, d = np.array([[0.73 * b, 0, b / 2 - 0.5], [0, 0.73 * b, h / 2 - 0.5], [0, 0, 1]]), np.zeros(14)
        try:
            kal = self.device.readCalibration()
            q = np.array(kal.getCameraIntrinsics(KLEUR, b, h), float)
            if 0.6 < q[0, 0] / b < 0.95:
                K[0, 0] = K[1, 1] = (q[0, 0] + q[1, 1]) / 2
                if np.abs(q[:2, 2] / (b, h) - 0.5).max() < 0.05:
                    K[:2, 2] = q[:2, 2]
                v = np.array(kal.getDistortionCoefficients(KLEUR), float).ravel()[:14]
                if np.isfinite(v).all():
                    d[:len(v)] = v
        except RuntimeError as e:
            print("Geen fabriekskalibratie van de kleurencamera:", e)
        self.K, self.vervorming = K, d

    def _meet_in_midden(self, b, h):
        """Belichting en scherpstelling op het plateau: een donkere achtergrond maakt wit anders veel te licht."""
        vak = int(0.3 * b), int(0.3 * h), int(0.4 * b), int(0.4 * h)

        def vul(c):
            c.setAutoExposureRegion(*vak)
            if self.autofocus:
                c.setAutoFocusRegion(*vak)
        self._regel(vul)

    def _regel(self, vul):
        c = dai.CameraControl()
        vul(c)
        self.stuur.send(c)
        self.klaar_na = time.monotonic() + 1.0                 # de lens heeft even nodig

    def stel_scherp(self):
        """Laat de camera weer zelf scherpstellen."""
        self.vast = None
        if self.autofocus:
            self._regel(lambda c: c.setAutoFocusMode(dai.CameraControl.AutoFocusMode.CONTINUOUS_PICTURE))

    def zet_scherpstelling_vast(self):
        if not self.autofocus:
            return
        if self.lens > 0:
            self.vast = self.lens
            self._regel(lambda c: c.setManualFocus(self.vast))
        else:                                                  # stand onbekend: laat de lens staan waar hij staat
            self._regel(lambda c: c.setAutoFocusMode(dai.CameraControl.AutoFocusMode.OFF))

    def scherpstelling_klaar(self):
        return time.monotonic() > self.klaar_na

    def lees_imu(self):
        return []

    def lees(self):
        """Geeft (grijsbeeld uint8, None, K 3x3)."""
        m = self.rij.get()
        self.tijd, self.lens = m.getTimestampDevice().total_seconds(), m.getLensPosition()
        grijs = cv2.cvtColor(m.getCvFrame(), cv2.COLOR_BGR2GRAY)
        if self.K is None:
            self._lens_uit_kalibratie(grijs.shape[1], grijs.shape[0])
            self._meet_in_midden(grijs.shape[1], grijs.shape[0])
        return grijs, None, self.K
