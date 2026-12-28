// Vertaalt de teksten van de app. De Nederlandse tekst is zelf de sleutel in talen/<code>.json.
// Een taal toevoegen: kopieer talen/en.json, vertaal de rechterkant en vul "naam" en "opmaak" in.
let code = 'nl', opmaak = 'nl-NL', teksten = {}, patronen = [];

export const talen = {};                                       // code -> naam, voor de keuzelijst
export const taal = () => code;

const vul = (s, w) => s.replace(/\{(\w+)\}/g, (heel, k) => k in w ? w[k] : heel);
/** Vertaalt een vaste tekst. Tussen accolades staan de waarden: t('{n} beelden', {n: 3}). */
export const t = (tekst, waarden = {}) => vul(teksten[tekst] ?? tekst, waarden);

/** Vertaalt een bericht van de camera of de berekening, waar de waarden al in staan. */
export function vertaal(bericht) {
  if (!bericht) return '';
  if (bericht.startsWith('LET OP: ')) return vertaal(bericht.slice(8));
  if (teksten[bericht]) return t(bericht);
  for (const [re, namen, uit] of patronen) {
    const m = re.exec(bericht);
    if (m) return vul(uit, Object.fromEntries(namen.map((n, i) => [n, teksten[m[i + 1]] ?? m[i + 1]])));
  }
  return bericht;
}

export const getal = (x, n = 1) => x.toLocaleString(opmaak, {minimumFractionDigits: n, maximumFractionDigits: n, useGrouping: false});
export const datum = (tijd, stijl) => new Date(tijd * 1000).toLocaleString(opmaak, stijl);

async function haal(pad) {
  const r = await fetch(pad);
  if (!r.ok) throw new Error(pad);
  return r.json();
}
export async function kiesTaal(nieuw) {
  const d = await haal(`/web/talen/${nieuw}.json`);
  code = nieuw; opmaak = d.opmaak; teksten = d.teksten;
  // sleutels met waarden erin worden patronen; de meest precieze eerst
  const vast = s => s.replace(/\{\w+\}/g, '').length;
  patronen = Object.entries(teksten).filter(([k]) => k.includes('{') && vast(k) > 3).sort((a, b) => vast(b[0]) - vast(a[0])).map(([k, uit]) =>
    [new RegExp('^' + k.split(/\{\w+\}/).map(s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('(.+?)') + '$', 's'), [...k.matchAll(/\{(\w+)\}/g)].map(m => m[1]), uit]);
  document.documentElement.lang = code;
  document.title = t('3D-scanner');
  document.querySelectorAll('[data-t]').forEach(e => {
    e.dataset.t ||= e.textContent;                             // de Nederlandse tekst uit index.html
    e.textContent = t(e.dataset.t);
  });
}
/** Leest welke talen er zijn en zet de vorige keuze aan. */
export async function beginTaal() {
  Object.assign(talen, await haal('/api/talen'));
  let keuze = null;
  try { keuze = localStorage.getItem('taal'); } catch { /* opslag staat uit */ }
  await kiesTaal(keuze in talen ? keuze : 'nl');
}
export function onthoudTaal() {
  try { localStorage.setItem('taal', code); } catch { /* dan alleen voor deze keer */ }
}
