import {Viewer, leesModel} from '/web/viewer.js';
import {t, vertaal, getal, datum, taal, talen, kiesTaal, beginTaal, onthoudTaal} from '/web/taal.js';

const $ = (s, w = document) => w.querySelector(s);
const hoofd = $('#hoofd');
const SOORT = {mat: 'Object met mat', plato: 'Object op draaiplateau', vrij: 'Object zonder mat', ruimte: 'Ruimte'};
const kort = n => n.replace(/^scan_/, '').replaceAll('_', ' ');
const url = (naam, wat) => `/api/scan/${encodeURIComponent(naam)}/${wat}`;
let scans = [], toestand = {}, scherm = {soort: 'start'}, viewer = null, verzoek = 0;

// Kleine helper: maakt elementen zonder tekst als HTML te lezen, want namen komen van buiten.
function el(tag, eig = {}, ...kinderen) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(eig)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && typeof v !== 'string') e[k] = v;
    else if (v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kinderen.filter(k => k !== null && k !== undefined));
  return e;
}
let meldtijd;
function meld(tekst) {
  $('#melding').textContent = tekst; $('#melding').classList.add('aan');
  clearTimeout(meldtijd); meldtijd = setTimeout(() => $('#melding').classList.remove('aan'), 5000);
}
async function haal(pad) {
  const r = await fetch(pad);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).fout || t('Laden is mislukt.'));
  return r;
}
async function doe(pad, inhoud = {}) {
  const r = await fetch(pad, {method: 'POST', headers: {'X-Scanner': '1', 'X-Taal': taal(), 'Content-Type': 'application/json'}, body: JSON.stringify(inhoud)})
    .catch(() => { throw new Error(t('De app reageert niet. Start hem opnieuw, dan maakt dit tabblad vanzelf weer verbinding.')); });
  const d = await r.json();
  if (!r.ok) throw new Error(d.fout);
  return d;
}
const veilig = f => async (...a) => { try { await f(...a); } catch (e) { meld(vertaal(e.message)); } };
function vraag({titel, tekst = '', knop, veld, waarde}) {
  const d = $('#vraag'), l = $('label', d), i = $('input', d);
  $('h3', d).textContent = titel; $('p', d).textContent = tekst; $('[value=ja]', d).textContent = knop;
  l.hidden = !veld; $('span', l).textContent = veld || ''; i.value = waarde || '';
  d.returnValue = ''; d.showModal(); if (veld) i.select(); else $('[value=ja]', d).focus();
  // Enter in het invoerveld hoort bij de bevestiging, niet bij de eerste knop
  i.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); d.close('ja'); } };
  return new Promise(ok => d.addEventListener('close', () => ok(d.returnValue === 'ja' ? (veld ? i.value : true) : null), {once: true}));
}

function wissel(nieuw, ...inhoud) {
  viewer?.sluit(); viewer = null; verzoek++;
  $('#live')?.removeAttribute('src');                         // sluit de verbinding van het livebeeld
  scherm = nieuw;
  hoofd.replaceChildren(...inhoud);
  tekenLijst();
}
const opnameBezig = () => ['verbinden', 'beeld'].includes(toestand.opname?.staat);

// ---------------------------------------------------------------- lijst links
function tekenLijst() {
  const actief = scherm.soort === 'scan' ? scherm.naam : null;
  $('#scans').replaceChildren(...(scans.length ? scans.map(s => el('li', {},
    el('button', {'aria-current': String(s.naam === actief), onclick: () => openScan(s.naam)},
      el('img', {src: url(s.naam, '0000_grijs.png'), alt: '', loading: 'lazy'}),
      el('span', {}, el('b', {title: kort(s.naam)}, kort(s.naam)), el('small', {}, onderschrift(s))))))
    : [el('li', {class: 'leeg'}, t('Nog geen scans.'))]));
}
function onderschrift(s) {
  const taak = toestand.taak;
  if (taak?.scan === s.naam && taak.staat === 'bezig') return t('Model maken…');
  return `${t(SOORT[s.soort])}, ${s.bestanden.stl || s.bestanden.ply ? t('model klaar') : t('{n} beelden', {n: s.beelden})}`;
}
let lijstTekst = '';
async function laadScans() {
  const lijst = await (await haal('/api/scans')).text();
  if (lijst !== lijstTekst) { lijstTekst = lijst; scans = JSON.parse(lijst); tekenLijst(); }
}

// ---------------------------------------------------------------- beginscherm en voorbereiding
function start() {
  wissel({soort: 'start', her: start}, el('div', {class: 'blad'},
    el('h1', {}, t('Wat wil je scannen?')),
    el('p', {class: 'zacht'}, t('Sluit de camera aan op een USB 3-poort. Je kunt links ook een eerdere scan openen, of een STL- of PLY-bestand in dit venster slepen.')),
    el('div', {class: 'keuzes'},
      el('button', {class: 'keuze', style: 'text-align:left', onclick: () => bereidVoor('object')}, el('b', {}, t('Een object')), el('p', {}, t('Tot 30 × 30 × 30 cm. Je loopt er met de camera omheen en krijgt een gesloten STL.'))),
      el('button', {class: 'keuze', style: 'text-align:left', onclick: () => bereidVoor('ruimte')}, el('b', {}, t('Een ruimte')), el('p', {}, t('Een hele kamer. Je krijgt een 3D-model en een plattegrond met maten, op schaal te printen en voor FreeCAD.'))))));
}
const STAPPEN = {
  mat: ['Leg de geprinte markermat vlak neer en zet het object in het midden.', 'Start de opname en loop er rustig omheen, op 45 tot 80 cm afstand.',
    'Maak drie rondes: laag, schuin en hoog. Het schijfje rechtsonder kleurt groen waar je genoeg hebt.'],
  plato: ['Leg de ronde mat op het plateau, met het midden op de draaias, en zet het object in het midden. Zet het vast met een stukje kneedgum.',
      'Zet de camera stil neer op ongeveer 40 cm, schuin naar beneden gericht. Zorg voor veel, gelijkmatig licht en een rustige achtergrond.',
      'Start de opname en draai het plateau langzaam rond aan de rand. Houd je hand uit beeld en weg van de markers.',
      'Zet na elke ronde de camera op een andere hoogte: laag, schuin en hoog. De app zegt wanneer een ronde compleet is.'],
  plato_hoog: ['Leg de ronde mat op het plateau, met het midden op de draaias, en zet het object in het midden. Zet het vast met een stukje kneedgum.',
      'Zet de camera stevig neer op 30 tot 35 cm, gericht op het midden. Kijk bovenin of het beeld scherp is en start dan de opname.',
      'Draai het plateau ongeveer 2 cm verder, laat los en houd het stil tot de app tikt. Herhaal dit tot de ronde compleet is.',
      'Zet na elke ronde de camera op een andere hoogte, maar op dezelfde afstand: laag, schuin en hoog.'],
  vrij: ['Leg een krant of ander druk bedrukt papier neer en zet het object erop.', 'Richt schuin van boven op het object en start de opname.',
    'Maak drie hele rondes: laag, schuin en hoog. Eindig waar je begon.'],
  ruimte: ['Doe het licht aan. Hangt er weinig aan de muren, plak er dan wat vellen papier met tekst of kranten op.',
    'Ga in het midden staan, op 1 tot 3 m van de wanden, en richt op een hoek met spullen.',
    'Draai en loop rustig drie keer rond: recht vooruit, schuin omhoog zodat het plafond in beeld is, en schuin omlaag naar de vloer.',
    'Eindig waar je begon. Verplaats onderweg niets en laat niemand door het beeld lopen.'],
};
// ---------------------------------------------------------------- mat kalibreren
const matTekst = k => k ? t('Gekalibreerd op {datum}: {b} × {h} mm, dus geprint op {pb} % (breedte) en {ph} % (hoogte).',
  {datum: datum(k.tijd, {dateStyle: 'long'}), b: getal(k.breedte), h: getal(k.hoogte), pb: getal(100 * k.schaal[0]), ph: getal(100 * k.schaal[1])})
  : t('Deze mat is nog niet gekalibreerd.');
const haalMat = async soort => (await haal('/api/mat/' + soort)).json();
const MATTEN = {
  mat: {naam: 'Markermat', plaat: '/web/meten.svg', a: 'A. Breedte (mm)', b: 'B. Hoogte (mm)', hoe: 'Meet van zwarte rand tot zwarte rand, zo mogelijk op een halve millimeter nauwkeurig.',
    alt: 'Vel met 5 bij 3 markers. A loopt van de linkerrand van de eerste marker tot de rechterrand van de vijfde. B loopt van de bovenrand van de bovenste marker tot de onderrand van de onderste.'},
  plato: {naam: 'Draaiplateau', plaat: '/web/meten_plato.svg', a: 'A. Tussen de twee streepjes A (mm)', b: 'B. Van de rechte kant tot streepje B (mm)', hoe: 'Meet één helft na, zo mogelijk op een halve millimeter nauwkeurig.',
    alt: 'Halve schijf met markers. A is de afstand tussen de twee streepjes aan de rechte kant. B loopt van de rechte kant tot het streepje bovenaan.'}};
const kalibreer = veilig(async (soort = 'mat', terug = null) => {
  if (opnameBezig()) return meld(t('Rond eerst de opname af.'));
  const {hoort, kalibratie: k} = await haalMat(soort), M = MATTEN[soort];
  const veld = (naam, titel, uitleg) => {
    const i = el('input', {type: 'number', step: '0.1', min: String(Math.round(hoort[naam] * .7)), max: String(Math.round(hoort[naam] * 1.1)), required: true, value: k ? String(k[naam]) : ''});
    return [i, el('label', {class: 'veld'}, el('span', {}, titel), i, el('br'), el('small', {}, uitleg))];
  };
  const [b, bv] = veld('breedte', t(M.a), t('Hoort {maat} te zijn.', {maat: getal(hoort.breedte, 0)}));
  const [h, hv] = veld('hoogte', t(M.b), t('Hoort {maat} te zijn.', {maat: getal(hoort.hoogte, 0)}));
  const verder = () => terug ? terug() : kalibreer(soort);
  wissel({soort: 'kalibreren', her: () => kalibreer(soort, terug)}, el('form', {class: 'blad', onsubmit: veilig(async e => {
    e.preventDefault();
    await doe('/api/mat/' + soort, {breedte: b.valueAsNumber, hoogte: h.valueAsNumber});
    meld(t('De kalibratie is opgeslagen.')); verder();
  })},
    el('h1', {}, t('Mat kalibreren')),
    terug ? null : el('div', {class: 'tabs', role: 'tablist', style: 'margin:0 0 14px'}, ...Object.entries(MATTEN).map(([s, m]) =>
      el('button', {type: 'button', role: 'tab', 'aria-selected': String(s === soort), onclick: () => kalibreer(s)}, t(m.naam)))),
    el('p', {}, t('Een printer maakt de mat vaak net iets kleiner of groter. Meet één geprint vel na, dan kloppen de maten van je scans.')),
    el('p', {class: 'zacht'}, matTekst(k)),
    el('img', {class: 'meetplaat', src: M.plaat, alt: t(M.alt)}),
    el('p', {}, t(M.hoe)),
    bv, hv,
    el('div', {class: 'rij'}, el('button', {class: 'hoofdknop'}, t('Opslaan')),
      terug ? el('button', {type: 'button', onclick: terug}, t('Terug')) : null,
      k ? el('button', {type: 'button', class: 'stil', onclick: veilig(async () => {
        if (await vraag({titel: t('Kalibratie wissen?'), tekst: t('Nieuwe scans gaan dan weer uit van een mat die op 100 % geprint is.'), knop: t('Wissen')})) {
          await doe('/api/mat/' + soort); meld(t('De kalibratie is gewist.')); verder();
        }
      })}, t('Kalibratie wissen')) : null),
    el('p', {class: 'zacht', style: 'margin-top:18px'}, t('Dit geldt voor nieuwe scans. Bij een eerdere scan kun je deze kalibratie kiezen onder Opnieuw berekenen. Print je een nieuwe mat, meet dan opnieuw.'))));
  b.focus();
});
$('#kalibreer').onclick = () => kalibreer();

function bereidVoor(wat, manier = 'mat', ingevuld = '', hogeResolutie = true) {
  if (opnameBezig()) return live();
  let soort = wat === 'ruimte' ? 'ruimte' : manier;
  const hoog = el('input', {type: 'checkbox', checked: hogeResolutie, onchange: () => vul()});
  const hoogRegel = el('label', {class: 'veld'}, el('span', {}, hoog, ' ' + t('Hoge resolutie')),
    el('small', {}, t('Veel meer detail. Je draait in stapjes en houdt het plateau steeds even stil. Zonder dit vinkje draai je langzaam door.')));
  const opnamesoort = () => soort === 'plato' && hoog.checked ? 'plato_hoog' : soort;
  const stappen = el('ol', {class: 'stappen'});
  const matregel = el('p', {class: 'zacht'});
  const vul = () => { stappen.replaceChildren(...STAPPEN[opnamesoort()].map(s => el('li', {}, t(s)))); hoogRegel.hidden = soort !== 'plato'; vulMat(soort); };
  const vulMat = m => {
    matregel.replaceChildren(); matregel.hidden = !(m in MATTEN);
    if (m in MATTEN) haalMat(m).then(({kalibratie: k}) => m === soort && matregel.replaceChildren(matTekst(k) + ' ',
      el('button', {type: 'button', class: 'stil', style: 'padding:0', onclick: () => kalibreer(m, () => bereidVoor(wat, m, naam.value, hoog.checked))}, k ? t('Opnieuw meten') : t('Nu kalibreren')))).catch(() => {});
  };
  const keuze = (v, titel, uitleg, extra) => el('label', {class: 'keuze'},
    el('input', {type: 'radio', name: 'soort', value: v, checked: v === soort, onchange: () => { soort = v; vul(); }}), el('b', {}, titel), el('p', {}, uitleg, extra));
  const naam = el('input', {type: 'text', value: ingevuld, maxlength: '60', placeholder: wat === 'ruimte' ? t('bijvoorbeeld woonkamer') : t('bijvoorbeeld vaas')});
  const knop = el('button', {class: 'hoofdknop'}, t('Camera starten'));
  const f = el('form', {class: 'blad', onsubmit: async e => {
    e.preventDefault(); knop.disabled = true;
    try { await doe('/api/opname', {soort: opnamesoort(), naam: naam.value}); await ververs(); live(); }
    catch (x) { meld(vertaal(x.message)); knop.disabled = false; }
  }},
    el('h1', {}, wat === 'ruimte' ? t('Ruimte scannen') : t('Object scannen')),
    wat === 'ruimte' ? null : el('fieldset', {class: 'keuzes', 'aria-label': t('Manier van scannen')},
      keuze('mat', t('Met markermat'), t('Voor objecten tot 30 cm.') + ' ', el('a', {href: '/markermat.pdf', target: '_blank'}, t('Mat om te printen'))),
      keuze('plato', t('Op een draaiplateau'), t('Voor kleine objecten, tot ongeveer 17 cm. De camera staat stil.') + ' ', el('a', {href: '/draaiplateau.pdf', target: '_blank'}, t('Ronde mat om te printen'))),
      keuze('vrij', t('Zonder mat'), t('Handig als je geen printer hebt. Een krant als ondergrond is genoeg.'))),
    hoogRegel, stappen, matregel, el('label', {class: 'veld'}, el('span', {}, t('Naam')), naam, el('small', {}, ' ' + t('Mag leeg blijven.'))), knop);
  vul();
  wissel({soort: 'voorbereiden', her: () => bereidVoor(wat, soort, naam.value, hoog.checked)}, f);
  naam.focus();
}

// ---------------------------------------------------------------- opnemen
function live() {
  const s = toestand.opname;
  const knop = k => veilig(() => doe('/api/knop', {knop: k}));
  const ruimte = s?.soort === 'ruimte';
  wissel({soort: 'live', her: live},
    el('div', {class: 'advies', id: 'advies', role: 'status'}, t('Camera starten')),
    el('div', {class: 'livebeeld'}, el('p', {id: 'wacht'}, t('De camera start. Dit duurt een paar seconden.')),
      el('img', {id: 'live', alt: ruimte ? t('Camerabeeld met kaart van bovenaf') : t('Camerabeeld'), hidden: true})),
    el('div', {class: 'bediening'},
      el('button', {id: 'opname', class: 'hoofdknop', disabled: true, onclick: opnameKnop}, t('Opname starten')),
      el('button', {id: 'klaar', disabled: true, onclick: async () => {
        const n = toestand.opname?.rondes ?? 3;                // alleen bekend bij hoge resolutie
        if (n >= 3 || await vraag({titel: t('Nog niet alle rondes zijn compleet'), tekst: t('Er zijn {n} van de 3 rondes compleet. Met te weinig beelden komen er gaten in het model.', {n}), knop: t('Toch het model maken')})) knop('klaar')();
      }}, t('Klaar, maak het model')),
      el('button', {class: 'stil', id: 'opnieuw', disabled: true, onclick: knop('opnieuw')}, t('Opnieuw beginnen')),
      el('button', {class: 'stil', id: 'stoppen', onclick: async () => {
        if (!toestand.opname?.aantal || await vraag({titel: t('Opname weggooien?'), tekst: t('De beelden van deze opname worden verwijderd.'), knop: t('Weggooien')})) knop('stop')();
      }}, t('Annuleren')),
      el('div', {class: 'teller'}, el('b', {id: 'teller'}, t('{n} beelden', {n: 0})), el('br'), el('small', {class: 'zacht', id: 'info'}, ''))));
  werkLiveBij();
}
// Een tik bij elk vastgelegd beeld, zodat je bij het draaien niet naar het scherm hoeft te kijken.
let geluid = null, geteld = 0;
function tik() {
  geluid ??= new AudioContext();
  const o = geluid.createOscillator(), v = geluid.createGain(), nu = geluid.currentTime;
  o.frequency.value = 880; v.gain.setValueAtTime(.2, nu); v.gain.exponentialRampToValueAtTime(.001, nu + .12);
  o.connect(v).connect(geluid.destination); o.start(nu); o.stop(nu + .12);
}
const opnameKnop = veilig(() => doe('/api/knop', {knop: toestand.opname?.loopt ? 'pauze' : 'start'}));
function werkLiveBij() {
  const s = toestand.opname;
  if (!s) return start();
  if (s.staat === 'klaar' || s.staat === 'fout') return naOpname(s);
  if (s.soort === 'plato_hoog' && s.aantal > geteld) tik();
  geteld = s.aantal;
  const beeld = s.staat === 'beeld', a = $('#advies');
  const advies = vertaal(s.tekst);
  if (a.textContent !== advies) a.textContent = advies;
  a.dataset.kleur = s.kleur;
  if (beeld && $('#live').hidden) { $('#live').src = '/api/beeld?' + Date.now(); $('#live').hidden = false; $('#wacht').hidden = true; }
  const o = $('#opname');
  o.disabled = !beeld; o.setAttribute('aria-pressed', String(s.loopt));
  const tekst = s.loopt ? t('Pauzeren') : s.aantal ? t('Verder opnemen') : t('Opname starten');
  if (o.textContent !== tekst) o.textContent = tekst;
  $('#klaar').disabled = s.aantal < 10; $('#opnieuw').disabled = !s.aantal;
  $('#teller').textContent = t('{n} beelden', {n: s.aantal}); $('#info').textContent = s.info.split(' · ').map(vertaal).join(' · ');
}
function toonFout(s, bewaard) {
  wissel({soort: 'fout', her: () => toonFout(s, bewaard)}, el('div', {class: 'blad'}, el('h1', {}, t('De camera werkt niet mee')), el('p', {}, vertaal(s.fout)),
    bewaard ? el('p', {}, t('De {n} beelden tot dat moment zijn bewaard.', {n: s.aantal})) : null,
    el('div', {class: 'rij'}, el('button', {class: 'hoofdknop', onclick: () => s.soort === 'ruimte' ? bereidVoor('ruimte') : bereidVoor('object', s.soort.replace('_hoog', ''), '', s.soort !== 'plato')}, t('Opnieuw proberen')),
      bewaard ? el('button', {onclick: () => openScan(s.naam)}, t('Naar de opname')) : null)));
}
const naOpname = veilig(async s => {
  if (scherm.soort !== 'live') return;
  if (s.staat === 'fout') {
    await laadScans();
    const bewaard = scans.some(x => x.naam === s.naam);
    return toonFout(s, bewaard);
  }
  if (s.klaar_met === 'stop' || !s.aantal) return start();
  scherm = {soort: 'overgang'};
  await laadScans();
  await reken(s.naam, {});
});
document.addEventListener('keydown', e => {
  if (scherm.soort !== 'live' || e.target.closest('input, dialog, button') || e.key !== ' ') return;
  e.preventDefault(); if (!$('#opname').disabled) opnameKnop();
});

// ---------------------------------------------------------------- resultaat
async function reken(naam, opties) {
  await doe(url(naam, 'reken'), opties);
  await ververs();
  openScan(naam);
}
function openScan(naam, tab) {
  const s = scans.find(x => x.naam === naam);
  if (!s) return start();
  if (opnameBezig()) return meld(t('Rond eerst de opname af.'));
  const taak = toestand.taak?.scan === naam ? toestand.taak : null;
  const model = s.bestanden.stl || s.bestanden.ply;
  const tabs = [];
  if (taak?.staat === 'bezig') tabs.push(['bezig', t('Model maken')]);
  else {
    if (model) tabs.push(['model', t('3D-model')]);
    if (s.bestanden.png) tabs.push(['plan', t('Plattegrond')]);
    tabs.push(['maken', model ? t('Opnieuw berekenen') : t('Model maken')]);
  }
  tabs.push(['beelden', t('Beelden')]);
  tab = tabs.some(x => x[0] === tab) ? tab : tabs[0][0];
  const inhoud = el('div', {class: 'inhoud', role: 'tabpanel'});
  wissel({soort: 'scan', naam, tab, staat: taak?.staat, her: () => openScan(naam, tab)},
    el('header', {class: 'kop'},
      el('div', {class: 'rij'}, el('div', {}, el('h1', {}, kort(naam)), el('span', {class: 'zacht'}, `${t(SOORT[s.soort])}, ${t('{n} beelden', {n: s.beelden})}, ${datum(s.tijd, {dateStyle: 'long', timeStyle: 'short'})}`)),
        el('div', {class: 'rij'},
          el('button', {class: 'stil', onclick: veilig(async () => {
            const n = await vraag({titel: t('Scan hernoemen'), veld: t('Nieuwe naam'), waarde: kort(naam), knop: t('Hernoemen')});
            if (n) { const r = await doe(url(naam, 'hernoem'), {naam: n}); await laadScans(); openScan(r.naam, tab); }
          })}, t('Hernoemen')),
          el('button', {class: 'stil', onclick: veilig(async () => {
            if (await vraag({titel: t('Scan verwijderen?'), tekst: t('De scan gaat naar de map .prullenbak naast je scans. Daar kun je hem nog terughalen.'), knop: t('Verwijderen')})) {
              await doe(url(naam, 'verwijder')); await laadScans(); start();
            }
          })}, t('Verwijderen')))),
      el('div', {class: 'tabs', role: 'tablist'}, ...tabs.map(([id, n]) =>
        el('button', {role: 'tab', 'aria-selected': String(id === tab), onclick: () => openScan(naam, id)}, n)))),
    inhoud);
  ({bezig: toonBezig, model: toonModel, plan: toonPlan, maken: toonMaken, beelden: toonBeelden})[tab](inhoud, s, taak);
}

function toonBezig(w) {
  w.append(el('div', {class: 'blad'}, el('h1', {}, t('Het model wordt gemaakt')), el('p', {class: 'zacht'}, t('Dit duurt meestal enkele minuten. Je kunt ondertussen andere scans bekijken.')),
    el('p', {id: 'stap', role: 'status'}), el('progress', {id: 'deel', max: 1}), el('p', {class: 'zacht', id: 'duur'}),
    el('button', {onclick: veilig(() => doe('/api/taak/stop'))}, t('Stoppen'))));
  werkTaakBij();
}
function werkTaakBij() {
  const taak = toestand.taak, p = $('#deel');
  if (!taak || !p) return;
  $('#stap').textContent = vertaal(taak.stap);
  if (taak.deel === null) p.removeAttribute('value'); else p.value = taak.deel;
  $('#duur').textContent = `${Math.floor(taak.duur / 60)}:${String(taak.duur % 60).padStart(2, '0')}`;
}

function toonMaken(w, s, taak) {
  const ruimte = s.soort === 'ruimte', velden = {};
  const metKal = el('input', {type: 'checkbox'}), kalRegel = el('label', {class: 'veld', hidden: true});
  if (s.soort in MATTEN) haalMat(s.soort).then(({kalibratie: k}) => {
    if (!k) return;
    kalRegel.append(el('span', {}, metKal, ' ' + t('Huidige kalibratie van de mat gebruiken')),
      el('small', {}, t('Voor een scan van vóór de kalibratie, op dezelfde mat. Anders gelden de maten van tijdens de opname.')));
    kalRegel.hidden = false;
  }).catch(() => {});
  const veld = (k, titel, waarde, min, max, stap, uitleg) => el('label', {class: 'veld'}, el('span', {}, titel),
    velden[k] = el('input', {type: 'number', value: String(waarde), min: String(min), max: String(max), step: String(stap), required: true}), el('br'), el('small', {}, uitleg));
  const waarsch = (taak?.regels || []).filter(r => r.startsWith('LET OP'));
  w.append(el('form', {class: 'blad', onsubmit: veilig(async e => {
    e.preventDefault();
    await reken(s.naam, {...Object.fromEntries(Object.entries(velden).map(([k, i]) => [k, i.valueAsNumber])),
      ...(metKal.checked ? {kalibratie: 1} : {})});
  })},
    taak?.staat === 'mislukt' ? el('div', {}, el('h1', {}, t('Het model maken is mislukt')), el('p', {}, vertaal(taak.regels.at(-1)) || t('Onbekende fout.'))) : null,
    taak?.staat === 'gestopt' ? el('p', {}, t('Je hebt het berekenen gestopt.')) : null,
    ...waarsch.map(r => el('p', {class: 'waarschuwing'}, vertaal(r))),
    ...(ruimte ? [veld('voxel', t('Detail (mm)'), 20, 8, 60, 1, t('Kleiner geeft meer detail, maar duurt langer.')),
      veld('schaal', t('Schaalcorrectie'), 1, .8, 1.25, .001, t('Meet één wand na. Klopt die niet, vul dan in: nagemeten maat gedeeld door de maat op de plattegrond.'))]
    : [veld('voxel', t('Detail (mm)'), s.hoog ? .4 : s.soort in MATTEN ? 1 : 2, s.hoog ? .2 : .8, 6, .1, t('Kleiner geeft meer detail, maar duurt langer. Neem 2 voor een groot object.')),
      veld('doos', t('Scangebied (mm)'), s.soort === 'plato' ? 200 : 300, 50, 400, 10, t('Kies kleiner voor een klein object.')),
      veld('onderkant', t('Onderkant wegsnijden (mm)'), s.soort in MATTEN ? 2 : 4, 0, 50, .5, t('Verhoog dit als er stukjes ondergrond aan het object vastzitten.')),
      ...(s.soort === 'mat' ? [veld('marker', t('Breedte van een zwarte marker (mm)'), 0, 0, 60, .1, t('Meet er een na met een liniaal, dan klopt de schaal precies. Alleen nodig als de mat niet gekalibreerd is. Hoort 42 te zijn. Bij 0 geldt de kalibratie, of schat de app de maat zelf.'))] : [])]),
    kalRegel,
    el('button', {class: 'hoofdknop', disabled: toestand.taak?.staat === 'bezig'}, t('Model maken')),
    taak?.regels.length ? el('details', {}, el('summary', {}, t('Verslag van de berekening')), el('pre', {}, taak.regels.map(vertaal).join('\n'))) : null));
}

function toonModel(w, s) {
  const soort = s.soort === 'ruimte' && s.bestanden.ply ? 'ply' : s.bestanden.stl ? 'stl' : 'ply';
  const links = ['stl', 'ply'].filter(x => s.bestanden[x]).map(x => el('a', {class: 'knop', href: url(s.naam, x) + '?download', download: ''}, t('{soort} opslaan', {soort: x.toUpperCase()})));
  bouwViewer(w, async () => (await haal(url(s.naam, soort) + '?' + s.bestanden[soort])).arrayBuffer(), soort, s.soort === 'ruimte', links);
}
async function bouwViewer(w, haalData, naam, ruimte, links) {
  const maat = el('div', {class: 'maat'}), bezig = el('div', {class: 'bezig'}, t('Model laden…')), podium = el('div', {class: 'podium'}, bezig);
  const schakel = (tekst, f, aan = false) => { const b = el('button', {'aria-pressed': String(aan), onclick: () => {
    const n = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(n)); f(n); }}, tekst); return b; };
  w.append(podium);
  const mijn = verzoek;
  try {
    const data = await haalData();
    if (mijn !== verzoek) return;
    const g = leesModel(data, naam);
    viewer = new Viewer(podium, tekst => maat.textContent = tekst);
    viewer.toon(g); viewer.doorkijk(ruimte);
  } catch (e) { bezig.textContent = vertaal(e.message) || t('Het model kan niet getoond worden.'); return; }
  const v = viewer, hoogte = el('output', {}, t('alles'));
  bezig.remove(); podium.append(maat);
  w.append(el('div', {class: 'balk'},
    ...[['schuin', 'Schuin'], ['boven', 'Boven'], ['voor', 'Voor'], ['zij', 'Zijkant']].map(([k, titel]) => el('button', {onclick: () => v.richt(k)}, t(titel))),
    schakel(t('Meten'), n => v.meet(n)), schakel(t('Draadmodel'), n => v.draad(n)),
    v.kleuren ? schakel(t('Camerabeeld'), n => v.effen(!n), true) : null,
    ruimte ? schakel(t('Door wanden kijken'), n => v.doorkijk(n), true) : null,
    el('label', {}, t('Afsnijden op'), el('input', {type: 'range', min: '0.02', max: '1', step: '0.01', value: '1', oninput: e => hoogte.textContent = v.snij(+e.target.value)}), hoogte),
    el('span', {class: 'rechts rij'}, ...links)));
}
function toonPlan(w, s) {
  w.append(el('div', {class: 'plan'}, el('img', {src: url(s.naam, 'png') + '?' + s.bestanden.png, alt: t('Plattegrond met maten')})),
    el('div', {class: 'balk'}, el('span', {class: 'zacht'}, t('Print de PDF op 100 %, dan klopt de schaal.')), el('span', {class: 'rechts rij'},
      s.bestanden.pdf ? el('a', {class: 'knop', href: url(s.naam, 'pdf'), target: '_blank'}, t('PDF openen')) : null,
      s.bestanden.fcstd ? el('a', {class: 'knop', href: url(s.naam, 'fcstd') + '?download', download: ''}, t('{soort} opslaan', {soort: 'FreeCAD'})) : null,
      el('a', {class: 'knop', href: url(s.naam, s.bestanden.pdf ? 'pdf' : 'png') + '?download', download: ''}, t('Opslaan')))));
}
function toonBeelden(w, s) {
  const n4 = i => String(i).padStart(4, '0');
  const a = el('img', {alt: t('Camerabeeld')}), b = el('img', {alt: t('Diepte in kleur')}), teller = el('output');
  const toon = i => { a.src = url(s.naam, n4(i) + '_grijs.png'); if (!s.hoog) b.src = url(s.naam, 'diepte/' + i); teller.textContent = t('{i} van {n}', {i: +i + 1, n: s.beelden}); };
  w.append(el('div', {class: 'beelden'}, a, b), el('div', {class: 'balk'},
    el('label', {style: 'flex:1'}, t('Beeld'), el('input', {type: 'range', style: 'flex:1', min: '0', max: String(Math.max(s.beelden - 1, 0)), value: '0', oninput: e => toon(e.target.value)}), teller),
    el('span', {class: 'zacht'}, t('Rood is dichtbij, blauw ver weg, zwart is niet gemeten.'))));
  if (s.hoog) { b.remove(); a.parentNode.style.gridTemplateColumns = '1fr'; $('.zacht', w).remove(); }          // hier is geen dieptebeeld van
  toon(0);
}

// ---------------------------------------------------------------- los bestand
async function openLos(f) {
  if (!f) return;
  if (opnameBezig()) return meld(t('Rond eerst de opname af.'));
  if (!/\.(stl|ply)$/i.test(f.name)) return meld(t('Kies een STL- of PLY-bestand.'));
  const inhoud = el('div', {class: 'inhoud'});
  wissel({soort: 'los', her: () => openLos(f)}, el('header', {class: 'kop', style: 'padding-bottom:14px'}, el('h1', {}, f.name)), inhoud);
  await bouwViewer(inhoud, () => f.arrayBuffer(), f.name, false, []);
}
$('#open-los').onclick = () => $('#los').click();
$('#los').onchange = e => { openLos(e.target.files[0]); e.target.value = ''; };
addEventListener('dragover', e => { e.preventDefault(); document.body.classList.add('sleep'); });
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('sleep'); });
addEventListener('drop', e => { e.preventDefault(); document.body.classList.remove('sleep'); openLos(e.dataTransfer.files[0]); });

// ---------------------------------------------------------------- bijhouden
async function ververs() { toestand = await (await haal('/api/status?tab')).json(); }
/** Meldt dat de app (opnieuw) gestart is, met een stip in de titel zolang dit tabblad niet in beeld is. */
function roep() {
  meld(t('De app draait weer.'));
  if (document.hidden) document.title = '● ' + t('3D-scanner');
}
addEventListener('visibilitychange', () => { if (!document.hidden) document.title = t('3D-scanner'); });
const klok = new Worker('/web/klok.js');
klok.onmessage = () => lus();
let weg = false, start_id, geroepen;
async function lus() {
  try {
    const vorig = toestand.taak?.staat, vorigeScan = toestand.taak?.scan;
    await ververs();
    start_id ??= toestand.start; geroepen ??= toestand.geroepen;
    if (toestand.start !== start_id) {                         // de app is opnieuw gestart: laad de actuele versie
      sessionStorage.setItem('herstart', scherm.soort === 'scan' ? scherm.naam : '');
      return location.reload();
    }
    if (weg || toestand.geroepen !== geroepen) { weg = false; geroepen = toestand.geroepen; roep(); }
    if (scherm.soort === 'live') werkLiveBij();
    const taak = toestand.taak;
    if (taak && vorig === 'bezig' && taak.staat !== 'bezig' && vorigeScan === taak.scan) {
      lijstTekst = ''; await laadScans();
      if (scherm.soort === 'scan' && scherm.naam === taak.scan && scherm.tab === 'bezig') {
        openScan(taak.scan, taak.staat === 'klaar' ? 'model' : 'maken');
        const let_op = taak.regels.filter(r => r.startsWith('LET OP')).at(-1);
        if (taak.staat === 'klaar' && let_op) meld(vertaal(let_op));
      } else if (taak.staat !== 'gestopt') meld(taak.staat === 'klaar' ? t('{scan}: het model is klaar.', {scan: kort(taak.scan)}) : t('{scan}: het model maken is mislukt.', {scan: kort(taak.scan)}));
    } else if (scherm.tab === 'bezig') werkTaakBij();
  } catch { if (!weg) { weg = true; meld(t('De app reageert niet. Start hem opnieuw, dan maakt dit tabblad vanzelf weer verbinding.')); clearTimeout(meldtijd); } }
  klok.postMessage(weg ? 500 : scherm.soort === 'live' ? 250 : 1000);
}
$('#naar-start').onclick = () => opnameBezig() ? live() : start();
document.querySelectorAll('[data-nieuw]').forEach(b => b.onclick = () => bereidVoor(b.dataset.nieuw));
const keuze = $('#taal');
keuze.onchange = veilig(async () => {
  await kiesTaal(keuze.value); onthoudTaal(); keuze.setAttribute('aria-label', t('Taal'));
  tekenLijst(); scherm.her?.();
});
await beginTaal().catch(() => {});
keuze.replaceChildren(...Object.entries(talen).map(([c, naam]) => el('option', {value: c, selected: c === taal()}, naam)));
keuze.setAttribute('aria-label', t('Taal'));
start();
await ververs().catch(() => {});
await laadScans().catch(() => {});
if (opnameBezig()) live();
const herstart = sessionStorage.getItem('herstart');           // de scan die open stond, of leeg
if (herstart !== null) {
  sessionStorage.removeItem('herstart');
  if (scans.some(s => s.naam === herstart)) openScan(herstart);
  roep();
}
setInterval(() => laadScans().catch(() => {}), 5000);
lus();
