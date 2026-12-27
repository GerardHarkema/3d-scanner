import {Viewer, leesModel} from '/web/viewer.js';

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
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).fout || 'Laden is mislukt.');
  return r;
}
async function doe(pad, inhoud = {}) {
  const r = await fetch(pad, {method: 'POST', headers: {'X-Scanner': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(inhoud)})
    .catch(() => { throw new Error('De app reageert niet. Start hem opnieuw met python app.py.'); });
  const d = await r.json();
  if (!r.ok) throw new Error(d.fout);
  return d;
}
const veilig = f => async (...a) => { try { await f(...a); } catch (e) { meld(e.message); } };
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
    : [el('li', {class: 'leeg'}, 'Nog geen scans.')]));
}
function onderschrift(s) {
  const t = toestand.taak;
  if (t?.scan === s.naam && t.staat === 'bezig') return 'Model maken…';
  return `${SOORT[s.soort]}, ${s.bestanden.stl || s.bestanden.ply ? 'model klaar' : s.beelden + ' beelden'}`;
}
let lijstTekst = '';
async function laadScans() {
  const t = await (await haal('/api/scans')).text();
  if (t !== lijstTekst) { lijstTekst = t; scans = JSON.parse(t); tekenLijst(); }
}

// ---------------------------------------------------------------- beginscherm en voorbereiding
function start() {
  wissel({soort: 'start'}, el('div', {class: 'blad'},
    el('h1', {}, 'Wat wil je scannen?'),
    el('p', {class: 'zacht'}, 'Sluit de camera aan op een USB 3-poort. Je kunt links ook een eerdere scan openen, of een STL- of PLY-bestand in dit venster slepen.'),
    el('div', {class: 'keuzes'},
      el('button', {class: 'keuze', style: 'text-align:left', onclick: () => bereidVoor('object')}, el('b', {}, 'Een object'), el('p', {}, 'Tot 30 × 30 × 30 cm. Je loopt er met de camera omheen en krijgt een gesloten STL.')),
      el('button', {class: 'keuze', style: 'text-align:left', onclick: () => bereidVoor('ruimte')}, el('b', {}, 'Een ruimte'), el('p', {}, 'Een hele kamer. Je krijgt een 3D-model en een plattegrond met maten, op schaal te printen.')))));
}
const STAPPEN = {
  mat: ['Leg de geprinte markermat vlak neer en zet het object in het midden.', 'Start de opname en loop er rustig omheen, op 45 tot 80 cm afstand.',
    'Maak drie rondes: laag, schuin en hoog. Het schijfje rechtsonder kleurt groen waar je genoeg hebt.'],
  plato: ['Leg de ronde mat op het plateau, met het midden op de draaias, en zet het object in het midden. Zet het vast met een stukje kneedgum.',
      'Zet de camera stil neer op ongeveer 40 cm, schuin naar beneden gericht. Zorg voor veel, gelijkmatig licht en een rustige achtergrond.',
      'Start de opname en draai het plateau langzaam rond aan de rand. Houd je hand uit beeld en weg van de markers.',
      'Zet na elke ronde de camera op een andere hoogte: laag, schuin en hoog. De app zegt wanneer een ronde compleet is.'],
  vrij: ['Leg een krant of ander druk bedrukt papier neer en zet het object erop.', 'Richt schuin van boven op het object en start de opname.',
    'Maak drie hele rondes: laag, schuin en hoog. Eindig waar je begon.'],
  ruimte: ['Doe het licht aan. Hangt er weinig aan de muren, plak er dan wat vellen papier met tekst of kranten op.',
    'Ga in het midden staan, op 1 tot 3 m van de wanden, en richt op een hoek met spullen.',
    'Draai en loop rustig drie keer rond: recht vooruit, schuin omhoog zodat het plafond in beeld is, en schuin omlaag naar de vloer.',
    'Eindig waar je begon. Verplaats onderweg niets en laat niemand door het beeld lopen.'],
};
// ---------------------------------------------------------------- mat kalibreren
const getal = (x, n = 1) => x.toLocaleString('nl-NL', {minimumFractionDigits: n, maximumFractionDigits: n});
const matTekst = k => k ? `Gekalibreerd op ${new Date(k.tijd * 1000).toLocaleDateString('nl-NL', {dateStyle: 'long'})}: ${getal(k.breedte)} × ${getal(k.hoogte)} mm, dus geprint op ${getal(100 * k.schaal[0])} % (breedte) en ${getal(100 * k.schaal[1])} % (hoogte).`
  : 'Deze mat is nog niet gekalibreerd.';
const haalMat = async soort => (await haal('/api/mat/' + soort)).json();
const MATTEN = {
  mat: {naam: 'Markermat', plaat: '/web/meten.svg', a: 'A. Breedte (mm)', b: 'B. Hoogte (mm)', hoe: 'Meet van zwarte rand tot zwarte rand, zo mogelijk op een halve millimeter nauwkeurig.',
    alt: 'Vel met 5 bij 3 markers. A loopt van de linkerrand van de eerste marker tot de rechterrand van de vijfde. B loopt van de bovenrand van de bovenste marker tot de onderrand van de onderste.'},
  plato: {naam: 'Draaiplateau', plaat: '/web/meten_plato.svg', a: 'A. Tussen de twee streepjes A (mm)', b: 'B. Van de rechte kant tot streepje B (mm)', hoe: 'Meet één helft na, zo mogelijk op een halve millimeter nauwkeurig.',
    alt: 'Halve schijf met markers. A is de afstand tussen de twee streepjes aan de rechte kant. B loopt van de rechte kant tot het streepje bovenaan.'}};
const kalibreer = veilig(async (soort = 'mat', terug = null) => {
  if (opnameBezig()) return meld('Rond eerst de opname af.');
  const {hoort, kalibratie: k} = await haalMat(soort), M = MATTEN[soort];
  const veld = (naam, titel, uitleg) => {
    const i = el('input', {type: 'number', step: '0.1', min: getal(hoort[naam] * .7, 0), max: getal(hoort[naam] * 1.1, 0), required: true, value: k ? String(k[naam]) : ''});
    return [i, el('label', {class: 'veld'}, el('span', {}, titel), i, el('br'), el('small', {}, uitleg))];
  };
  const [b, bv] = veld('breedte', M.a, `Hoort ${hoort.breedte} te zijn.`);
  const [h, hv] = veld('hoogte', M.b, `Hoort ${hoort.hoogte} te zijn.`);
  const verder = () => terug ? terug() : kalibreer(soort);
  wissel({soort: 'kalibreren'}, el('form', {class: 'blad', onsubmit: veilig(async e => {
    e.preventDefault();
    await doe('/api/mat/' + soort, {breedte: b.valueAsNumber, hoogte: h.valueAsNumber});
    meld('De kalibratie is opgeslagen.'); verder();
  })},
    el('h1', {}, 'Mat kalibreren'),
    terug ? null : el('div', {class: 'tabs', role: 'tablist', style: 'margin:0 0 14px'}, ...Object.entries(MATTEN).map(([s, m]) =>
      el('button', {type: 'button', role: 'tab', 'aria-selected': String(s === soort), onclick: () => kalibreer(s)}, m.naam))),
    el('p', {}, 'Een printer maakt de mat vaak net iets kleiner of groter. Meet één geprint vel na, dan kloppen de maten van je scans.'),
    el('p', {class: 'zacht'}, matTekst(k)),
    el('img', {class: 'meetplaat', src: M.plaat, alt: M.alt}),
    el('p', {}, M.hoe),
    bv, hv,
    el('div', {class: 'rij'}, el('button', {class: 'hoofdknop'}, 'Opslaan'),
      terug ? el('button', {type: 'button', onclick: terug}, 'Terug') : null,
      k ? el('button', {type: 'button', class: 'stil', onclick: veilig(async () => {
        if (await vraag({titel: 'Kalibratie wissen?', tekst: 'Nieuwe scans gaan dan weer uit van een mat die op 100 % geprint is.', knop: 'Wissen'})) {
          await doe('/api/mat/' + soort); meld('De kalibratie is gewist.'); verder();
        }
      })}, 'Kalibratie wissen') : null),
    el('p', {class: 'zacht', style: 'margin-top:18px'}, 'Dit geldt voor nieuwe scans. Bij een eerdere scan kun je deze kalibratie kiezen onder Opnieuw berekenen. Print je een nieuwe mat, meet dan opnieuw.')));
  b.focus();
});
$('#kalibreer').onclick = () => kalibreer();

function bereidVoor(wat, manier = 'mat') {
  if (opnameBezig()) return live();
  let soort = wat === 'ruimte' ? 'ruimte' : manier;
  const stappen = el('ol', {class: 'stappen'});
  const matregel = el('p', {class: 'zacht'});
  const vul = () => { stappen.replaceChildren(...STAPPEN[soort].map(s => el('li', {}, s))); vulMat(soort); };
  const vulMat = m => {
    matregel.replaceChildren(); matregel.hidden = !(m in MATTEN);
    if (m in MATTEN) haalMat(m).then(({kalibratie: k}) => m === soort && matregel.replaceChildren(matTekst(k) + ' ',
      el('button', {type: 'button', class: 'stil', style: 'padding:0', onclick: () => kalibreer(m, () => bereidVoor(wat, m))}, k ? 'Opnieuw meten' : 'Nu kalibreren'))).catch(() => {});
  };
  const keuze = (v, titel, uitleg, extra) => el('label', {class: 'keuze'},
    el('input', {type: 'radio', name: 'soort', value: v, checked: v === soort, onchange: () => { soort = v; vul(); }}), el('b', {}, titel), el('p', {}, uitleg, extra));
  const naam = el('input', {type: 'text', maxlength: '60', placeholder: 'bijvoorbeeld ' + (wat === 'ruimte' ? 'woonkamer' : 'vaas')});
  const knop = el('button', {class: 'hoofdknop'}, 'Camera starten');
  const f = el('form', {class: 'blad', onsubmit: async e => {
    e.preventDefault(); knop.disabled = true;
    try { await doe('/api/opname', {soort, naam: naam.value}); await ververs(); live(); }
    catch (x) { meld(x.message); knop.disabled = false; }
  }},
    el('h1', {}, wat === 'ruimte' ? 'Ruimte scannen' : 'Object scannen'),
    wat === 'ruimte' ? null : el('fieldset', {class: 'keuzes', 'aria-label': 'Manier van scannen'},
      keuze('mat', 'Met markermat', 'Het nauwkeurigst. ', el('a', {href: '/markermat.pdf', target: '_blank'}, 'Mat om te printen')),
      keuze('plato', 'Op een draaiplateau', 'Voor kleine objecten, tot ongeveer 17 cm. De camera staat stil. ', el('a', {href: '/draaiplateau.pdf', target: '_blank'}, 'Ronde mat om te printen')),
      keuze('vrij', 'Zonder mat', 'Handig als je geen printer hebt. Een krant als ondergrond is genoeg.')),
    stappen, matregel, el('label', {class: 'veld'}, el('span', {}, 'Naam'), naam, el('small', {}, ' Mag leeg blijven.')), knop);
  vul();
  wissel({soort: 'voorbereiden'}, f);
  naam.focus();
}

// ---------------------------------------------------------------- opnemen
function live() {
  const s = toestand.opname;
  const knop = k => veilig(() => doe('/api/knop', {knop: k}));
  const ruimte = s?.soort === 'ruimte';
  wissel({soort: 'live'},
    el('div', {class: 'advies', id: 'advies', role: 'status'}, 'Camera starten'),
    el('div', {class: 'livebeeld'}, el('p', {id: 'wacht'}, 'De camera start. Dit duurt een paar seconden.'),
      el('img', {id: 'live', alt: ruimte ? 'Camerabeeld met kaart van bovenaf' : 'Camerabeeld', hidden: true})),
    el('div', {class: 'bediening'},
      el('button', {id: 'opname', class: 'hoofdknop', disabled: true, onclick: opnameKnop}, 'Opname starten'),
      el('button', {id: 'klaar', disabled: true, onclick: knop('klaar')}, 'Klaar, maak het model'),
      el('button', {class: 'stil', id: 'opnieuw', disabled: true, onclick: knop('opnieuw')}, 'Opnieuw beginnen'),
      el('button', {class: 'stil', id: 'stoppen', onclick: async () => {
        if (!toestand.opname?.aantal || await vraag({titel: 'Opname weggooien?', tekst: 'De beelden van deze opname worden verwijderd.', knop: 'Weggooien'})) knop('stop')();
      }}, 'Annuleren'),
      el('div', {class: 'teller'}, el('b', {id: 'teller'}, '0 beelden'), el('br'), el('small', {class: 'zacht', id: 'info'}, ''))));
  werkLiveBij();
}
const opnameKnop = veilig(() => doe('/api/knop', {knop: toestand.opname?.loopt ? 'pauze' : 'start'}));
function werkLiveBij() {
  const s = toestand.opname;
  if (!s) return start();
  if (s.staat === 'klaar' || s.staat === 'fout') return naOpname(s);
  const beeld = s.staat === 'beeld', a = $('#advies');
  if (a.textContent !== s.tekst) a.textContent = s.tekst;
  a.dataset.kleur = s.kleur;
  if (beeld && $('#live').hidden) { $('#live').src = '/api/beeld?' + Date.now(); $('#live').hidden = false; $('#wacht').hidden = true; }
  const o = $('#opname');
  o.disabled = !beeld; o.setAttribute('aria-pressed', String(s.loopt));
  const t = s.loopt ? 'Pauzeren' : s.aantal ? 'Verder opnemen' : 'Opname starten';
  if (o.textContent !== t) o.textContent = t;
  $('#klaar').disabled = s.aantal < 10; $('#opnieuw').disabled = !s.aantal;
  $('#teller').textContent = `${s.aantal} beelden`; $('#info').textContent = s.info;
}
const naOpname = veilig(async s => {
  if (scherm.soort !== 'live') return;
  if (s.staat === 'fout') {
    await laadScans();
    const bewaard = scans.some(x => x.naam === s.naam);
    return wissel({soort: 'fout'}, el('div', {class: 'blad'}, el('h1', {}, 'De camera werkt niet mee'), el('p', {}, s.fout),
      bewaard ? el('p', {}, `De ${s.aantal} beelden tot dat moment zijn bewaard.`) : null,
      el('div', {class: 'rij'}, el('button', {class: 'hoofdknop', onclick: () => s.soort === 'ruimte' ? bereidVoor('ruimte') : bereidVoor('object', s.soort)}, 'Opnieuw proberen'),
        bewaard ? el('button', {onclick: () => openScan(s.naam)}, 'Naar de opname') : null)));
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
  if (opnameBezig()) return meld('Rond eerst de opname af.');
  const t = toestand.taak?.scan === naam ? toestand.taak : null;
  const model = s.bestanden.stl || s.bestanden.ply;
  const tabs = [];
  if (t?.staat === 'bezig') tabs.push(['bezig', 'Model maken']);
  else {
    if (model) tabs.push(['model', '3D-model']);
    if (s.bestanden.png) tabs.push(['plan', 'Plattegrond']);
    tabs.push(['maken', model ? 'Opnieuw berekenen' : 'Model maken']);
  }
  tabs.push(['beelden', 'Beelden']);
  tab = tabs.some(x => x[0] === tab) ? tab : tabs[0][0];
  const inhoud = el('div', {class: 'inhoud', role: 'tabpanel'});
  const datum = new Date(s.tijd * 1000).toLocaleString('nl-NL', {dateStyle: 'long', timeStyle: 'short'});
  wissel({soort: 'scan', naam, tab, staat: t?.staat},
    el('header', {class: 'kop'},
      el('div', {class: 'rij'}, el('div', {}, el('h1', {}, kort(naam)), el('span', {class: 'zacht'}, `${SOORT[s.soort]}, ${s.beelden} beelden, ${datum}`)),
        el('div', {class: 'rij'},
          el('button', {class: 'stil', onclick: veilig(async () => {
            const n = await vraag({titel: 'Scan hernoemen', veld: 'Nieuwe naam', waarde: kort(naam), knop: 'Hernoemen'});
            if (n) { const r = await doe(url(naam, 'hernoem'), {naam: n}); await laadScans(); openScan(r.naam, tab); }
          })}, 'Hernoemen'),
          el('button', {class: 'stil', onclick: veilig(async () => {
            if (await vraag({titel: 'Scan verwijderen?', tekst: 'De scan gaat naar de map .prullenbak naast je scans. Daar kun je hem nog terughalen.', knop: 'Verwijderen'})) {
              await doe(url(naam, 'verwijder')); await laadScans(); start();
            }
          })}, 'Verwijderen'))),
      el('div', {class: 'tabs', role: 'tablist'}, ...tabs.map(([id, n]) =>
        el('button', {role: 'tab', 'aria-selected': String(id === tab), onclick: () => openScan(naam, id)}, n)))),
    inhoud);
  ({bezig: toonBezig, model: toonModel, plan: toonPlan, maken: toonMaken, beelden: toonBeelden})[tab](inhoud, s, t);
}

function toonBezig(w) {
  w.append(el('div', {class: 'blad'}, el('h1', {}, 'Het model wordt gemaakt'), el('p', {class: 'zacht'}, 'Dit duurt meestal enkele minuten. Je kunt ondertussen andere scans bekijken.'),
    el('p', {id: 'stap', role: 'status'}), el('progress', {id: 'deel', max: 1}), el('p', {class: 'zacht', id: 'duur'}),
    el('button', {onclick: veilig(() => doe('/api/taak/stop'))}, 'Stoppen')));
  werkTaakBij();
}
function werkTaakBij() {
  const t = toestand.taak, p = $('#deel');
  if (!t || !p) return;
  $('#stap').textContent = t.stap;
  if (t.deel === null) p.removeAttribute('value'); else p.value = t.deel;
  $('#duur').textContent = `${Math.floor(t.duur / 60)}:${String(t.duur % 60).padStart(2, '0')}`;
}

function toonMaken(w, s, t) {
  const ruimte = s.soort === 'ruimte', velden = {};
  const metKal = el('input', {type: 'checkbox'}), kalRegel = el('label', {class: 'veld', hidden: true});
  if (s.soort in MATTEN) haalMat(s.soort).then(({kalibratie: k}) => {
    if (!k) return;
    kalRegel.append(el('span', {}, metKal, ' Huidige kalibratie van de mat gebruiken'),
      el('small', {}, 'Voor een scan van vóór de kalibratie, op dezelfde mat. Anders gelden de maten van tijdens de opname.'));
    kalRegel.hidden = false;
  }).catch(() => {});
  const veld = (k, titel, waarde, min, max, stap, uitleg) => el('label', {class: 'veld'}, el('span', {}, titel),
    velden[k] = el('input', {type: 'number', value: String(waarde), min: String(min), max: String(max), step: String(stap), required: true}), el('br'), el('small', {}, uitleg));
  const waarsch = (t?.regels || []).filter(r => r.startsWith('LET OP'));
  w.append(el('form', {class: 'blad', onsubmit: veilig(async e => {
    e.preventDefault();
    await reken(s.naam, {...Object.fromEntries(Object.entries(velden).map(([k, i]) => [k, i.valueAsNumber])),
      ...(metKal.checked ? {kalibratie: 1} : {})});
  })},
    t?.staat === 'mislukt' ? el('div', {}, el('h1', {}, 'Het model maken is mislukt'), el('p', {}, t.regels.at(-1) || 'Onbekende fout.')) : null,
    t?.staat === 'gestopt' ? el('p', {}, 'Je hebt het berekenen gestopt.') : null,
    ...waarsch.map(r => el('p', {class: 'waarschuwing'}, r.replace(/^LET OP: /, ''))),
    ...(ruimte ? [veld('voxel', 'Detail (mm)', 20, 8, 60, 1, 'Kleiner geeft meer detail, maar duurt langer.'),
      veld('schaal', 'Schaalcorrectie', 1, .8, 1.25, .001, 'Meet één wand na. Klopt die niet, vul dan in: nagemeten maat gedeeld door de maat op de plattegrond.')]
    : [veld('voxel', 'Detail (mm)', s.soort in MATTEN ? 1 : 2, .8, 6, .1, 'Kleiner geeft meer detail, maar duurt langer. Neem 2 voor een groot object.'),
      veld('doos', 'Scangebied (mm)', s.soort === 'plato' ? 200 : 300, 50, 400, 10, 'Kies kleiner voor een klein object.'),
      veld('onderkant', 'Onderkant wegsnijden (mm)', s.soort in MATTEN ? 2 : 4, 0, 50, .5, 'Verhoog dit als er stukjes ondergrond aan het object vastzitten.'),
      ...(s.soort === 'mat' ? [veld('marker', 'Breedte van een zwarte marker (mm)', 0, 0, 60, .1, 'Meet er een na met een liniaal, dan klopt de schaal precies. Alleen nodig als de mat niet gekalibreerd is. Hoort 42 te zijn. Bij 0 geldt de kalibratie, of schat de app de maat zelf.')] : [])]),
    kalRegel,
    el('button', {class: 'hoofdknop', disabled: toestand.taak?.staat === 'bezig'}, 'Model maken'),
    t?.regels.length ? el('details', {}, el('summary', {}, 'Verslag van de berekening'), el('pre', {}, t.regels.join('\n'))) : null));
}

function toonModel(w, s) {
  const soort = s.soort === 'ruimte' && s.bestanden.ply ? 'ply' : s.bestanden.stl ? 'stl' : 'ply';
  const links = ['stl', 'ply'].filter(x => s.bestanden[x]).map(x => el('a', {class: 'knop', href: url(s.naam, x) + '?download', download: ''}, x.toUpperCase() + ' opslaan'));
  bouwViewer(w, async () => (await haal(url(s.naam, soort) + '?' + s.bestanden[soort])).arrayBuffer(), soort, s.soort === 'ruimte', links);
}
async function bouwViewer(w, haalData, naam, ruimte, links) {
  const maat = el('div', {class: 'maat'}), bezig = el('div', {class: 'bezig'}, 'Model laden…'), podium = el('div', {class: 'podium'}, bezig);
  const schakel = (tekst, f, aan = false) => { const b = el('button', {'aria-pressed': String(aan), onclick: () => {
    const n = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(n)); f(n); }}, tekst); return b; };
  w.append(podium);
  const mijn = verzoek;
  try {
    const data = await haalData();
    if (mijn !== verzoek) return;
    const g = leesModel(data, naam);
    viewer = new Viewer(podium, t => maat.textContent = t);
    viewer.toon(g); viewer.doorkijk(ruimte);
  } catch (e) { bezig.textContent = e.message || 'Het model kan niet getoond worden.'; return; }
  const v = viewer, hoogte = el('output', {}, 'alles');
  bezig.remove(); podium.append(maat);
  w.append(el('div', {class: 'balk'},
    ...[['schuin', 'Schuin'], ['boven', 'Boven'], ['voor', 'Voor'], ['zij', 'Zijkant']].map(([k, t]) => el('button', {onclick: () => v.richt(k)}, t)),
    schakel('Meten', n => v.meet(n)), schakel('Draadmodel', n => v.draad(n)),
    v.kleuren ? schakel('Camerabeeld', n => v.effen(!n), true) : null,
    ruimte ? schakel('Door wanden kijken', n => v.doorkijk(n), true) : null,
    el('label', {}, 'Afsnijden op', el('input', {type: 'range', min: '0.02', max: '1', step: '0.01', value: '1', oninput: e => hoogte.textContent = v.snij(+e.target.value)}), hoogte),
    el('span', {class: 'rechts rij'}, ...links)));
}
function toonPlan(w, s) {
  w.append(el('div', {class: 'plan'}, el('img', {src: url(s.naam, 'png') + '?' + s.bestanden.png, alt: 'Plattegrond met maten'})),
    el('div', {class: 'balk'}, el('span', {class: 'zacht'}, 'Print de PDF op 100 %, dan klopt de schaal.'), el('span', {class: 'rechts rij'},
      s.bestanden.pdf ? el('a', {class: 'knop', href: url(s.naam, 'pdf'), target: '_blank'}, 'PDF openen') : null,
      el('a', {class: 'knop', href: url(s.naam, s.bestanden.pdf ? 'pdf' : 'png') + '?download', download: ''}, 'Opslaan'))));
}
function toonBeelden(w, s) {
  const n4 = i => String(i).padStart(4, '0');
  const a = el('img', {alt: 'Camerabeeld'}), b = el('img', {alt: 'Diepte in kleur'}), teller = el('output');
  const toon = i => { a.src = url(s.naam, n4(i) + '_grijs.png'); b.src = url(s.naam, 'diepte/' + i); teller.textContent = `${+i + 1} van ${s.beelden}`; };
  w.append(el('div', {class: 'beelden'}, a, b), el('div', {class: 'balk'},
    el('label', {style: 'flex:1'}, 'Beeld', el('input', {type: 'range', style: 'flex:1', min: '0', max: String(Math.max(s.beelden - 1, 0)), value: '0', oninput: e => toon(e.target.value)}), teller),
    el('span', {class: 'zacht'}, 'Rood is dichtbij, blauw ver weg, zwart is niet gemeten.')));
  toon(0);
}

// ---------------------------------------------------------------- los bestand
async function openLos(f) {
  if (!f) return;
  if (opnameBezig()) return meld('Rond eerst de opname af.');
  if (!/\.(stl|ply)$/i.test(f.name)) return meld('Kies een STL- of PLY-bestand.');
  const inhoud = el('div', {class: 'inhoud'});
  wissel({soort: 'los'}, el('header', {class: 'kop', style: 'padding-bottom:14px'}, el('h1', {}, f.name)), inhoud);
  await bouwViewer(inhoud, () => f.arrayBuffer(), f.name, false, []);
}
$('#open-los').onclick = () => $('#los').click();
$('#los').onchange = e => { openLos(e.target.files[0]); e.target.value = ''; };
addEventListener('dragover', e => { e.preventDefault(); document.body.classList.add('sleep'); });
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('sleep'); });
addEventListener('drop', e => { e.preventDefault(); document.body.classList.remove('sleep'); openLos(e.dataTransfer.files[0]); });

// ---------------------------------------------------------------- bijhouden
async function ververs() { toestand = await (await haal('/api/status')).json(); }
let weg = false;
async function lus() {
  try {
    const vorig = toestand.taak?.staat, vorigeScan = toestand.taak?.scan;
    await ververs();
    if (weg) { weg = false; meld('De app draait weer.'); }
    if (scherm.soort === 'live') werkLiveBij();
    const t = toestand.taak;
    if (t && vorig === 'bezig' && t.staat !== 'bezig' && vorigeScan === t.scan) {
      lijstTekst = ''; await laadScans();
      if (scherm.soort === 'scan' && scherm.naam === t.scan && scherm.tab === 'bezig') {
        openScan(t.scan, t.staat === 'klaar' ? 'model' : 'maken');
        const let_op = t.regels.filter(r => r.startsWith('LET OP')).at(-1);
        if (t.staat === 'klaar' && let_op) meld(let_op.replace('LET OP: ', ''));
      } else if (t.staat !== 'gestopt') meld(`${kort(t.scan)}: ${t.staat === 'klaar' ? 'het model is klaar.' : 'het model maken is mislukt.'}`);
    } else if (scherm.tab === 'bezig') werkTaakBij();
  } catch { if (!weg) { weg = true; meld('De app reageert niet. Start hem opnieuw met python app.py.'); } }
  setTimeout(lus, scherm.soort === 'live' ? 250 : 1000);
}
$('#naar-start').onclick = () => opnameBezig() ? live() : start();
document.querySelectorAll('[data-nieuw]').forEach(b => b.onclick = () => bereidVoor(b.dataset.nieuw));
start();
await ververs().catch(() => {});
await laadScans().catch(() => {});
if (opnameBezig()) live();
setInterval(() => laadScans().catch(() => {}), 5000);
lus();
