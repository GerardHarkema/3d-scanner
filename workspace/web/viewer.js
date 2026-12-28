// 3D-viewer voor STL en PLY. Maten in mm, z is omhoog.
import * as T from '/web/lib/three.js';
import {t, getal} from '/web/taal.js';

const mm = x => x >= 1000 ? getal(x / 1000, 2) + ' m' : getal(x, x < 100 ? 1 : 0) + ' mm';

export function leesModel(data, naam) {
  const g = /\.?ply$/i.test(naam) ? new T.PLYLoader().parse(data) : new T.STLLoader().parse(data);
  if (!g.attributes.position?.count) throw new Error(t('Dit bestand bevat geen 3D-model.'));
  return g;
}

export class Viewer {
  constructor(podium, opMaat) {
    this.podium = podium; this.opMaat = opMaat;
    this.r = new T.WebGLRenderer({antialias: true});
    this.r.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.r.localClippingEnabled = true;
    podium.append(this.r.domElement);
    this.scene = new T.Scene();
    this.cam = new T.PerspectiveCamera(40, 1, 1, 1e5);
    this.cam.up.set(0, 0, 1);
    this.licht = new T.DirectionalLight(0xffffff, 1.9);
    this.scene.add(new T.HemisphereLight(0xffffff, 0x7a8488, 2.4), this.licht, this.licht.target);
    this.knip = new T.Plane(new T.Vector3(0, 0, -1), 1e9);
    this.meten = false; this.punten = new T.Group(); this.scene.add(this.punten);
    this.draai = new T.OrbitControls(this.cam, this.r.domElement);
    this.draai.addEventListener('change', () => this.teken());
    this.kijker = new ResizeObserver(() => this.pas());
    this.kijker.observe(podium);
    let neer;
    this.r.domElement.addEventListener('pointerdown', e => neer = [e.clientX, e.clientY]);
    this.r.domElement.addEventListener('pointerup', e => {
      if (this.meten && neer && Math.hypot(e.clientX - neer[0], e.clientY - neer[1]) < 5) this.prik(e);
    });
  }
  toon(g) {
    if (!g.attributes.normal || g.index) g.computeVertexNormals();
    g.computeBoundingBox();
    this.doos = g.boundingBox.clone();
    this.kleuren = !!g.attributes.color;
    this.mat = new T.MeshStandardMaterial({color: this.kleuren ? 0xffffff : 0xc9d3cf, vertexColors: this.kleuren,
      roughness: .85, side: T.DoubleSide, clippingPlanes: [this.knip]});
    this.mesh = new T.Mesh(g, this.mat);
    this.scene.add(this.mesh);
    const m = this.doos.getSize(new T.Vector3()), n = Math.max(m.x, m.y);
    const stap = n > 1500 ? 500 : n > 250 ? 50 : 10, vakken = 2 * Math.ceil(n * .8 / stap);
    this.raster = new T.GridHelper(vakken * stap, vakken, 0x6d7a7d, 0x3b4549);
    this.raster.rotation.x = Math.PI / 2;
    const c = this.doos.getCenter(new T.Vector3());
    this.raster.position.set(c.x, c.y, Math.min(this.doos.min.z, 0) - n * .002);
    this.scene.add(this.raster);
    this.maattekst = `${mm(m.x)} × ${mm(m.y)} × ${mm(m.z)}`;
    this.opMaat(this.maattekst);
    this.pas(); this.richt('schuin');
  }
  richt(naam) {
    const c = this.doos.getCenter(new T.Vector3()), r = this.doos.getSize(new T.Vector3()).length() / 2;
    const d = new T.Vector3(...{schuin: [.55, -.9, .7], boven: [0, -.0001, 1], voor: [0, -1, .02], zij: [1, 0, .02]}[naam]).normalize();
    const hoek = Math.min(this.cam.fov, 2 * Math.atan(Math.tan(this.cam.fov * Math.PI / 360) * this.cam.aspect) * 180 / Math.PI);
    this.cam.position.copy(c).addScaledVector(d, 1.02 * r / Math.sin(hoek * Math.PI / 360));
    this.cam.near = r / 200; this.cam.far = r * 40; this.cam.updateProjectionMatrix();
    this.draai.target.copy(c); this.draai.update(); this.teken();
  }
  doorkijk(aan) { this.mat.side = aan ? T.FrontSide : T.DoubleSide; this.mat.needsUpdate = true; this.teken(); }
  effen(aan) {
    this.mat.vertexColors = this.kleuren && !aan; this.mat.color.set(this.mat.vertexColors ? 0xffffff : 0xc9d3cf);
    this.mat.needsUpdate = true; this.teken();
  }
  draad(aan) { this.mat.wireframe = aan; this.teken(); }
  snij(deel) { // 1 = alles, 0 = niets
    this.knip.constant = deel >= 1 ? 1e9 : this.doos.min.z + deel * (this.doos.max.z - this.doos.min.z);
    this.teken();
    return deel >= 1 ? t('alles') : mm(this.knip.constant - Math.min(this.doos.min.z, 0));
  }
  meet(aan) {
    this.meten = aan; this.wisMeting();
    this.opMaat(aan ? t('Klik twee punten aan op het model') : this.maattekst);
  }
  wisMeting() { this.punten.clear(); this.prikken = []; this.teken(); }
  prik(e) {
    const k = this.r.domElement.getBoundingClientRect(), s = new T.Raycaster();
    s.setFromCamera(new T.Vector2((e.clientX - k.left) / k.width * 2 - 1, 1 - (e.clientY - k.top) / k.height * 2), this.cam);
    const p = s.intersectObject(this.mesh).find(h => this.knip.distanceToPoint(h.point) >= 0)?.point;
    if (!p) return;
    if (this.prikken.length >= 2) this.wisMeting();
    this.prikken.push(p);
    const bol = new T.Mesh(new T.SphereGeometry(this.cam.position.distanceTo(p) * .006, 16, 12), new T.MeshBasicMaterial({color: 0xff7a45, depthTest: false}));
    bol.position.copy(p); bol.renderOrder = 2; this.punten.add(bol);
    if (this.prikken.length === 2) {
      const [a, b] = this.prikken, l = new T.Line(new T.BufferGeometry().setFromPoints([a, b]), new T.LineBasicMaterial({color: 0xff7a45, depthTest: false}));
      l.renderOrder = 2; this.punten.add(l);
      this.opMaat(t('Afstand {a}  (hoogteverschil {h})', {a: mm(a.distanceTo(b)), h: mm(Math.abs(a.z - b.z))}));
    } else this.opMaat(t('Klik het tweede punt aan'));
    this.teken();
  }
  pas() {
    const {clientWidth: b, clientHeight: h} = this.podium;
    if (!b || !h) return;
    this.r.setSize(b, h); this.cam.aspect = b / h; this.cam.updateProjectionMatrix(); this.teken();
  }
  teken() {
    if (this.wacht || this.weg) return;
    this.wacht = requestAnimationFrame(() => {
      this.wacht = 0;
      this.licht.position.copy(this.cam.position); this.licht.target.position.copy(this.draai.target);
      this.r.setClearColor(0x20262a);
      this.r.render(this.scene, this.cam);
    });
  }
  sluit() {
    this.weg = true; cancelAnimationFrame(this.wacht); this.kijker.disconnect(); this.draai.dispose();
    this.mesh?.geometry.dispose(); this.mat?.dispose(); this.r.dispose(); this.r.forceContextLoss(); this.r.domElement.remove();
  }
}
