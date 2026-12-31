// Worker del sito: i file di docs/ sono serviti direttamente da Cloudflare (pagina, dati, raccolte, guida);
// qui arrivano solo gli indirizzi che non sono file. /certificato/<ISIN> diventa una pagina HTML vera
// (leggibile da Google e dalle IA senza JavaScript), costruita al volo dal gruppo api/v1/isin/<gg>.json:
// 14.000 pagine sempre aggiornate senza scrivere 14.000 file a ogni run.
const SITE = "https://radarcertificati.com";
const ISIN_RE = /^[A-Z]{2}[A-Z0-9]{9}\d$/;
const MOVED = {
  "/certificati/su-eurostoxx50": "/certificati/su-euro-stoxx-50",
  "/certificati/su-dominion-ressources-inc-va": "/certificati/su-dominion-resources",
  "/certificati/su-stoxxeu-600-auto-parts": "/certificati/su-stoxx-europe-600-automobiles-parts",
  "/certificati/emittente-codice-be": "/certificati/",
};
const FREQ = { "1m": "mensile", "2m": "bimestrale", "3m": "trimestrale", "6m": "semestrale", "12m": "annuale" };

// stesso gruppo di isin_bucket in scraper/api.py: FNV-1a a 32 bit mod 256, due cifre esadecimali
function bucket(isin) {
  let h = 0x811c9dc5;
  for (const ch of isin) h = Math.imul(h ^ ch.charCodeAt(0), 0x01000193) >>> 0;
  return (h % 256).toString(16).padStart(2, "0");
}

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 2) => v == null || isNaN(v) ? null : Number(v).toLocaleString("it-IT", { minimumFractionDigits: 0, maximumFractionDigits: d });
const pct = (v, d = 2) => v == null ? null : num(v, d) + "%";
const day = s => { if (!s) return null; const [y, m, d] = String(s).slice(0, 10).split("-"); return +y >= 2090 ? "open end (senza scadenza)" : d && `${d}/${m}/${y}`; };

async function asset(env, path) {
  const r = await env.ASSETS.fetch(new Request(SITE + path));
  return r.ok ? r.json() : null;
}

const cutw = (t, n) => (t = String(t || "").replace(/\s+/g, " ").trim()).length <= n ? t : t.slice(0, n - 1).replace(/\s+\S*$/, "").replace(/[,;:·-]+$/, "") + "…";
function page({ title, desc, canonical, body, ld, noindex }) {
  // Google aggiunge già il nome del sito: il suffisso resta solo se il titolo è corto
  if (title.length > 65 && title.endsWith(" | Radar Certificati")) title = title.slice(0, -" | Radar Certificati".length);
  title = cutw(title, 70); desc = cutw(desc, 160);
  return `<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}</title><meta name="description" content="${esc(desc)}">
${noindex ? '<meta name="robots" content="noindex">' : `<meta name="robots" content="max-snippet:-1,max-image-preview:large"><link rel="canonical" href="${canonical}">`}
<meta property="og:type" content="website"><meta property="og:site_name" content="Radar Certificati"><meta property="og:locale" content="it_IT">
<meta property="og:title" content="${esc(title)}"><meta property="og:description" content="${esc(desc)}"><meta property="og:url" content="${canonical || SITE}">
<meta property="og:image" content="${SITE}/og.png?v=1"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/icon.svg?v=10" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=10"><link rel="preload" href="/fonts/geist-400-800-latin.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/seo.css?v=6">
${ld ? `<script type="application/ld+json">${JSON.stringify(ld).replace(/</g, "\\u003c")}</script>` : ""}
</head><body>
<header class="top"><div><a class="brand" href="/"><img src="/icon-64.png" alt="" width="32" height="32">Radar Certificati</a>
<nav><a href="/">Cerca nel radar</a><a href="/certificati/">Raccolte</a><a href="/statistiche/">Statistiche</a><a href="/guida-certificati">Guida</a><a href="/glossario/">Glossario</a></nav></div></header>
<main>${body}</main>
<footer class="foot"><div><p>Radar Certificati è uno screener gratuito e indipendente dei certificati d'investimento quotati in Italia (SeDeX, Cert-X/EuroTLX), aggiornato ogni giorno di borsa alle 09:35 e alle 16:15.</p>
<p><b>Avvertenze.</b> Il sito ha solo scopo informativo: non offre consulenza, non fa raccomandazioni d'investimento e non sollecita l'acquisto o la vendita di strumenti finanziari. I dati sono indicativi, raccolti da fonti pubbliche, e possono essere incompleti, in ritardo o errati; le probabilità sono stime statistiche, non previsioni. I certificati sono strumenti complessi che possono far perdere tutto il capitale investito: fanno fede solo KID, prospetto e quotazioni ufficiali. Il sito non è collegato agli emittenti e non riceve compensi da loro.</p>
<p><a href="/note-legali">Note legali e avvertenze</a> · <a href="/metodologia">Metodologia e fonti</a> · <a href="/guida-certificati">Guida ai certificati</a> · <a href="/glossario/">Glossario</a> · <a href="/certificati/">Tutte le raccolte</a> · <a href="/">Cerca nel radar</a></p></div></footer>
</body></html>`;
}

function spark(hist) {
  const pts = (hist || []).filter(r => r[1] && r[2]).map(r => [r[0], (r[1] + r[2]) / 2]);
  if (pts.length < 3) return "";
  const ys = pts.map(p => p[1]), lo = Math.min(...ys), hi = Math.max(...ys), w = 600, h = 110, pad = 6;
  const x = i => pad + i * (w - 2 * pad) / (pts.length - 1), y = v => hi === lo ? h / 2 : h - pad - (v - lo) * (h - 2 * pad) / (hi - lo);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("");
  return `<h2>Andamento del prezzo</h2><div class="card"><svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Prezzo medio dal ${day(pts[0][0])} al ${day(pts.at(-1)[0])}: da ${num(pts[0][1])} a ${num(pts.at(-1)[1])}"><path d="${d}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke" style="color:var(--accent)"/></svg>
<p class="note">Prezzo medio tra denaro e lettera, ${pts.length} rilevazioni dal ${day(pts[0][0])} al ${day(pts.at(-1)[0])}: minimo ${num(lo)}, massimo ${num(hi)}, ultimo ${num(pts.at(-1)[1])}.</p></div>`;
}

// scheda del mercato di quotazione (come bi()/links() della pagina): Cert-X su EuroTLX, Vorvel sul suo sito, il resto su SeDeX
// data dell'ultimo cambiamento dei dati della scheda (prezzo, distanza, dettaglio); se mancano, l'ultimo giro del robot
const lastMod = c => [c.priceAt, c.distAt, c.detailAt].filter(Boolean).map(String).sort().pop() || (c.updatedAt ? String(c.updatedAt) : "");
function mktLink(isin, c) {
  if (c.market === "Vorvel") return [c.url && /vorvel\.eu/.test(c.url) ? c.url : `https://www.vorvel.eu/en/hitmtf_info_cert/det/CERT${isin}`, "Vorvel"];
  if (c.url && /borsaitaliana\.it/.test(c.url) && (/\/eurotlx\//.test(c.url) || /-SEDX\.html/.test(c.url))) return [c.url, "Borsa Italiana"];
  return [c.market === "Cert-X" ? `https://www.borsaitaliana.it/borsa/cw-e-certificates/eurotlx/scheda/${isin}-ETLX.html?lang=it`
    : `https://www.borsaitaliana.it/borsa/cw-e-certificates/scheda/${isin}-SEDX.html?lang=it`, "Borsa Italiana"];
}
const mktBtn = (isin, c) => { const [h, t] = mktLink(isin, c); return `<a class="btn" href="${esc(h)}" rel="nofollow noopener" target="_blank">${t}</a>`; };

// calendario delle prossime date di possibile rimborso anticipato (dal prospetto, come raccolto dalle fonti)
function calHtml(c) {
  const t = new Date().toISOString().slice(0, 10);
  const all = (c.callSchedule || []).filter(r => Array.isArray(r) && r[0]);
  const fut = all.filter(r => r[0] >= t);
  if (!fut.length) return "";
  const show = fut.slice(0, 12), soft = /soft/i.test(c.callable || "");
  // livello mancante nella data: si usa il livello autocall generale; se non c'è nessun livello la colonna non si mostra
  const lev = r => r[1] != null ? r[1] : c.autocallPct || null, col = !soft && show.some(r => lev(r) != null);
  return `<h2>Calendario dei possibili rimborsi anticipati</h2><p>${fut.length} date future di osservazione${all.length > fut.length ? ` (${all.length - fut.length} già passate)` : ""}: ${soft ? "rimborso anticipato a discrezione dell'emittente nelle date indicate." : `in ognuna il certificato può essere rimborsato in anticipo${col ? " se il sottostante peggiore è pari o sopra il livello indicato" : " secondo le condizioni del prospetto"}.`}</p>
<div class="tw"><table><thead><tr><th>Data di osservazione</th>${col ? `<th class="r">Livello di rimborso</th>` : ""}</tr></thead><tbody>${show.map(r => `<tr><td>${day(r[0])}</td>${col ? `<td class="r">${lev(r) != null ? pct(lev(r), 0) : "–"}</td>` : ""}</tr>`).join("")}</tbody></table></div>
${fut.length > show.length ? `<p class="note">Mostrate le prime ${show.length} su ${fut.length}.</p>` : ""}<p class="note">Date e livelli indicativi: fanno fede le condizioni definitive dell'emittente.</p>`;
}

function certPage(isin, c, hist, hubs, sim) {
  const unds = (c.underlyings || []).filter(u => u && !/^[-–\s]*$/.test(u));
  const undTxt = unds.length > 3 ? unds.slice(0, 3).join(", ") + ` e altri ${unds.length - 3}` : unds.join(", ") || "sottostanti non indicati";
  const type = c.type || c.category || "Certificato";
  const freq = FREQ[c.freq];
  const price = c.bid && c.ask ? `${num(c.bid)} / ${num(c.ask)}${c.currency && c.currency !== "EUR" ? " " + c.currency : ""}` : null;
  const prob = c.probBarrierHold != null ? Math.round(c.probBarrierHold * 100) : null;
  const iss = hubs?.issuers?.[c.issuer], cat = hubs?.families?.filter(f => new RegExp(f[2], "i").test(`${c.type || ""} ${c.callable || ""} ${c.typeMarket || ""}`)) || [];
  const RK = new Map();
  // ticker per nome; i nomi dei sottostanti uniformati («Stellantis») possono differire da quelli del calcolo del rischio («Stellantis N.V.»)
  const tick = new Map((c.underlyingsRisk || []).map(u => [u.name, u.ticker]));
  { const nk = x => String(x || "").toLowerCase().replace(/[^a-z0-9]/g, ""), rl = c.underlyingsRisk || [];
    (c.underlyings || []).forEach((n, i) => { if (tick.has(n)) return; const k = nk(n);
      const r = rl.find(u => { const q = nk(u.name); return q && k && (q.startsWith(k) || k.startsWith(q)); }) || (rl.length === (c.underlyings || []).length ? rl[i] : null);
      if (r) { tick.set(n, r.ticker); RK.set(n, r); } }); }
  // distanza come nella pagina: con barriera sopra il 100% (bonus, protetti, reverse) o distanza ≥100% non ha senso;
  // sotto barriera si dice di quanto il peggiore è sotto (in % della barriera) e quanto dovrebbe risalire
  const B = +c.barrierPct || 0, hiB = B > 100;
  let D = c.distBarrier == null || c.distBarrier === "" ? null : +c.distBarrier;
  if (hiB || (D != null && D >= 100)) D = null;
  const below = D != null && D < 0, Dsotto = below ? (1 - 1 / (1 - D / 100)) * 100 : null;
  const prot = c.category === "Protetto" || /protect|protezione|garantit/i.test(`${c.type || ""} ${c.typeMarket || ""}`);
  const callOk = /^(no|-|–|\s*)$/i.test(String(c.callable || "")) ? null : c.callable;
  const barLbl = prot || hiB ? "Barriera" : "Barriera capitale";
  const distTxt = D == null ? null : below ? `sotto la barriera del ${pct(Dsotto, 1)}` : pct(D, 1);

  // descrizione in parole: è quella che leggono motori e assistenti
  const s = [];
  s.push(`Il certificato <b>${esc(isin)}</b> è un <b>${esc(type)}</b> emesso da ${esc(c.issuer || "emittente non indicato")}${c.platform && c.platform !== c.issuer ? ` (piattaforma ${esc(c.platform)})` : ""}${c.market ? `, quotato su ${esc(c.market)}` : ""}, con sottostante ${unds.length > 1 ? "i titoli" : ""} ${esc(undTxt)}.`);
  if (c.couponPa) s.push(`Prevede una cedola${c.triggerPct ? " condizionata" : ""} del <b>${pct(c.couponPa)} annuo</b>${freq ? `, pagata con frequenza ${freq}` : ""}${c.triggerPct ? `, se ${unds.length > 1 ? "tutti i sottostanti sono" : "il sottostante è"} sopra il ${pct(c.triggerPct, 1)} dello strike` : ""}${c.memory ? ", con effetto memoria (le cedole non pagate vengono recuperate)" : ""}.`);
  if (c.barrierPct) s.push(`La ${barLbl.toLowerCase()} è al <b>${pct(c.barrierPct, 1)}</b> dello strike${c.barrierType ? ` (osservazione ${c.barrierType === "continua" ? "continua" : "solo a scadenza"})` : ""}${D != null ? `; il sottostante peggiore${c.worstName ? `, ${esc(c.worstName)},` : ""} ${!below ? `può scendere ancora del ${pct(D, 1)} prima di toccarla` : `è <b class="bad">sotto la barriera del ${pct(Dsotto, 1)}</b> (dovrebbe risalire del ${pct(-D, 1)} per tornarci)`}` : ""}${prot ? ". Il capitale è protetto a scadenza nella misura indicata nel KID" : ""}.`);
  if (c.autocallPct || callOk) s.push(`Rimborso anticipato: ${esc(callOk || "previsto")}${c.autocallPct ? ` se i sottostanti sono sopra il ${pct(c.autocallPct, 1)} dello strike` : ""}${c.nextCallDate ? `, prossima data ${day(c.nextCallDate)}` : ""}.`);
  if (c.maturity) s.push(c.maturity >= "2090" ? "È un certificato <b>open end</b>, senza scadenza." : `Scadenza il <b>${day(c.maturity)}</b>.`);
  if (price) s.push(`Ultimo prezzo denaro/lettera: ${price}${c.nominal ? ` su nominale ${num(c.nominal)}` : ""}${c.priceAt ? ` (${day(c.priceAt)})` : ""}.`);
  if (prob != null) s.push(`Probabilità stimata che la barriera tenga fino a scadenza: <b>${prob}%</b> (simulazione statistica sulla volatilità storica, non una previsione).`);

  const kv = [["ISIN", isin], ["Emittente", c.issuer], ["Tipologia", type], ["Mercato", c.market], ["Cedola annua", pct(c.couponPa)],
    ["Frequenza cedola", freq], ["Effetto memoria", c.memory == null ? null : c.memory ? "Sì" : "No"], ["Trigger cedola", pct(c.triggerPct, 1)],
    [barLbl, pct(c.barrierPct, 1)], ["Tipo barriera", c.barrierType], ["Distanza dalla barriera", distTxt], ["Distanza calcolata il", D != null ? day(c.distAt) : null],
    ["Livello autocall", pct(c.autocallPct, 1)], ["Prossima cedola", day(c.nextCouponDate)], ["Prossimo richiamo", day(c.nextCallDate)],
    ["Scadenza", day(c.maturity)], ["Denaro / lettera", price], ["Nominale", num(c.nominal)], ["Prob. tenuta barriera", prob != null ? prob + "%" : null],
    ["Settore", c.sector]].filter(r => r[1] != null && r[1] !== "");

  // scenari a scadenza (ipotesi semplificata): rimborso in % del nominale se il sottostante peggiore cambia di X% da oggi
  let scen = "";
  // esclusi protetti e strutture con rimborso diverso da «100 se la barriera tiene» (bonus, twin win, airbag, shark fin, discount, tracker, reverse)
  const noScen = prot || /bonus|twin|airbag|shark|discount|tracker|reverse(?! convertible)/i.test(`${c.type || ""} ${c.typeMarket || ""}`);
  if (!noScen && B > 5 && B < 100 && D != null && D > -100 && D < 100 && !c.expired && !/leva|turbo|mini|warrant/i.test(type)) {
    const x = (B / 100) / (1 - D / 100);  // livello di oggi del peggiore rispetto allo strike
    const px = c.ask && c.nominal ? c.ask / c.nominal * 100 : null;
    const sc = [-60, -40, -20, 0, 20].map(ch => { const r = x * (1 + ch / 100); const rb = r >= B / 100 ? 100 : Math.max(0, r * 100); return [ch, r * 100, rb]; });
    const chB = (B / 100 / x - 1) * 100;  // variazione che porta il peggiore esattamente sulla barriera
    if (sc.every(r => Math.abs(r[0] - chB) > 0.5)) sc.push([chB, B, 100, true]);
    sc.sort((a, b) => a[0] - b[0]);
    scen = `<h2>Scenari a scadenza</h2><p>Quanto rimborserebbe il certificato a scadenza, in percentuale del nominale, se il sottostante peggiore
${c.worstName ? `(oggi ${esc(c.worstName)}) ` : ""}finisse più in basso o più in alto di oggi. Ipotesi semplificata: barriera osservata solo a scadenza, cedole escluse, emittente solvibile.</p>
<div class="tw"><table><thead><tr><th>Peggiore a scadenza rispetto a oggi</th><th class="r">Livello sullo strike</th><th class="r">Rimborso</th>${px ? `<th class="r">Rispetto al prezzo di oggi</th>` : ""}</tr></thead><tbody>
${sc.map(([ch, lv, rb, bar]) => `<tr><td>${ch > 0 ? "+" : ""}${num(ch, 1)}%${bar ? " (sulla barriera)" : ""}</td><td class="r">${num(lv)}%</td><td class="r"><b>${num(rb)}%</b></td>${px ? `<td class="r">${rb >= px ? "+" : ""}${num(rb - px)} punti</td>` : ""}</tr>`).join("")}
</tbody></table></div><p class="note">Calcolo indicativo a partire da barriera (${pct(B, 1)}) e distanza dalla barriera di oggi (${distTxt}). Non è una previsione: il rimborso effettivo dipende dalle regole del prospetto (strike, osservazioni, eventuale rimborso anticipato) e dal rischio emittente. Fanno fede KID e condizioni definitive.</p>`;
  }

  const det = new Map((c.underlyingsDetail || []).map(u => [u.name, u]));
  const risk = new Map([...(c.underlyingsRisk || []).map(u => [u.name, u]), ...RK]);
  const undRows = unds.map(n => {
    const d = det.get(n) || {}, r = risk.get(n) || {}, t = tick.get(n), hub = t && hubs?.tickers?.[t];
    return `<tr><td>${hub ? `<a href="/certificati/${hub}">${esc(n)}</a>` : esc(n)}</td><td class="r">${num(d.strike, 4) ?? "–"}</td><td class="r">${pct(d.dist ?? r.dist, 1) ?? "–"}</td><td class="r">${r.vol1y != null ? pct(r.vol1y * 100, 0) : "–"}</td></tr>`;
  }).join("");

  const links = [];
  if (iss) links.push(`<a href="/certificati/${iss}">Tutti i certificati ${esc(c.issuer)}</a>`);
  for (const f of cat) links.push(`<a href="/certificati/${f[1]}">Certificati ${esc(f[0])}</a>`);
  for (const n of unds) { const h = hubs?.tickers?.[tick.get(n)]; if (h) links.push(`<a href="/certificati/${h}">Certificati su ${esc(n)}</a>`); }
  if (c.sector && hubs?.sectors?.[c.sector]) links.push(`<a href="/certificati/${hubs.sectors[c.sector]}">Settore ${esc(c.sector)}</a>`);
  // liste tematiche che contengono questo certificato (solo se la pagina esiste)
  const sp = new Set(hubs?.special || []), addSp = (slug, t) => { if (sp.has(slug)) links.push(`<a href="/certificati/${slug}">${t}</a>`); };
  const ts = (c.underlyingsRisk || []).map(u => u.ticker);
  if (ts.length && ts.every(t => t && !/^\^|=|-/.test(t))) {
    const suf = new Set(ts.map(t => t.includes(".") ? t.split(".").pop() : "US"));
    const EU = ["MI", "DE", "PA", "AS", "MC", "BR", "LS", "HE", "VI", "IR", "F"];
    if (suf.size === 1 && suf.has("MI")) addSp("su-azioni-italiane", "Certificati su azioni italiane");
    else if (suf.size === 1 && suf.has("US")) addSp("su-azioni-americane", "Certificati su azioni americane");
    if ([...suf].every(x => EU.includes(x))) addSp("su-azioni-europee", "Certificati su azioni dell'area euro");
  }
  const okDist = c.distBarrier == null || c.distBarrier >= 0;
  if (c.freq && okDist) { const lv = [12, 10, 8].find(v => (c.couponPa || 0) >= v); if (lv) addSp(`cedola-dal-${lv}-per-cento`, `Certificati con cedola ${lv === 8 ? "dall'" : "dal "}${lv}% annuo in su`); }
  const FQ = { "1m": ["cedola-mensile", "Certificati con cedola mensile"], "3m": ["cedola-trimestrale", "Certificati con cedola trimestrale"], "12m": ["cedola-annuale", "Certificati con cedola annuale"] }[c.freq];
  if (FQ) addSp(FQ[0], FQ[1]);
  if (c.memory) addSp("effetto-memoria", "Certificati con effetto memoria");
  if (c.maturity && c.maturity < "2090") addSp(`scadenza-${String(c.maturity).slice(0, 4)}`, `Certificati in scadenza nel ${String(c.maturity).slice(0, 4)}`);
  links.push(`<a href="/statistiche/">Statistiche del mercato dei certificati</a>`);

  const nums = [c.couponPa && `cedola ${pct(c.couponPa)}`, c.barrierPct && `barriera ${pct(c.barrierPct, 0)}`].filter(Boolean).join(", ");
  const title = `${isin} ${type}${nums ? ` (${nums})` : ""} su ${undTxt} | Radar Certificati`;
  // domande in chiaro sotto la scheda: sono quelle che si scrivono cercando un ISIN
  const qa = [];
  if (c.couponPa) qa.push([`Quanto rende il certificato ${isin}?`, `Prevede una cedola${c.triggerPct ? " condizionata" : ""} del ${pct(c.couponPa)} annuo${freq ? ` con pagamento ${freq}` : ""}${c.memory ? " ed effetto memoria" : ""}. ${c.triggerPct ? "La cedola è pagata solo se alla data di osservazione i sottostanti sono sopra il livello trigger: non è garantita." : "Il rendimento effettivo dipende dal prezzo di acquisto e dal rimborso a scadenza."}`]);
  if (c.barrierPct) qa.push([`Dov'è la barriera del certificato ${isin}?`, `La ${barLbl.toLowerCase()} è al ${pct(c.barrierPct, 1)} del valore iniziale${D != null ? (!below ? `; oggi il sottostante peggiore è sopra la barriera del ${pct(c.distBarrier, 1)}` : `; oggi il sottostante peggiore è sotto la barriera del ${pct(Dsotto, 1)}`) : ""}. ${prot ? "Il capitale è protetto a scadenza nella misura indicata nel KID, salvo insolvenza dell'emittente; la barriera riguarda cedole o premio." : hiB ? "La barriera è sopra il livello iniziale: il suo funzionamento è descritto nel KID e nelle condizioni definitive." : "Se a scadenza il peggiore è sotto la barriera, il rimborso segue la sua perdita."}`]);
  if (c.maturity) qa.push([`Quando scade il certificato ${isin}?`, `${c.maturity >= "2090" ? "Non ha una scadenza (open end)" : `Scade il ${day(c.maturity)}`}${callOk || c.autocallPct ? `, ma può essere rimborsato in anticipo${c.nextCallDate ? ` (prossima data ${day(c.nextCallDate)})` : ""}` : ""}.`]);
  if (c.issuer) qa.push([`Chi emette il certificato ${isin}?`, `È emesso da ${c.issuer}${c.market ? ` ed è quotato su ${c.market}` : ""}. Chi lo compra è esposto anche al rischio che l'emittente non sia in grado di pagare.`]);
  const desc = [`${type} di ${c.issuer || "emittente n.d."} su ${undTxt}`, c.couponPa && `cedola ${pct(c.couponPa)} annua`,
    c.barrierPct && `barriera ${pct(c.barrierPct, 1)}`, c.distBarrier != null && c.distBarrier >= 0 && c.distBarrier < 100 && !(c.barrierPct > 100) && `distanza ${pct(c.distBarrier, 1)}`,
    c.maturity && `scadenza ${day(c.maturity)}`].filter(Boolean).join(", ") + (prob != null ? ". Prezzo, probabilità di tenuta della barriera e storico, gratis." : ". Prezzo e storico, gratis.");
  const url = `${SITE}/certificato/${isin}`;
  const ld = [{
    "@context": "https://schema.org", "@type": "FinancialProduct", name: `${type} ${isin}`, identifier: isin, url,
    ...(lastMod(c) ? { dateModified: lastMod(c).slice(0, 10) } : {}), publisher: { "@type": "Organization", name: "Radar Certificati", url: SITE + "/" },
    description: desc, category: c.category || type, provider: c.issuer ? { "@type": "Organization", name: c.issuer } : undefined,
    ...(c.couponPa ? { annualPercentageRate: c.couponPa } : {}),
    additionalProperty: kv.map(([k, v]) => ({ "@type": "PropertyValue", name: k, value: String(v) })),
  }, {
    "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: [
      { "@type": "ListItem", position: 1, name: "Radar Certificati", item: SITE + "/" },
      ...(iss ? [{ "@type": "ListItem", position: 2, name: c.issuer, item: `${SITE}/certificati/${iss}` }] : []),
      { "@type": "ListItem", position: iss ? 3 : 2, name: isin, item: url }],
  }, ...(qa.length ? [{ "@context": "https://schema.org", "@type": "FAQPage", mainEntity: qa.map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })) }] : [])];
  const body = `<p class="crumbs"><a href="/">Radar Certificati</a> › ${iss ? `<a href="/certificati/${iss}">${esc(c.issuer)}</a> › ` : ""}${esc(isin)}</p>
<h1>${esc(type)} su ${esc(undTxt)}</h1><p class="sub">ISIN ${esc(isin)} · ${esc(c.issuer || "")}${c.updatedAt ? ` · dati del ${day(c.updatedAt)}` : ""}</p>
<p class="lead">${s.join(" ")}</p>
<div class="btns"><a class="btn primary" href="/#isin=${isin}&q=${isin}">Apri nel radar: grafici, rendimento, confronto</a>${c.url && !/borsaitaliana\.it|vorvel\.eu/.test(c.url) ? `<a class="btn" href="${esc(c.url)}" rel="nofollow noopener" target="_blank">Scheda emittente (KID e documenti)</a>` : ""}
${mktBtn(isin, c)}</div>
<h2>Dati principali</h2><div class="card"><dl class="kv">${kv.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></div>
${unds.length ? `<h2>Sottostanti</h2><div class="tw"><table><thead><tr><th>Sottostante</th><th class="r">Strike</th><th class="r">Distanza barriera</th><th class="r">Volatilità 1 anno</th></tr></thead><tbody>${undRows}</tbody></table></div>` : ""}
${scen}
${calHtml(c)}
${spark(hist)}
${qa.length ? `<h2>Domande frequenti su ${esc(isin)}</h2>${qa.map(([q, a]) => `<details open><summary>${esc(q)}</summary><p>${esc(a)}</p></details>`).join("")}` : ""}
${sim?.length ? `<h2>Altri certificati sugli stessi sottostanti</h2><div class="tw"><table><thead><tr><th>ISIN</th><th>Tipologia</th><th class="r">Cedola annua</th><th class="r">Barriera</th><th class="r">Scadenza</th></tr></thead><tbody>${sim.map(([i, t, e, cp, b, m]) => `<tr><td><a href="/certificato/${esc(i)}">${esc(i)}</a> <span class="note">${esc(e)}</span></td><td>${esc(t)}</td><td class="r">${cp ? pct(cp) : "–"}</td><td class="r">${b ? pct(b, 0) : "–"}</td><td class="r">${esc(day(m) || "–")}</td></tr>`).join("")}</tbody></table></div><p class="note">Prima quelli con gli stessi sottostanti, poi in ordine di scadenza: non è una classifica né un suggerimento.</p>` : ""}
${links.length ? `<h2>Raccolte collegate</h2><ul class="tags">${links.map(l => `<li>${l}</li>`).join("")}</ul>` : ""}
<p class="note">Fonte: ${esc(!c.source ? "fonti pubbliche" : /^[a-z0-9_]+$/.test(c.source) ? `sito dell'emittente ${c.issuer || ""}`.trim() : c.source)}${c.priceSource ? `; prezzi: ${esc(c.priceSource)}` : ""}. Le informazioni possono essere incomplete o non aggiornate: verificare sempre KID e term sheet.</p>
<p class="warn"><b>Non è una raccomandazione.</b> Questa scheda descrive il certificato con dati pubblici e calcoli automatici; non dice se è adatto a chi legge. I certificati sono strumenti complessi: si può perdere anche tutto il capitale investito. <a href="/note-legali">Avvertenze complete</a> · <a href="/metodologia">Come sono calcolati i dati</a> · <a href="/guida-certificati">Guida ai certificati</a></p>`;
  return page({ title, desc, canonical: url, body, ld });
}

function archivedPage(isin, c, lastSeen, hubs) {
  const unds = c.underlyings || [], type = c.type || c.category || "Certificato";
  const undTxt = unds.length > 3 ? unds.slice(0, 3).join(", ") + ` e altri ${unds.length - 3}` : unds.join(", ") || "sottostanti non indicati";
  const url = `${SITE}/certificato/${isin}`, iss = hubs?.issuers?.[c.issuer];
  const past = c.maturity && c.maturity <= (lastSeen || "");
  const why = c.expired || past ? `è arrivato a scadenza${c.maturity ? ` il ${day(c.maturity)}` : ""}`
    : `non risulta più quotato nei dati del radar dal ${day(lastSeen)}: può essere stato rimborsato in anticipo (autocall o richiamo dell'emittente), ritirato dalla quotazione o non più pubblicato dalle fonti`;
  const kv = [["ISIN", isin], ["Emittente", c.issuer], ["Tipologia", type], ["Mercato", c.market], ["Cedola annua", pct(c.couponPa)],
    [c.category === "Protetto" || /protect|protezione|garantit/i.test(`${c.type || ""} ${c.typeMarket || ""}`) || +c.barrierPct > 100 ? "Barriera" : "Barriera capitale", pct(c.barrierPct, 1)], ["Scadenza", day(c.maturity)], ["Ultima rilevazione", day(lastSeen)],
    ["Ultimo prezzo denaro / lettera", c.bid && c.ask ? `${num(c.bid)} / ${num(c.ask)}` : null], ["Nominale", num(c.nominal)], ["Settore", c.sector]]
    .filter(r => r[1] != null && r[1] !== "");
  const body = `<p class="crumbs"><a href="/">Radar Certificati</a> › ${iss ? `<a href="/certificati/${iss}">${esc(c.issuer)}</a> › ` : ""}${esc(isin)}</p>
<h1>${esc(type)} su ${esc(undTxt)} (non più quotato)</h1><p class="sub">ISIN ${esc(isin)} · ${esc(c.issuer || "")} · ultimo dato del ${day(lastSeen)}</p>
<p class="lead">Il certificato <b>${esc(isin)}</b> (${esc(type)} di ${esc(c.issuer || "emittente non indicato")} su ${esc(undTxt)}) ${why}.
L'esito effettivo (rimborso, importo, ultime cedole) è negli avvisi ufficiali dell'emittente e di Borsa Italiana.</p>
<div class="btns"><a class="btn primary" href="/#q=${encodeURIComponent(unds[0] || c.issuer || "")}">Certificati simili oggi quotati</a>${iss ? `<a class="btn" href="/certificati/${iss}">Tutti i certificati ${esc(c.issuer)}</a>` : ""}${mktBtn(isin, c)}</div>
<h2>Ultimi dati noti</h2><div class="card"><dl class="kv">${kv.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></div>
<p class="warn"><b>Non è una raccomandazione.</b> Dati storici indicativi raccolti da fonti pubbliche, possono essere incompleti o errati. Fanno fede gli avvisi e i documenti ufficiali dell'emittente. <a href="/note-legali">Avvertenze complete</a></p>`;
  const desc = `${isin}, ${type} di ${c.issuer || ""} su ${undTxt}: non più quotato. Ultimi dati noti: cedola, barriera, scadenza e prezzo.`;
  return page({ title: `${isin}: ${type} su ${undTxt} (non più quotato) | Radar Certificati`, desc, canonical: url, body,
    ld: [{ "@context": "https://schema.org", "@type": "FinancialProduct", name: `${type} ${isin}`, identifier: isin, url, ...(lastSeen ? { dateModified: lastSeen } : {}),
      description: desc, publisher: { "@type": "Organization", name: "Radar Certificati", url: SITE + "/" },
      provider: c.issuer ? { "@type": "Organization", name: c.issuer } : undefined }, {
      "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: [
        { "@type": "ListItem", position: 1, name: "Radar Certificati", item: SITE + "/" },
        ...(iss ? [{ "@type": "ListItem", position: 2, name: c.issuer, item: `${SITE}/certificati/${iss}` }] : []),
        { "@type": "ListItem", position: iss ? 3 : 2, name: isin, item: url }] }] });
}

function notFound(isin) {
  const body = `<h1>Certificato non trovato</h1><p class="lead">${isin ? `L'ISIN <b>${esc(isin)}</b> non è nell'archivio del radar (forse scaduto o rimborsato).` : "Pagina inesistente."}</p>
<div class="btns"><a class="btn primary" href="/">Cerca nel radar</a>${isin ? `<a class="btn" href="https://www.borsaitaliana.it/borsa/cw-e-certificates/scheda/${esc(isin)}-SEDX.html?lang=it" rel="nofollow noopener">Cercalo su Borsa Italiana</a>` : ""}</div>`;
  return new Response(page({ title: "Non trovato | Radar Certificati", desc: "Pagina non trovata", body, noindex: true }),
    { status: 404, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=600" } });
}

// Prezzo "live" di una scheda: ultimo contratto (e denaro/lettera se presenti nell'HTML: di solito il book arriva via JS ed è vuoto) da Borsa Italiana (ritardo 15 min, gratis),
// chiesto solo quando qualcuno apre il certificato e tenuto 2 minuti nella cache di Cloudflare.
// Se Borsa non risponde si restituisce {ok:false} e il sito mostra il prezzo del robot.
const LIVE_URL = {
  SEDX: i => `https://www.borsaitaliana.it/borsa/cw-e-certificates/dati-mercato.html?isin=${i}&mic=SEDX&lang=it`,
  ETLX: i => `https://www.borsaitaliana.it/borsa/cw-e-certificates/eurotlx/dati-completi.html?isin=${i}&mic=ETLX&lang=it`,
};
const itNum = s => { const v = parseFloat(String(s || "").replace(/\./g, "").replace(",", ".")); return isFinite(v) && v > 0 ? v : null; };

function parseBook(html) {
  const t = html.replace(/<script[\s\S]*?<\/script>/g, " ").replace(/<[^>]+>/g, "|").replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ").split("|").map(x => x.trim()).filter(Boolean);
  const a = t.indexOf("Prezzo Acquisto");
  if (a < 0) return null;
  let h = a; while (h > 0 && /^(N|Numero Proposte|Volume Acquisto)$/.test(t[h - 1])) h--;
  let e = a; while (/^(Prezzo Acquisto|Prezzo Vendita|Volume Vendita|Numero Proposte)$/.test(t[e])) e++;
  // prima riga del book: dal livello "1" al livello "2", che deve cadere esattamente dopo una riga piena. Con il book vuoto Borsa scrive solo "1 2 3 4 5":
  // senza questo controllo i numeri dei livelli venivano letti come prezzi (denaro 4, lettera 5)
  const head = t.slice(h, e);
  const row = t[e] === "1" && t[e + head.length] === "2" ? t.slice(e, e + head.length) : [];
  let bid = itNum(row[head.indexOf("Prezzo Acquisto")]), ask = itNum(row[head.indexOf("Prezzo Vendita")]);
  const after = k => { const i = t.indexOf(k); return i < 0 ? null : t[i + 1]; };
  const last = itNum(after("Prezzo Ultimo Contratto")), lastAt = (after("Data - Ora Ultimo Contratto") || "").match(/^\d\d\/\d\d\/\d\d - [\d.]+$/)?.[0] || null;
  if (bid && ask && (bid > ask || ask / bid > 1.5)) return null;  // book incoerente: meglio niente
  const ref = last || itNum(after("Prezzo di riferimento"));
  if (ref && [bid, ask].some(v => v && (v / ref > 2 || v / ref < 0.5))) bid = ask = null;  // lontano dall'ultimo prezzo: lettura sbagliata
  return bid || ask || last ? { bid, ask, last, lastAt } : null;
}

async function live(isin, mic, ctx) {
  const key = new Request(`${SITE}/api/live/${isin}?m=${mic}`), cache = caches.default;
  const hit = await cache.match(key);
  if (hit) return hit;
  let out = { ok: false };
  try {
    const r = await fetch(LIVE_URL[mic](isin), { headers: { "user-agent": "Mozilla/5.0 (compatible; RadarCertificati/1.0)", "accept-language": "it-IT" }, signal: AbortSignal.timeout(6000) });
    const b = r.ok && parseBook(await r.text());
    if (b) out = { ok: true, isin, ...b, at: new Date().toISOString(), delayMin: 15, source: "Borsa Italiana" };
  } catch (e) { /* Borsa lenta o irraggiungibile: resta il prezzo del robot */ }
  const res = new Response(JSON.stringify(out), { headers: { "content-type": "application/json; charset=utf-8",
    "cache-control": `public, max-age=${out.ok ? 120 : 600}`, "access-control-allow-origin": "*", "x-robots-tag": "noindex" } });
  ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

// Orologio del robot (Cloudflare Cron Triggers, in wrangler.jsonc): GitHub ritarda di ore o salta le run
// programmate (6/11: nessuna partita). Nelle finestre 09:35-11:59 e 16:15-18:59 di Roma, se la fascia di oggi
// non è ancora pubblicata, avvia il workflow (input auto: salta da solo se la borsa è chiusa o la fascia è fatta).
// Segreto richiesto nel Worker: GH_TOKEN = token GitHub fine-grained, solo questo repository, Actions: write.
const REPO = "brunocottino/radar-certificati";
function romeNow(d) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", year: "numeric",
    month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", weekday: "short", hourCycle: "h23",
  }).formatToParts(d).map(x => [x.type, x.value]));
  return { hm: +(p.hour + p.minute), wd: p.weekday, day: `${p.year}-${p.month}-${p.day}` };
}
async function clockTick(env, when) {
  if (!env.GH_TOKEN) return console.log("Orologio: manca il segreto GH_TOKEN");
  const { hm, wd, day } = romeNow(when);
  if (wd === "Sat" || wd === "Sun") return;
  const slot = hm >= 935 && hm < 1200 ? "09:35" : hm >= 1615 && hm < 1900 ? "16:15" : null;
  if (!slot) return;  // occorrenza dell'altro fuso (ora legale/solare)
  const h = { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json",
    "x-github-api-version": "2022-11-28", "user-agent": "radar-cron" };
  const api = `https://api.github.com/repos/${REPO}`;
  const c = await fetch(`${api}/commits?sha=main&per_page=15`, { headers: h }).then(r => r.ok ? r.json() : []);
  if (c.some(x => x.commit?.message?.split("\n")[0] === `Dati certificati ${day} ${slot}`)) return;
  const q = await fetch(`${api}/actions/workflows/scrape.yml/runs?per_page=5`, { headers: h }).then(r => r.ok ? r.json() : {});
  if ((q.workflow_runs || []).some(r => r.status !== "completed")) return console.log("Orologio: robot già in corsa");
  const r = await fetch(`${api}/actions/workflows/scrape.yml/dispatches`, { method: "POST", headers: h,
    body: JSON.stringify({ ref: "main", inputs: { auto: "true" } }) });
  console.log(`Orologio: Roma ${day} ${hm}, fascia ${slot} → avvio robot HTTP ${r.status}`);
}

/* ---------- contatore delle visite (Durable Object "Visite", SQLite) ----------
   Una PERSONA si conta solo quando la pagina si apre davvero in un browser: il worker aggiunge a ogni pagina un piccolo script che,
   dopo un secondo con la pagina visibile, manda un segnale a /api/v. I robot che leggono solo l'HTML (anche quelli travestiti da browser)
   non lo mandano; i browser automatici (navigator.webdriver) e le connessioni da data center (Amazon, Google Cloud, Azure…) vanno tra i robot.
   Visitatori unici del giorno: impronta anonima (hash di IP + browser + giorno), mai salvata in chiaro e cancellata il giorno dopo.
   Le richieste dei robot dichiarati (Googlebot, Bingbot, ChatGPT…) si contano a parte. Niente cookie.
   La pagina con i numeri è /visite-2onz6a5vtf (noindex): solo per il proprietario. */
import { DurableObject } from "cloudflare:workers";
const VISITE_PATH = "/visite-2onz6a5vtf";
const BOT_NAMES = [["Googlebot", /googlebot|google-inspectiontool|googleother|adsbot-google|storebot-google/i], ["Bingbot", /bingbot|bingpreview|msnbot/i],
  ["ChatGPT", /gptbot|chatgpt-user|oai-searchbot/i], ["Claude", /claudebot|claude-user|claude-searchbot|anthropic/i], ["Perplexity", /perplexity/i],
  ["Applebot", /applebot/i], ["DuckDuckGo", /duckduckbot|duckassist/i], ["Yandex", /yandex/i], ["Meta", /meta-external|facebookexternalhit|facebookbot/i],
  ["Altri motori e SEO", /ahrefs|semrush|mj12|dotbot|petalbot|seznam|qwant|ecosia|bytespider|amazonbot|ccbot|mistral|cohere|you\.com|diffbot|timpibot|imagesift/i]];
const IS_BOT = /bot|crawl|spider|slurp|preview|lighthouse|headless|phantom|puppeteer|playwright|selenium|curl|wget|python|httpclient|axios|node-fetch|undici|go-http|java\/|okhttp|scrapy|monitor|uptime|check|whatsapp|telegram|discord|slack/i;
const DATACENTER = /amazon|aws|google llc|google cloud|microsoft|azure|digitalocean|ovh|hetzner|linode|akamai|alibaba|tencent|huawei cloud|oracle|vultr|contabo|leaseweb|choopa|m247|scaleway|cloudflare|fastly|datacamp|hostinger|ionos|zenlayer|psychz|quadranet|colocrossing|g-core|byteplus|bytedance/i;
const romeDay = (d = new Date()) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Rome" }).format(d);
const romeTime = (d = new Date()) => new Intl.DateTimeFormat("it-IT", { timeZone: "Europe/Rome", hour: "2-digit", minute: "2-digit" }).format(d);
const romeHour = (d = new Date()) => +new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", hour: "2-digit", hourCycle: "h23" }).format(d);
function refSource(ref, host) {
  if (!ref) return "Diretto (link salvato, app, email)";
  let h; try { h = new URL(ref).hostname.replace(/^www\./, ""); } catch { return "Altro"; }
  if (h === host || h.endsWith("radarcertificati.com") || h.endsWith(".workers.dev")) return null;  // navigazione interna: non è una fonte
  if (/(^|\.)google\./.test(h) || h === "android-app") return "Google"; if (/bing\.com$/.test(h)) return "Bing"; if (/chatgpt\.com$|openai\.com$/.test(h)) return "ChatGPT";
  if (/perplexity\.ai$/.test(h)) return "Perplexity"; if (/claude\.ai$/.test(h)) return "Claude"; if (/duckduckgo\.com$/.test(h)) return "DuckDuckGo";
  if (/copilot\.microsoft\.com$/.test(h)) return "Copilot"; if (/gemini\.google\.com$/.test(h)) return "Gemini";
  if (/facebook\.com$|fb\.me$|instagram\.com$/.test(h)) return "Facebook / Instagram"; if (/linkedin\.com$|lnkd\.in$/.test(h)) return "LinkedIn";
  if (/t\.co$|twitter\.com$|x\.com$/.test(h)) return "X (Twitter)"; if (/whatsapp|wa\.me/.test(h)) return "WhatsApp"; if (/yahoo\./.test(h)) return "Yahoo";
  if (/ecosia|qwant|libero|virgilio/.test(h)) return h.split(".").slice(-2, -1)[0].replace(/^./, c => c.toUpperCase());
  return h;
}
const pageGroup = p => p === "/" || p === "/index.html" ? "Radar (home)" : p.startsWith("/certificato/") ? "Schede certificato"
  : p.startsWith("/statistiche") ? "Statistiche" : p.startsWith("/certificati/") ? (p === "/certificati/" || p === "/certificati/index.html" ? "Indice raccolte" : "Raccolte")
  : p.startsWith("/guida") ? "Guida" : p.replace(/\.html$/, "");
async function sha(t) { const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)); return [...new Uint8Array(b)].slice(0, 10).map(x => x.toString(16).padStart(2, "0")).join(""); }
const stubOf = env => env.VISITE.get(env.VISITE.idFromName("sito"));
// richiesta di una pagina HTML: si contano solo i robot (dichiarati e no); le persone arrivano dal segnale /api/v
async function countRequest(request, env, u) {
  if (!env.VISITE) return;
  const ua = request.headers.get("user-agent") || "", day = romeDay();
  const bot = BOT_NAMES.find(([, r]) => r.test(ua));
  const items = [["req", "pagine"]];
  if (bot) items.push(["bot", bot[0]], ["botpage", pageGroup(u.pathname)]);
  await stubOf(env).add(day, items, null, null);
}
// segnale dal browser: è una persona (salvo data center e browser automatici)
async function countBeacon(request, env) {
  if (!env.VISITE) return new Response(null, { status: 204 });
  let d = {}; try { d = await request.json(); } catch {}
  if (!d || typeof d.p !== "string") return new Response(null, { status: 204 });  // segnale non valido: non si conta
  const ua = request.headers.get("user-agent") || "", cf = request.cf || {}, day = romeDay();
  const path = String(d.p || "/").slice(0, 120).replace(/[?#].*$/, "");
  const site = new URL(request.url).hostname;
  if (!ua || IS_BOT.test(ua) || BOT_NAMES.some(([, r]) => r.test(ua)) || d.wd || DATACENTER.test(cf.asOrganization || "")) {
    await stubOf(env).add(day, [["auto", cf.asOrganization ? String(cf.asOrganization).slice(0, 40) : "sconosciuto"]], null, null);
    return new Response(null, { status: 204 });
  }
  const dev = /ipad|tablet/i.test(ua) ? "Tablet" : /mobile|android|iphone/i.test(ua) ? "Telefono" : "Computer";
  const src = refSource(d.r || "", site);
  const country = cf.country || "?";
  const items = [["tot", "pagine"], ["page", pageGroup(path)], ["path", path], ["hour", String(romeHour()).padStart(2, "0")]];
  const stub = stubOf(env);
  const h = await sha(`${request.headers.get("cf-connecting-ip") || ""}|${ua}|${day}|${await stub.salt(day)}`);
  const first = { country, dev, src: src || null, city: cf.country === "IT" && cf.city ? String(cf.city).slice(0, 40) : null };
  await stub.add(day, items, h, { t: Date.now(), path, src: src || "", country, dev, city: first.city || "" }, first);
  return new Response(null, { status: 204 });
}
// script aggiunto a ogni pagina: un solo segnale per pagina aperta, dopo 1 secondo visibile
const BEACON = `<script>(()=>{try{if(navigator.webdriver||localStorage.getItem("rc-noc"))return;let s=0;const go=()=>{if(s||document.visibilityState!=="visible")return;s=1;
const b=JSON.stringify({p:location.pathname,r:document.referrer,wd:!!navigator.webdriver});
navigator.sendBeacon?navigator.sendBeacon("/api/v",new Blob([b],{type:"application/json"})):fetch("/api/v",{method:"POST",body:b,keepalive:true})};
const t=()=>setTimeout(go,1000);document.visibilityState==="visible"?t():document.addEventListener("visibilitychange",t,{once:true})}catch(e){}})()</script>`;
export class Visite extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS hits(day TEXT, kind TEXT, key TEXT, n INTEGER, PRIMARY KEY(day, kind, key))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS uv(day TEXT, h TEXT, PRIMARY KEY(day, h))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS recent(id INTEGER PRIMARY KEY AUTOINCREMENT, t INTEGER, path TEXT, src TEXT, country TEXT, dev TEXT, city TEXT)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)");
    // versione 2 del conteggio: i numeri «persone» dei primi giorni erano gonfiati dai robot travestiti, si ripartono da zero
    if (!this.sql.exec("SELECT v FROM meta WHERE k='v2'").toArray().length) {
      this.sql.exec("DELETE FROM hits WHERE kind IN ('tot','page','path','country','dev','ref')");
      this.sql.exec("DELETE FROM uv");
      this.sql.exec("INSERT INTO meta VALUES('v2', ?)", new Date().toISOString());
    }
  }
  // sale casuale del giorno per l'impronta dei visitatori: nuovo a ogni cambio di giorno, il vecchio si cancella
  // (insieme alle impronte dei giorni passati), così l'impronta non si può ricalcolare dall'IP
  salt(day) {
    const row = this.sql.exec("SELECT v FROM meta WHERE k='salt'").toArray()[0];
    if (row && String(row.v).startsWith(day + "|")) return row.v.slice(day.length + 1);
    const v = [...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2, "0")).join("");
    this.sql.exec("INSERT INTO meta VALUES('salt', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", `${day}|${v}`);
    this.sql.exec("DELETE FROM uv WHERE day < ?", day);
    return v;
  }
  inc(day, k, v) { this.sql.exec("INSERT INTO hits VALUES(?,?,?,1) ON CONFLICT(day,kind,key) DO UPDATE SET n=n+1", day, k, v); }
  add(day, items, h, rec, first) {
    if (Math.random() < 0.02) {
      this.sql.exec("DELETE FROM uv WHERE day < ?", day);  // pulizia delle impronte dei giorni passati
    }
    this.sql.exec("DELETE FROM recent WHERE id < (SELECT MAX(id) - 300 FROM recent)");
    for (const [k, v] of items) this.inc(day, k, v);
    // visitatore nuovo del giorno: l'impronta non c'era ancora → paese, dispositivo e fonte si contano una volta per persona
    if (h && this.sql.exec("INSERT OR IGNORE INTO uv VALUES(?,?)", day, h).rowsWritten) {
      this.inc(day, "tot", "visitatori");
      if (first) { this.inc(day, "country", first.country); this.inc(day, "dev", first.dev); if (first.src) this.inc(day, "ref", first.src); if (first.city) this.inc(day, "city", first.city); }
    } else if (first?.src && first.src !== "Diretto (link salvato, app, email)") this.inc(day, "ref", first.src);
    if (rec) this.sql.exec("INSERT INTO recent(t,path,src,country,dev,city) VALUES(?,?,?,?,?,?)", rec.t, rec.path, rec.src, rec.country, rec.dev, rec.city);
  }
  report(from) {
    return { rows: this.sql.exec("SELECT day, kind, key, n FROM hits WHERE day >= ? ORDER BY day", from).toArray(),
      recent: this.sql.exec("SELECT t, path, src, country, dev, city FROM recent ORDER BY id DESC LIMIT 40").toArray(),
      since: this.sql.exec("SELECT v FROM meta WHERE k='v2'").toArray()[0]?.v || null };
  }
}
async function visitePage(env, u) {
  const H = { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex, nofollow" };
  if (!env.VISITE) return new Response("Contatore non attivo", { status: 503, headers: H });
  const span = [1, 7, 30, 90].includes(+u.searchParams.get("g")) ? +u.searchParams.get("g") : 30;
  const today = romeDay(), from = romeDay(new Date(Date.now() - 90 * 864e5)), fromN = romeDay(new Date(Date.now() - (span - 1) * 864e5));
  const { rows, recent, since } = await stubOf(env).report(from);
  if (u.searchParams.get("formato") === "csv") {  // tutti i conteggi giorno per giorno, per Excel
    const q = v => `"${String(v).replace(/"/g, '""')}"`;
    const csv = "giorno;tipo;voce;numero\n" + rows.map(r => [r.day, r.kind, q(r.key), r.n].join(";")).join("\n");
    return new Response("\ufeff" + csv, { headers: { ...H, "content-type": "text/csv; charset=utf-8", "content-disposition": `attachment; filename="visite-radarcertificati-${today}.csv"` } });
  }
  const it = n => (n || 0).toLocaleString("it-IT");
  const country = c => { try { return new Intl.DisplayNames(["it"], { type: "region" }).of(c) || c; } catch { return c; } };
  const sum = (kind, a = fromN) => { const o = {}; for (const r of rows) if (r.kind === kind && r.day >= a) o[r.key] = (o[r.key] || 0) + r.n; return Object.entries(o).sort((x, y) => y[1] - x[1]); };
  const days = {}; for (const r of rows) (days[r.day] ||= {})[r.kind + ":" + r.key] = r.n;
  const g = (d, k) => days[d]?.[k] || 0;
  const tot = (k, a = fromN) => Object.keys(days).filter(d => d >= a).reduce((s, d) => s + g(d, k), 0);
  const yest = romeDay(new Date(Date.now() - 864e5));
  const delta = (a, b) => !b ? "" : `<small class="${a >= b ? "up" : "dn"}">${a >= b ? "▲" : "▼"} ${Math.abs(Math.round((a / b - 1) * 100))}% su ieri</small>`;
  const live = recent.filter(r => Date.now() - r.t < 5 * 60e3).length;
  // grafico giorno per giorno (ultimi 30 giorni, anche a zero)
  const dl = []; for (let i = 29; i >= 0; i--) dl.push(romeDay(new Date(Date.now() - i * 864e5)));
  const mx = Math.max(1, ...dl.map(d => g(d, "tot:visitatori")));
  const chart = `<div class="vchart">${dl.map(d => { const v = g(d, "tot:visitatori"), pv = g(d, "tot:pagine");
    return `<div class="vc" title="${d.slice(8)}/${d.slice(5, 7)}: ${v} persone, ${pv} pagine">${v ? `<em>${v}</em>` : ""}<span style="height:${Math.max(v ? 4 : 1, Math.round(v / mx * 88))}%"></span><i>${+d.slice(8)}</i></div>`; }).join("")}</div>`;
  // robot al giorno: motori di ricerca e assistenti IA (dicono se il sito viene letto e indicizzato)
  const SE = ["Googlebot", "Bingbot", "Yandex", "DuckDuckGo", "Applebot"], AI = ["ChatGPT", "Claude", "Perplexity", "Meta"];
  const gs = (d, l) => l.reduce((t, b) => t + g(d, "bot:" + b), 0);
  const bmx = Math.max(1, ...dl.map(d => gs(d, SE) + gs(d, AI)));
  const bchart = `<div class="vchart b">${dl.map(d => { const a = gs(d, SE), b = gs(d, AI);
    return `<div class="vc" title="${d.slice(8)}/${d.slice(5, 7)}: motori ${a}, IA ${b}"><span class="ai" style="height:${b ? Math.max(2, Math.round(b / bmx * 92)) : 0}%"></span><span style="height:${a ? Math.max(2, Math.round(a / bmx * 92)) : 0}%"></span><i>${+d.slice(8)}</i></div>`; }).join("")}</div>`;
  // ultimi 7 giorni contro i 7 precedenti
  const w = (k, a, b) => { let t = 0; for (let i = a; i < b; i++) t += k(romeDay(new Date(Date.now() - i * 864e5))); return t; };
  const p7 = w(d => g(d, "tot:visitatori"), 0, 7), p14 = w(d => g(d, "tot:visitatori"), 7, 14);
  const ai7 = w(d => gs(d, AI), 0, 7), se7 = w(d => gs(d, SE), 0, 7);
  const refs = sum("ref", romeDay(new Date(Date.now() - 6 * 864e5)));
  const SRC_SE = ["Google", "Bing", "DuckDuckGo", "Yahoo"], SRC_AI = ["ChatGPT", "Perplexity", "Claude", "Gemini", "Copilot"];
  const rs = l => refs.filter(x => l.includes(x[0])).reduce((t, x) => t + x[1], 0);
  const topRef = refs.find(x => x[0] !== "Diretto (link salvato, app, email)");
  const vs = (a, b) => !b ? "" : a >= b ? ` (<span class="up">+${Math.round((a / b - 1) * 100)}%</span> sulla settimana prima)` : ` (<span class="dn">−${Math.round((1 - a / b) * 100)}%</span> sulla settimana prima)`;
  const recap = `<section class="vbox vsum"><h2>In breve · ultimi 7 giorni</h2><ul>
<li><b>${it(p7)}</b> ${p7 === 1 ? "persona" : "persone"}${vs(p7, p14)}; oggi <b>${it(g(today, "tot:visitatori"))}</b>, ieri ${it(g(yest, "tot:visitatori"))}.</li>
<li>Visite arrivate dai motori di ricerca: <b>${it(rs(SRC_SE))}</b> · da assistenti IA: <b>${it(rs(SRC_AI))}</b>${topRef ? ` · prima fonte: <b>${esc(topRef[0])}</b>` : ""}.</li>
<li>Pagine lette dai motori di ricerca: <b>${it(se7)}</b> (Google ${it(w(d => g(d, "bot:Googlebot"), 0, 7))}) · dagli assistenti IA: <b>${it(ai7)}</b>.</li>
</ul></section>`;
  const hours = sum("hour", today), hmx = Math.max(1, ...hours.map(x => x[1])), hm = Object.fromEntries(hours);
  const hchart = `<div class="vchart h">${Array.from({ length: 24 }, (_, h) => { const k = String(h).padStart(2, "0"), v = hm[k] || 0;
    return `<div class="vc" title="ore ${k}: ${v} pagine"><span style="height:${Math.max(v ? 4 : 1, Math.round(v / hmx * 100))}%"></span><i>${h % 3 ? "" : h}</i></div>`; }).join("")}</div>`;
  const bars = (title, list, k = 12, fmt = x => x) => { const t = list.reduce((s, x) => s + x[1], 0) || 1, m = Math.max(1, ...list.map(x => x[1]));
    return `<section class="vbox"><h2>${title}</h2>${list.length ? list.slice(0, k).map(([a, b]) => `<div class="vrow"><span class="vl">${esc(fmt(a))}</span><span class="vb"><span style="width:${Math.max(2, Math.round(b / m * 100))}%"></span></span><b>${it(b)}</b><small>${Math.round(b / t * 100)}%</small></div>`).join("") : `<p class="note">Ancora nessun dato.</p>`}</section>`; };
  const bots = BOT_NAMES.map(b => b[0]).filter(b => tot("bot:" + b, from) > 0);
  const ago = t => { const m = Math.round((Date.now() - t) / 60e3); return m < 1 ? "ora" : m < 60 ? `${m} min fa` : romeTime(new Date(t)); };
  const tabs = [[1, "Oggi"], [7, "7 giorni"], [30, "30 giorni"], [90, "90 giorni"]].map(([n, l]) => `<a href="?g=${n}" class="${n === span ? "on" : ""}">${l}</a>`).join("");
  const body = `<style>
.vk{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}.vk div{background:var(--surface,#f4f6fa);border:1px solid var(--line,#e3e6ee);border-radius:16px;padding:14px}
.vk dt{font-size:.8rem;color:var(--muted,#5d6478)}.vk dd{margin:4px 0 0;font:700 1.9rem/1.1 Outfit,system-ui,sans-serif}.vk small{display:block;font-size:.75rem;margin-top:4px}.up{color:#1a7f37}.dn{color:#c2410c}
.vlive{display:inline-flex;align-items:center;gap:6px;font-weight:600}.vlive:before{content:"";width:9px;height:9px;border-radius:50%;background:${live ? "#22c55e" : "#9ca3af"};box-shadow:0 0 0 4px ${live ? "#22c55e33" : "transparent"}}
.vtabs{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 4px}.vtabs a{padding:6px 14px;border-radius:999px;border:1px solid var(--line,#e3e6ee);text-decoration:none;color:inherit;font-size:.9rem}.vtabs a.on{background:#1240e0;color:#fff;border-color:#1240e0}
.vchart{display:flex;align-items:flex-end;gap:3px;height:140px;padding:8px 0 18px;position:relative}.vchart .vc{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;position:relative}
.vchart .vc span{display:block;background:#1240e0;border-radius:5px 5px 2px 2px;min-height:1px}.vchart.h .vc span{background:#ff7a1a}.vchart i{position:absolute;bottom:-17px;left:0;right:0;text-align:center;font-size:.65rem;font-style:normal;color:var(--muted,#5d6478)}
.vgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}.vbox{background:var(--surface,#f4f6fa);border:1px solid var(--line,#e3e6ee);border-radius:16px;padding:12px 14px}.vbox h2{margin:0 0 8px;font-size:1rem}
.vrow{display:grid;grid-template-columns:minmax(0,1.4fr) 1fr auto 34px;gap:8px;align-items:center;font-size:.85rem;padding:3px 0}.vl{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.vb{background:#1240e01a;border-radius:99px;height:8px;overflow:hidden}.vb span{display:block;height:100%;background:#1240e0;border-radius:99px}.vrow small{color:var(--muted,#5d6478);text-align:right}
.vchart em{font-style:normal;font-size:.62rem;text-align:center;color:var(--muted,#5d6478);line-height:1.2}.vchart.b .vc{flex-direction:column-reverse;justify-content:flex-start}.vchart.b .vc{display:flex;flex-direction:column;justify-content:flex-end}
.vchart.b .vc span{border-radius:2px;background:#0f9d6b}.vchart.b .vc span.ai{background:#8b5cf6;border-radius:5px 5px 0 0}
.lg{font-weight:500;font-size:.8rem;margin-left:6px}.lg:before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}.lg.se:before{background:#0f9d6b}.lg.ai:before{background:#8b5cf6}
.vsum ul{margin:0;padding-left:18px;line-height:1.7}.vsum{margin:10px 0 4px}
@media (max-width:600px){.vchart em{display:none}.vrec td:nth-child(4){display:none}.vk dd{font-size:1.5rem}}
.vwide{grid-column:1/-1}.vrec{width:100%;border-collapse:collapse;font-size:.85rem}.vrec td{padding:5px 6px;border-top:1px solid var(--line,#e3e6ee)}.vrec td:first-child{white-space:nowrap;color:var(--muted,#5d6478)}
</style>
<p class="crumbs">Pagina privata · non compare su Google · si aggiorna da sola ogni 2 minuti (<a href="">ricarica ora</a>)</p>
<h1>Visite al sito</h1><script>try{localStorage.setItem("rc-noc","1")}catch(e){}setTimeout(()=>{if(document.visibilityState==="visible")location.reload()},120000)</script>
<p class="sub"><span class="vlive">${live ? `${live} ${live === 1 ? "pagina aperta" : "pagine aperte"} negli ultimi 5 minuti` : "Nessuno sul sito negli ultimi 5 minuti"}</span></p>
${recap}
<div class="vtabs">${tabs}<a href="?formato=csv">⬇ Scarica (Excel)</a></div>
<dl class="vk">
<div><dt>Persone oggi</dt><dd>${it(g(today, "tot:visitatori"))}</dd>${delta(g(today, "tot:visitatori"), g(yest, "tot:visitatori"))}</div>
<div><dt>Pagine viste oggi</dt><dd>${it(g(today, "tot:pagine"))}</dd>${delta(g(today, "tot:pagine"), g(yest, "tot:pagine"))}</div>
<div><dt>Persone · ${span === 1 ? "oggi" : span + " giorni"}</dt><dd>${it(tot("tot:visitatori"))}</dd><small>somma delle persone di ogni giorno</small></div>
<div><dt>Pagine per persona</dt><dd>${(tot("tot:pagine") / Math.max(1, tot("tot:visitatori"))).toLocaleString("it-IT", { maximumFractionDigits: 1 })}</dd></div>
<div><dt>Dall'Italia</dt><dd>${Math.round((sum("country").find(x => x[0] === "IT")?.[1] || 0) / Math.max(1, tot("tot:visitatori")) * 100)}%</dd></div>
<div><dt>Googlebot · ${span === 1 ? "oggi" : span + " g"}</dt><dd>${it(tot("bot:Googlebot"))}</dd><small>pagine lette da Google</small></div>
</dl>
<section class="vbox" style="margin-top:12px"><h2>Persone al giorno · ultimi 30 giorni</h2>${chart}</section>
<section class="vbox" style="margin-top:12px"><h2>Pagine lette dai robot al giorno · <span class="lg se">motori di ricerca</span> <span class="lg ai">assistenti IA</span></h2>${bchart}</section>
<div class="vgrid" style="margin-top:12px">
<section class="vbox"><h2>Oggi ora per ora (pagine viste)</h2>${hchart}</section>
<section class="vbox vwide"><h2>Ultime visite</h2>${recent.length ? `<table class="vrec">${recent.slice(0, 15).map(r => `<tr><td>${ago(r.t)}</td><td>${esc(r.path)}</td><td>${esc(r.src || "")}</td><td>${esc(r.city || country(r.country))} · ${esc(r.dev)}</td></tr>`).join("")}</table>` : `<p class="note">Ancora nessuna visita registrata col nuovo conteggio.</p>`}</section>
${bars("Da dove arrivano", sum("ref"))}
${bars("Sezioni più viste", sum("page"))}
${bars("Pagine più viste", sum("path"), 15)}
${bars("Paesi", sum("country"), 10, country)}
${bars("Città italiane", sum("city"), 10)}
${bars("Dispositivi", sum("dev"), 4)}
${bars("Robot dei motori e delle IA (pagine lette)", bots.map(b => [b, tot("bot:" + b)]).filter(x => x[1]).sort((a, b) => b[1] - a[1]), 12)}
${bars("Cosa leggono i robot", sum("botpage"), 8)}
${bars("Robot non dichiarati scartati (rete di provenienza)", sum("auto"), 8)}
</div>
<p class="note">Come si conta: una persona è un browser vero che apre la pagina e la tiene visibile almeno un secondo; ogni persona si conta una volta al giorno.
Sono esclusi i robot (anche quelli che si fingono browser), i browser automatici e le connessioni da data center. Richieste totali di pagine, robot compresi:
${it(tot("req:pagine"))} nel periodo. ${since ? `Nuovo conteggio attivo dal ${new Date(since).toLocaleDateString("it-IT", { timeZone: "Europe/Rome" })}: i numeri «persone» precedenti erano gonfiati dai robot e sono stati azzerati.` : ""}
Le tue visite non si contano: aprendo questa pagina il tuo browser viene escluso (vale per ogni telefono o computer da cui la apri).
Per ricerche, posizioni e clic su Google: <a href="https://search.google.com/search-console" rel="noopener">Google Search Console</a> · Bing: <a href="https://www.bing.com/webmasters" rel="noopener">Bing Webmaster Tools</a>.</p>`;
  return new Response(page({ title: "Visite al sito | Radar Certificati", desc: "Pagina privata", body, noindex: true }), { headers: H });
}

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(clockTick(env, new Date(event.scheduledTime))); },
  async fetch(request, env, ctx) {
    const u = new URL(request.url);
    if (u.pathname === "/api/v" && request.method === "POST") {
      if (u.hostname.endsWith(".workers.dev")) return new Response(null, { status: 204 });
      return countBeacon(request, env).catch(() => new Response(null, { status: 204 }));
    }
    let r = await handle(request, env, ctx);
    try {
      if (request.method === "GET" && r.status === 200 && (r.headers.get("content-type") || "").includes("text/html")
          && !u.hostname.endsWith(".workers.dev") && u.pathname !== VISITE_PATH) {
        ctx.waitUntil(countRequest(request, env, u).catch(() => {}));
        r = new HTMLRewriter().on("body", { element(e) { e.append(BEACON, { html: true }); } }).transform(r);
      }
    } catch (e) { /* il contatore non deve mai bloccare il sito */ }
    return r;
  },
};

async function handle(request, env, ctx) {
    const u = new URL(request.url);
    if (u.pathname === VISITE_PATH) return visitePage(env, u);
    // Un solo indirizzo per i motori di ricerca: www rimanda al dominio principale (prima erano due copie dello stesso sito).
    if (u.hostname === "www.radarcertificati.com") return Response.redirect(SITE + u.pathname.replace(/\/index\.html$/, "/").replace(/\.html$/, "") + u.search, 301);
    // una sola copia del sito: http → https (definitivo)
    if (u.protocol === "http:" && u.hostname === "radarcertificati.com") return Response.redirect(SITE + u.pathname + u.search, 301);
    if (u.pathname === "/api/orologio") {  // diagnosi dell'orologio: la chiave c'è e GitHub la accetta? (non avvia nulla)
      let gh = null;
      if (env.GH_TOKEN) gh = (await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/scrape.yml`, { headers: {
        authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "radar-cron" } })).status;
      return new Response(JSON.stringify({ chiave: !!env.GH_TOKEN, github: gh }), { headers: {
        "content-type": "application/json", "cache-control": "no-store", "x-robots-tag": "noindex" } });
    }
    const l = u.pathname.match(/^\/api\/live\/([A-Z0-9]{12})$/);
    if (l) return ISIN_RE.test(l[1]) && LIVE_URL[u.searchParams.get("m")] ? live(l[1], u.searchParams.get("m"), ctx)
      : new Response('{"ok":false}', { status: 400, headers: { "content-type": "application/json" } });
    const m = u.pathname.match(/^\/certificato\/([A-Za-z0-9]{12})(?:\.html)?\/?$/);
    if (!m) {
      // pagine e file del sito (il worker passa per primo sulle pagine: vedi run_worker_first in wrangler.jsonc)
      if (request.method !== "GET" && request.method !== "HEAD") return notFound(null);
      const moved = MOVED[u.pathname.replace(/\.html$/, "")];  // raccolte unite o rinominate: niente 404 per chi arriva da Google
      if (moved) return Response.redirect(SITE + moved, 301);
      const r = await env.ASSETS.fetch(request);
      if (r.status === 404) return notFound(null);
      // forme alternative (/pagina.html, /cartella senza barra, /index.html): rimando definitivo, non temporaneo
      if (r.status === 307 || r.status === 308) {
        const loc = r.headers.get("location");
        if (loc) return Response.redirect(new URL(loc, SITE).href.replace(/^https?:\/\/[^/]+/, u.hostname.endsWith(".workers.dev") ? u.origin : SITE), 301);
      }
      const dev = u.hostname.endsWith(".workers.dev"), sw = u.pathname === "/sw.js";
      if (!dev && !sw) return r;
      const h = new Headers(r.headers);
      if (dev) h.set("x-robots-tag", "noindex");  // l'indirizzo tecnico serve al robot, non deve finire su Google
      if (sw) h.set("cache-control", "no-cache");
      return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h });
    }
    const isin = m[1].toUpperCase();
    if (m[1] !== isin || u.pathname.endsWith("/") || u.pathname.endsWith(".html")) return Response.redirect(`${u.origin}/certificato/${isin}`, 301);
    if (!ISIN_RE.test(isin)) return notFound(isin);
    const [g, hubs] = await Promise.all([asset(env, `/api/v1/isin/${bucket(isin)}.json`), asset(env, "/certificati/hubs.json").catch(() => null)]);
    const e = g?.certificates?.[isin];
    if (!e) {
      // non più quotato: si mostra l'ultimo stato noto (archivio del robot) invece di una pagina inesistente
      const a = (await asset(env, `/data/archivio/${bucket(isin)}.json`).catch(() => null))?.certificates?.[isin];
      if (!a) return notFound(isin);
      return new Response(archivedPage(isin, a.certificate, a.lastSeen, hubs), {
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=3600" } });
    }
    const ce = e.certificate, lm = Date.parse(lastMod(ce) || "");
    const ims = Date.parse(request.headers.get("if-modified-since") || "");
    // la pagina non è cambiata dall'ultima visita del motore di ricerca: 304 senza corpo (date al secondo, come nell'intestazione)
    if (lm && ims && ims >= Math.floor(lm / 1000) * 1000) return new Response(null, { status: 304, headers: {
      "cache-control": "public, max-age=0, s-maxage=1800, must-revalidate", "last-modified": new Date(lm).toUTCString() } });
    return new Response(certPage(isin, e.certificate, e.history, hubs, e.similar), {
      headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=0, s-maxage=1800, must-revalidate",
        ...(lm ? { "last-modified": new Date(lm).toUTCString() } : {}) },
    });
}
