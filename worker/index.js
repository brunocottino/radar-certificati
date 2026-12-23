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
${noindex ? '<meta name="robots" content="noindex">' : `<link rel="canonical" href="${canonical}">`}
<meta property="og:type" content="website"><meta property="og:site_name" content="Radar Certificati"><meta property="og:locale" content="it_IT">
<meta property="og:title" content="${esc(title)}"><meta property="og:description" content="${esc(desc)}"><meta property="og:url" content="${canonical || SITE}">
<meta property="og:image" content="${SITE}/og.png?v=1"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/icon.svg?v=10" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=10"><link rel="preload" href="/fonts/geist-400-800-latin.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/seo.css?v=4">
${ld ? `<script type="application/ld+json">${JSON.stringify(ld).replace(/</g, "\\u003c")}</script>` : ""}
</head><body>
<header class="top"><div><a class="brand" href="/"><img src="/icon-64.png" alt="" width="32" height="32">Radar Certificati</a>
<nav><a href="/">Cerca nel radar</a><a href="/certificati/">Raccolte</a><a href="/statistiche/">Statistiche</a><a href="/guida-certificati">Guida</a></nav></div></header>
<main>${body}</main>
<footer class="foot"><div><p>Radar Certificati è uno screener gratuito e indipendente dei certificati d'investimento quotati in Italia (SeDeX, Cert-X/EuroTLX), aggiornato ogni giorno di borsa alle 09:35 e alle 16:15.</p>
<p><b>Avvertenze.</b> Il sito ha solo scopo informativo: non offre consulenza, non fa raccomandazioni d'investimento e non sollecita l'acquisto o la vendita di strumenti finanziari. I dati sono indicativi, raccolti da fonti pubbliche, e possono essere incompleti, in ritardo o errati; le probabilità sono stime statistiche, non previsioni. I certificati sono strumenti complessi che possono far perdere tutto il capitale investito: fanno fede solo KID, prospetto e quotazioni ufficiali. Il sito non è collegato agli emittenti e non riceve compensi da loro.</p>
<p><a href="/note-legali">Note legali e avvertenze</a> · <a href="/metodologia">Metodologia e fonti</a> · <a href="/guida-certificati">Guida ai certificati</a> · <a href="/certificati/">Tutte le raccolte</a> · <a href="/">Cerca nel radar</a></p></div></footer>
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

function certPage(isin, c, hist, hubs, sim) {
  const unds = c.underlyings || [];
  const undTxt = unds.length > 3 ? unds.slice(0, 3).join(", ") + ` e altri ${unds.length - 3}` : unds.join(", ") || "sottostanti non indicati";
  const type = c.type || c.category || "Certificato";
  const freq = FREQ[c.freq];
  const price = c.bid && c.ask ? `${num(c.bid)} / ${num(c.ask)}${c.currency && c.currency !== "EUR" ? " " + c.currency : ""}` : null;
  const prob = c.probBarrierHold != null ? Math.round(c.probBarrierHold * 100) : null;
  const iss = hubs?.issuers?.[c.issuer], cat = hubs?.families?.filter(f => new RegExp(f[2], "i").test(`${c.type || ""} ${c.callable || ""} ${c.typeMarket || ""}`)) || [];
  const tick = new Map((c.underlyingsRisk || []).map(u => [u.name, u.ticker]));

  // descrizione in parole: è quella che leggono motori e assistenti
  const s = [];
  s.push(`Il certificato <b>${esc(isin)}</b> è un <b>${esc(type)}</b> emesso da ${esc(c.issuer || "emittente non indicato")}${c.platform && c.platform !== c.issuer ? ` (piattaforma ${esc(c.platform)})` : ""}${c.market ? `, quotato su ${esc(c.market)}` : ""}, con sottostante ${unds.length > 1 ? "i titoli" : ""} ${esc(undTxt)}.`);
  if (c.couponPa) s.push(`Prevede una cedola${c.triggerPct ? " condizionata" : ""} del <b>${pct(c.couponPa)} annuo</b>${freq ? `, pagata con frequenza ${freq}` : ""}${c.triggerPct ? `, se ${unds.length > 1 ? "tutti i sottostanti sono" : "il sottostante è"} sopra il ${pct(c.triggerPct, 1)} dello strike` : ""}${c.memory ? ", con effetto memoria (le cedole non pagate vengono recuperate)" : ""}.`);
  if (c.barrierPct) s.push(`La barriera capitale è al <b>${pct(c.barrierPct, 1)}</b> dello strike${c.barrierType ? ` (osservazione ${c.barrierType === "continua" ? "continua" : "solo a scadenza"})` : ""}${c.distBarrier != null ? `; il sottostante peggiore${c.worstName ? `, ${esc(c.worstName)},` : ""} ${c.distBarrier >= 0 ? `può scendere ancora del ${pct(c.distBarrier, 1)} prima di toccarla` : `è <b class="bad">sotto la barriera</b> (${pct(c.distBarrier, 1)})`}` : ""}.`);
  if (c.autocallPct || c.callable) s.push(`Rimborso anticipato: ${esc(c.callable || "previsto")}${c.autocallPct ? ` se i sottostanti sono sopra il ${pct(c.autocallPct, 1)} dello strike` : ""}${c.nextCallDate ? `, prossima data ${day(c.nextCallDate)}` : ""}.`);
  if (c.maturity) s.push(c.maturity >= "2090" ? "È un certificato <b>open end</b>, senza scadenza." : `Scadenza il <b>${day(c.maturity)}</b>.`);
  if (price) s.push(`Ultimo prezzo denaro/lettera: ${price}${c.nominal ? ` su nominale ${num(c.nominal)}` : ""}${c.priceAt ? ` (${day(c.priceAt)})` : ""}.`);
  if (prob != null) s.push(`Probabilità stimata che la barriera tenga fino a scadenza: <b>${prob}%</b> (simulazione statistica sulla volatilità storica, non una previsione).`);

  const kv = [["ISIN", isin], ["Emittente", c.issuer], ["Tipologia", type], ["Mercato", c.market], ["Cedola annua", pct(c.couponPa)],
    ["Frequenza cedola", freq], ["Effetto memoria", c.memory == null ? null : c.memory ? "Sì" : "No"], ["Trigger cedola", pct(c.triggerPct, 1)],
    ["Barriera capitale", pct(c.barrierPct, 1)], ["Tipo barriera", c.barrierType], ["Distanza dalla barriera", pct(c.distBarrier, 1)],
    ["Livello autocall", pct(c.autocallPct, 1)], ["Prossima cedola", day(c.nextCouponDate)], ["Prossimo richiamo", day(c.nextCallDate)],
    ["Scadenza", day(c.maturity)], ["Denaro / lettera", price], ["Nominale", num(c.nominal)], ["Prob. tenuta barriera", prob != null ? prob + "%" : null],
    ["Settore", c.sector]].filter(r => r[1] != null && r[1] !== "");

  const det = new Map((c.underlyingsDetail || []).map(u => [u.name, u]));
  const risk = new Map((c.underlyingsRisk || []).map(u => [u.name, u]));
  const undRows = unds.map(n => {
    const d = det.get(n) || {}, r = risk.get(n) || {}, t = tick.get(n), hub = t && hubs?.tickers?.[t];
    return `<tr><td>${hub ? `<a href="/certificati/${hub}">${esc(n)}</a>` : esc(n)}</td><td class="r">${num(d.strike, 4) ?? "–"}</td><td class="r">${pct(d.dist ?? r.dist, 1) ?? "–"}</td><td class="r">${r.vol1y != null ? pct(r.vol1y * 100, 0) : "–"}</td></tr>`;
  }).join("");

  const links = [];
  if (iss) links.push(`<a href="/certificati/${iss}">Tutti i certificati ${esc(c.issuer)}</a>`);
  for (const f of cat) links.push(`<a href="/certificati/${f[1]}">Certificati ${esc(f[0])}</a>`);
  for (const n of unds) { const h = hubs?.tickers?.[tick.get(n)]; if (h) links.push(`<a href="/certificati/${h}">Certificati su ${esc(n)}</a>`); }
  if (c.sector && hubs?.sectors?.[c.sector]) links.push(`<a href="/certificati/${hubs.sectors[c.sector]}">Settore ${esc(c.sector)}</a>`);
  links.push(`<a href="/statistiche/">Statistiche del mercato dei certificati</a>`);

  const nums = [c.couponPa && `cedola ${pct(c.couponPa)}`, c.barrierPct && `barriera ${pct(c.barrierPct, 0)}`].filter(Boolean).join(", ");
  const title = `${isin}: ${type} su ${undTxt}${nums ? ` · ${nums}` : ""} | Radar Certificati`;
  // domande in chiaro sotto la scheda: sono quelle che si scrivono cercando un ISIN
  const qa = [];
  if (c.couponPa) qa.push([`Quanto rende il certificato ${isin}?`, `Prevede una cedola${c.triggerPct ? " condizionata" : ""} del ${pct(c.couponPa)} annuo${freq ? ` con pagamento ${freq}` : ""}${c.memory ? " ed effetto memoria" : ""}. ${c.triggerPct ? "La cedola è pagata solo se alla data di osservazione i sottostanti sono sopra il livello trigger: non è garantita." : "Il rendimento effettivo dipende dal prezzo di acquisto e dal rimborso a scadenza."}`]);
  if (c.barrierPct) qa.push([`Dov'è la barriera del certificato ${isin}?`, `La barriera capitale è al ${pct(c.barrierPct, 1)} del valore iniziale${c.distBarrier != null ? (c.distBarrier >= 0 ? `; oggi il sottostante peggiore è sopra la barriera del ${pct(c.distBarrier, 1)}` : `; oggi il sottostante peggiore è sotto la barriera del ${pct(-c.distBarrier, 1)}`) : ""}. Se a scadenza il peggiore è sotto la barriera, il rimborso segue la sua perdita.`]);
  if (c.maturity) qa.push([`Quando scade il certificato ${isin}?`, `${c.maturity >= "2090" ? "Non ha una scadenza (open end)" : `Scade il ${day(c.maturity)}`}${c.callable || c.autocallPct ? `, ma può essere rimborsato in anticipo${c.nextCallDate ? ` (prossima data ${day(c.nextCallDate)})` : ""}` : ""}.`]);
  if (c.issuer) qa.push([`Chi emette il certificato ${isin}?`, `È emesso da ${c.issuer}${c.market ? ` ed è quotato su ${c.market}` : ""}. Chi lo compra è esposto anche al rischio che l'emittente non sia in grado di pagare.`]);
  const desc = [`${type} di ${c.issuer || "emittente n.d."} su ${undTxt}`, c.couponPa && `cedola ${pct(c.couponPa)} annua`,
    c.barrierPct && `barriera ${pct(c.barrierPct, 1)}`, c.distBarrier != null && `distanza ${pct(c.distBarrier, 1)}`,
    c.maturity && `scadenza ${day(c.maturity)}`].filter(Boolean).join(", ") + ". Prezzo, probabilità di tenuta della barriera e storico.";
  const url = `${SITE}/certificato/${isin}`;
  const ld = [{
    "@context": "https://schema.org", "@type": "FinancialProduct", name: `${type} ${isin}`, identifier: isin, url,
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
<div class="btns"><a class="btn primary" href="/#isin=${isin}&q=${isin}">Apri nel radar: grafici, rendimento, confronto</a>${c.url ? `<a class="btn" href="${esc(c.url)}" rel="nofollow noopener" target="_blank">Scheda dell'emittente</a>` : ""}
<a class="btn" href="https://www.borsaitaliana.it/borsa/cw-e-certificates/scheda/${isin}-SEDX.html?lang=it" rel="nofollow noopener" target="_blank">Borsa Italiana</a></div>
<h2>Dati principali</h2><div class="card"><dl class="kv">${kv.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></div>
${unds.length ? `<h2>Sottostanti</h2><div class="tw"><table><thead><tr><th>Sottostante</th><th class="r">Strike</th><th class="r">Distanza barriera</th><th class="r">Volatilità 1 anno</th></tr></thead><tbody>${undRows}</tbody></table></div>` : ""}
${spark(hist)}
${qa.length ? `<h2>Domande frequenti su ${esc(isin)}</h2>${qa.map(([q, a]) => `<details open><summary>${esc(q)}</summary><p>${esc(a)}</p></details>`).join("")}` : ""}
${sim?.length ? `<h2>Altri certificati sugli stessi sottostanti</h2><div class="tw"><table><thead><tr><th>ISIN</th><th>Tipologia</th><th class="r">Cedola annua</th><th class="r">Barriera</th><th class="r">Scadenza</th></tr></thead><tbody>${sim.map(([i, t, e, cp, b, m]) => `<tr><td><a href="/certificato/${esc(i)}">${esc(i)}</a> <span class="note">${esc(e)}</span></td><td>${esc(t)}</td><td class="r">${cp ? pct(cp) : "–"}</td><td class="r">${b ? pct(b, 0) : "–"}</td><td class="r">${esc(day(m) || "–")}</td></tr>`).join("")}</tbody></table></div><p class="note">Prima quelli con gli stessi sottostanti, poi in ordine di scadenza: non è una classifica né un suggerimento.</p>` : ""}
${links.length ? `<h2>Raccolte collegate</h2><ul class="tags">${links.map(l => `<li>${l}</li>`).join("")}</ul>` : ""}
<p class="note">Fonte: ${esc(!c.source ? "fonti pubbliche" : /^[a-z0-9_]+$/.test(c.source) ? `sito dell'emittente ${c.issuer || ""}`.trim() : c.source)}${c.priceSource ? `; prezzi: ${esc(c.priceSource)}` : ""}. Le informazioni possono essere incomplete o non aggiornate: verificare sempre KID e term sheet.</p>
<p class="warn"><b>Non è una raccomandazione.</b> Questa scheda descrive il certificato con dati pubblici e calcoli automatici; non dice se è adatto a chi legge. I certificati sono strumenti complessi: si può perdere anche tutto il capitale investito. <a href="/note-legali">Avvertenze complete</a> · <a href="/metodologia">Come sono calcolati i dati</a> · <a href="/guida-certificati">Guida ai certificati</a></p>`;
  return page({ title, desc, canonical: url, body, ld });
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
   Conta le pagine viste dalle persone, i visitatori unici del giorno (impronta anonima: hash di IP + browser + giorno, mai salvati in chiaro),
   da dove arrivano (Google, Bing, ChatGPT…), paese, telefono o computer, e a parte i passaggi dei robot dei motori e delle IA.
   Niente cookie. La pagina con i numeri è /visite-2onz6a5vtf (noindex): solo per il proprietario. */
import { DurableObject } from "cloudflare:workers";
const VISITE_PATH = "/visite-2onz6a5vtf";
const BOT_NAMES = [["Googlebot", /googlebot|google-inspectiontool|googleother/i], ["Bingbot", /bingbot|bingpreview/i],
  ["ChatGPT", /gptbot|chatgpt-user|oai-searchbot/i], ["Claude", /claudebot|claude-user|claude-searchbot/i], ["Perplexity", /perplexity/i],
  ["Applebot", /applebot/i], ["DuckDuckGo", /duckduckbot|duckassist/i], ["Yandex", /yandex/i], ["Meta", /meta-external|facebookexternalhit/i]];
const IS_BOT = /bot|crawl|spider|slurp|preview|lighthouse|headless|curl|wget|python|httpclient|axios|node-fetch|go-http|java\/|scrapy|monitor|uptime|check|facebookexternalhit|whatsapp|telegram/i;
const romeDay = (d = new Date()) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Rome" }).format(d);
function refSource(ref, host) {
  if (!ref) return "Diretto (link salvato, app, email)";
  let h; try { h = new URL(ref).hostname.replace(/^www\./, ""); } catch { return "Altro"; }
  if (h === host || h.endsWith("radarcertificati.com") || h.endsWith(".workers.dev")) return null;  // navigazione interna: non è una fonte
  if (/(^|\.)google\./.test(h)) return "Google"; if (/bing\.com$/.test(h)) return "Bing"; if (/chatgpt\.com$|openai\.com$/.test(h)) return "ChatGPT";
  if (/perplexity\.ai$/.test(h)) return "Perplexity"; if (/claude\.ai$/.test(h)) return "Claude"; if (/duckduckgo\.com$/.test(h)) return "DuckDuckGo";
  if (/facebook\.com$|fb\.me$|instagram\.com$/.test(h)) return "Facebook / Instagram"; if (/linkedin\.com$|lnkd\.in$/.test(h)) return "LinkedIn";
  if (/t\.co$|twitter\.com$|x\.com$/.test(h)) return "X (Twitter)"; if (/whatsapp|wa\.me/.test(h)) return "WhatsApp"; if (/yahoo\./.test(h)) return "Yahoo";
  return h;
}
const pageGroup = p => p === "/" || p === "/index.html" ? "Radar (home)" : p.startsWith("/certificato/") ? "Schede certificato"
  : p.startsWith("/statistiche") ? "Statistiche" : p.startsWith("/certificati/") ? (p === "/certificati/" ? "Indice raccolte" : "Raccolte")
  : p.replace(/\.html$/, "");
async function sha(t) { const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)); return [...new Uint8Array(b)].slice(0, 10).map(x => x.toString(16).padStart(2, "0")).join(""); }
async function countVisit(request, env, u) {
  if (!env.VISITE) return;
  const ua = request.headers.get("user-agent") || "", day = romeDay();
  const stub = env.VISITE.get(env.VISITE.idFromName("sito"));
  const bot = BOT_NAMES.find(([, r]) => r.test(ua));
  if (bot || IS_BOT.test(ua) || !ua) {
    if (bot) await stub.add(day, [["bot", bot[0]], ["botpage", pageGroup(u.pathname)]], null);
    return;
  }
  const items = [["tot", "pagine"], ["page", pageGroup(u.pathname)], ["path", u.pathname.slice(0, 120)],
    ["country", request.cf?.country || "?"], ["dev", /mobile|android|iphone|ipad/i.test(ua) ? "Telefono / tablet" : "Computer"]];
  const src = refSource(request.headers.get("referer"), u.hostname);
  if (src) items.push(["ref", src]);
  const h = await sha(`${request.headers.get("cf-connecting-ip") || ""}|${ua}|${day}|radar`);
  await stub.add(day, items, h);
}
export class Visite extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS hits(day TEXT, kind TEXT, key TEXT, n INTEGER, PRIMARY KEY(day, kind, key))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS uv(day TEXT, h TEXT, PRIMARY KEY(day, h))");
  }
  add(day, items, h) {
    if (Math.random() < 0.02) this.sql.exec("DELETE FROM uv WHERE day < ?", day);  // pulizia delle impronte dei giorni passati
    for (const [k, v] of items) this.sql.exec("INSERT INTO hits VALUES(?,?,?,1) ON CONFLICT(day,kind,key) DO UPDATE SET n=n+1", day, k, v);
    // visitatore nuovo del giorno: l'impronta non c'era ancora
    if (h && this.sql.exec("INSERT OR IGNORE INTO uv VALUES(?,?)", day, h).rowsWritten)
      this.sql.exec("INSERT INTO hits VALUES(?,?,?,1) ON CONFLICT(day,kind,key) DO UPDATE SET n=n+1", day, "tot", "visitatori");
  }
  report(from) {
    const rows = this.sql.exec("SELECT day, kind, key, n FROM hits WHERE day >= ? ORDER BY day", from).toArray();
    this.sql.exec("DELETE FROM uv WHERE day < ?", romeDay());  // le impronte servono solo per il giorno: dal giorno dopo si cancellano
    return rows;
  }
}
async function visitePage(env) {
  const H = { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex, nofollow" };
  if (!env.VISITE) return new Response("Contatore non attivo", { status: 503, headers: H });
  const today = romeDay(), from = romeDay(new Date(Date.now() - 90 * 864e5)), from30 = romeDay(new Date(Date.now() - 30 * 864e5));
  const rows = await env.VISITE.get(env.VISITE.idFromName("sito")).report(from);
  const days = {}, sum = (kind, since) => { const o = {}; for (const r of rows) if (r.kind === kind && r.day >= since) o[r.key] = (o[r.key] || 0) + r.n; return Object.entries(o).sort((a, b) => b[1] - a[1]); };
  for (const r of rows) if (r.kind === "tot") (days[r.day] ||= { pagine: 0, visitatori: 0 })[r.key] = r.n;
  const botDay = {}; for (const r of rows) if (r.kind === "bot") (botDay[r.day] ||= {})[r.key] = r.n;
  const t = days[today] || { pagine: 0, visitatori: 0 }, tot = k => Object.entries(days).filter(([d]) => d >= from30).reduce((a, [, v]) => a + (v[k] || 0), 0);
  const it = n => (n || 0).toLocaleString("it-IT");
  const tbl = (title, list, k = 15, col = "Visite") => `<h2>${title}</h2>` + (list.length ? `<div class="tw"><table><thead><tr><th></th><th class="r">${col}</th></tr></thead><tbody>${list.slice(0, k).map(([a, b]) => `<tr><td>${esc(a)}</td><td class="r">${it(b)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="note">Ancora nessun dato.</p>`);
  const dl = Object.keys(days).sort().reverse().slice(0, 30), mx = Math.max(1, ...dl.map(d => days[d].visitatori || 0));
  const bots = BOT_NAMES.map(b => b[0]).filter(b => Object.values(botDay).some(v => v[b]));
  const body = `<p class="crumbs">Pagina privata · non compare su Google</p><h1>Visite al sito</h1>
<p class="sub">Aggiornata a ogni apertura · giorni secondo l'ora di Roma · conteggio senza cookie, persone (i robot sono a parte)</p>
<div class="card"><dl class="kv"><div><dt>Visitatori oggi</dt><dd>${it(t.visitatori)}</dd></div><div><dt>Pagine viste oggi</dt><dd>${it(t.pagine)}</dd></div>
<div><dt>Visitatori ultimi 30 giorni</dt><dd>${it(tot("visitatori"))}</dd></div><div><dt>Pagine viste ultimi 30 giorni</dt><dd>${it(tot("pagine"))}</dd></div>
<div><dt>Passaggi di Googlebot (30 g)</dt><dd>${it(sum("bot", from30).find(x => x[0] === "Googlebot")?.[1])}</dd></div></dl></div>
<h2>Giorno per giorno</h2><div class="tw"><table class="st"><thead><tr><th>Giorno</th><th>Visitatori</th><th class="r">Pagine viste</th>${bots.map(b => `<th class="r">${b}</th>`).join("")}</tr></thead><tbody>
${dl.map(d => `<tr><td>${d.slice(8)}/${d.slice(5, 7)}</td><td class="bw"><span class="bar" style="width:${Math.max(2, Math.round((days[d].visitatori || 0) / mx * 100))}%"></span><b>${it(days[d].visitatori)}</b></td><td class="r">${it(days[d].pagine)}</td>${bots.map(b => `<td class="r">${it(botDay[d]?.[b])}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="3">Ancora nessun dato: il conteggio parte da oggi.</td></tr>`}
</tbody></table></div><p class="note">Le colonne a destra sono i passaggi dei robot di motori e IA: se Googlebot passa, Google sta leggendo il sito.</p>
${tbl("Da dove arrivano (30 giorni)", sum("ref", from30))}${tbl("Sezioni più viste (30 giorni)", sum("page", from30))}${tbl("Pagine più viste (30 giorni)", sum("path", from30), 25)}
${tbl("Paesi (30 giorni)", sum("country", from30).map(([c, n]) => { try { return [new Intl.DisplayNames(["it"], { type: "region" }).of(c) || c, n]; } catch { return [c, n]; } }), 10)}${tbl("Dispositivi (30 giorni)", sum("dev", from30), 5)}${tbl("Cosa leggono i robot (30 giorni)", sum("botpage", from30), 10, "Passaggi")}
<p class="note">Per i numeri ufficiali di Google (ricerche, posizioni, clic) serve Google Search Console. Cloudflare mostra altre statistiche nel pannello: Analytics &amp; Logs → Web Analytics.</p>`;
  return new Response(page({ title: "Visite al sito | Radar Certificati", desc: "Pagina privata", body, noindex: true }), { headers: H });
}

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(clockTick(env, new Date(event.scheduledTime))); },
  async fetch(request, env, ctx) {
    const r = await handle(request, env, ctx);
    try {
      const u = new URL(request.url);
      if (request.method === "GET" && r.status === 200 && (r.headers.get("content-type") || "").includes("text/html")
          && !u.hostname.endsWith(".workers.dev") && u.pathname !== VISITE_PATH)
        ctx.waitUntil(countVisit(request, env, u).catch(() => {}));
    } catch (e) { /* il contatore non deve mai bloccare il sito */ }
    return r;
  },
};

async function handle(request, env, ctx) {
    const u = new URL(request.url);
    if (u.pathname === VISITE_PATH) return visitePage(env);
    // Un solo indirizzo per i motori di ricerca: www rimanda al dominio principale (prima erano due copie dello stesso sito).
    if (u.hostname === "www.radarcertificati.com") return Response.redirect(SITE + u.pathname + u.search, 301);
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
    const m = u.pathname.match(/^\/certificato\/([A-Za-z0-9]{12})\/?$/);
    if (!m) {
      // pagine e file del sito (il worker passa per primo sulle pagine: vedi run_worker_first in wrangler.jsonc)
      if (request.method !== "GET" && request.method !== "HEAD") return notFound(null);
      const moved = MOVED[u.pathname.replace(/\.html$/, "")];  // raccolte unite o rinominate: niente 404 per chi arriva da Google
      if (moved) return Response.redirect(SITE + moved, 301);
      const r = await env.ASSETS.fetch(request);
      if (r.status === 404) return notFound(null);
      const dev = u.hostname.endsWith(".workers.dev"), sw = u.pathname === "/sw.js";
      if (!dev && !sw) return r;
      const h = new Headers(r.headers);
      if (dev) h.set("x-robots-tag", "noindex");  // l'indirizzo tecnico serve al robot, non deve finire su Google
      if (sw) h.set("cache-control", "no-cache");
      return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h });
    }
    const isin = m[1].toUpperCase();
    if (m[1] !== isin || u.pathname.endsWith("/")) return Response.redirect(`${u.origin}/certificato/${isin}`, 301);
    if (!ISIN_RE.test(isin)) return notFound(isin);
    const [g, hubs] = await Promise.all([asset(env, `/api/v1/isin/${bucket(isin)}.json`), asset(env, "/certificati/hubs.json").catch(() => null)]);
    const e = g?.certificates?.[isin];
    if (!e) return notFound(isin);
    return new Response(certPage(isin, e.certificate, e.history, hubs, e.similar), {
      headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=1800" },
    });
}
