"""Radar Certificati - pagine "Statistiche del mercato dei certificati" (docs/statistiche/), rigenerate da seo.py a ogni run.
Numeri calcolati sui certificati seguiti dal radar: rispondono alle domande "quanti", "chi", "quanto" che si fanno a Google e alle IA.
Lo storico dei numeri principali si accumula in docs/data/stats-history.json (un punto per giorno).
Nessuna parola da consiglio: sono conteggi e mediane, con l'avvertenza WARN su ogni pagina.
"""
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

import seo
from seo import SITE, TODAY, OGGI, MESE, WARN, esc, pct, page

OUT = seo.DOCS / "statistiche"
HIST = seo.DOCS / "data" / "stats-history.json"
LAST = {}
LEVA = "Leva"


def it(n, d=0):
    """Numero all'italiana: 1.234 / 5,6."""
    s = f"{n:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def share(a, b):
    return f"{it(a / b * 100, 1)}%" if b else "–"


def med(v, d=1):
    v = [x for x in v if x is not None]
    return pct(median(v), d) if v else "–"


def yrs(c):
    m = c.get("maturity") or ""
    if not m or m >= "2090":
        return None
    try:
        return (date.fromisoformat(m[:10]) - TODAY).days / 365.25
    except ValueError:
        return None


def bars(rows, head, note=""):
    """rows: (etichetta html, valore, [altre celle]) -> tabella con barra proporzionale al valore."""
    mx = max((r[1] for r in rows), default=0) or 1
    tr = "".join(f'<tr><td>{r[0]}</td><td class="bw"><span class="bar" style="width:{max(2, round(r[1] / mx * 100))}%"></span>'
                 f'<b>{it(r[1])}</b></td>' + "".join(f'<td class="r">{x}</td>' for x in r[2]) + "</tr>" for r in rows)
    R = ' class="r"'
    th = "".join(f'<th{R if i > 1 else ""}>{h}</th>' for i, h in enumerate(head))
    return f'<div class="tw"><table class="st"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>' + (f'<p class="note">{note}</p>' if note else "")


NAV = [("", "Panoramica"), ("emittenti", "Emittenti"), ("sottostanti", "Sottostanti"), ("settori", "Settori"), ("cedole", "Cedole"),
       ("barriere", "Barriere"), ("scadenze", "Scadenze"), ("emissioni", "Nuove emissioni")]


CUR = ' aria-current="page"'


def write(slug, h1, desc, lead, body, qs, extra_ld=None):
    url = f"{SITE}/statistiche/{slug}" if slug else f"{SITE}/statistiche/"
    nav = '<nav class="stnav" aria-label="Sezioni statistiche">' + "".join(
        f'<a href="/statistiche/{s}"{CUR if s == slug else ""}>{esc(n)}</a>' for s, n in NAV) + "</nav>"
    crumbs = '<p class="crumbs"><a href="/">Radar Certificati</a> › ' + (
        f'<a href="/statistiche/">Statistiche</a> › {esc(h1)}' if slug else "Statistiche") + "</p>"
    ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": h1, "url": url, "description": desc, "dateModified": TODAY.isoformat(),
           "inLanguage": "it", "isPartOf": {"@type": "WebSite", "name": "Radar Certificati", "url": SITE + "/"}},
          {"@context": "https://schema.org", "@type": "Dataset", "name": h1, "description": desc, "url": url, "dateModified": TODAY.isoformat(),
           "inLanguage": "it", "isAccessibleForFree": True, "license": SITE + "/note-legali",
           "creator": {"@type": "Organization", "name": "Radar Certificati", "url": SITE + "/"},
           "spatialCoverage": "Italia", "temporalCoverage": f"{TODAY.isoformat()}/{TODAY.isoformat()}",
           "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": SITE + "/data/stats-history.json"}]},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": seo.re.sub("<[^>]+>", "", a)}} for q, a in qs]},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
              {"@type": "ListItem", "position": 2, "name": "Statistiche", "item": SITE + "/statistiche/"}]
              + ([{"@type": "ListItem", "position": 3, "name": h1, "item": url}] if slug else [])}] + (extra_ld or [])
    html = (crumbs + f"<h1>{esc(h1)}</h1>" + f'<p class="sub">Dati al {OGGI} · aggiornati ogni giorno di borsa alle 09:35 e alle 16:15</p>' + nav
            + f'<p class="lead">{lead}</p>' + body
            + "<h2>Domande frequenti</h2>" + "".join(f"<details open><summary>{esc(q)}</summary><p>{a}</p></details>" for q, a in qs)
            + '<p class="note">Numeri calcolati sui certificati d\'investimento seguiti dal radar (SeDeX e Cert-X/EuroTLX), esclusi i prodotti a leva. '
              'Come sono raccolti e calcolati: <a href="/metodologia">metodologia</a>. Le cifre possono differire da quelle ufficiali di Borsa Italiana, Euronext o ACEPI.</p>'
            + WARN)
    title = f"{h1} ({MESE}) | Radar Certificati"
    f = OUT / (slug + ".html" if slug else "index.html")
    f.write_text(page(title, desc, url, html, ld))
    return url


def main(certs, first, groups, hubs):
    OUT.mkdir(parents=True, exist_ok=True)
    C = [c for c in certs if c.get("category") != LEVA]
    n = len(C)
    if not n:
        return []
    slug_iss = {h["name"].removeprefix("Certificati "): h["slug"] for h in groups["issuers"]}
    und_name = {h["slug"]: h["name"].removeprefix("Certificati su ") for h in groups["unds"]}
    sec_slug = hubs.get("sectors", {})
    link = lambda s, t: f'<a href="/certificati/{s}">{esc(t)}</a>' if s else esc(t)

    cp = [c["couponPa"] for c in C if c.get("couponPa")]
    okd = lambda c: c.get("distBarrier") is not None and (c.get("barrierPct") or 0) <= 100  # barriere sopra il 100% (reverse, knock-out): altra cosa
    dist = [c["distBarrier"] for c in C if okd(c)]
    under = sum(1 for d in dist if d < 0)
    mem = sum(1 for c in C if c.get("memory"))
    freq_c = Counter(c.get("freq") for c in C if c.get("couponPa"))
    iss = Counter(c.get("issuer") for c in C if c.get("issuer"))
    y = [v for v in (yrs(c) for c in C) if v is not None and v >= 0]
    cut30 = (TODAY - timedelta(days=30)).isoformat()
    starts = sorted(first.values())
    first_day = starts[0] if starts else TODAY.isoformat()
    new30 = [c for c in C if first.get(c["isin"], "") >= cut30 and first.get(c["isin"], "") > first_day]
    markets = Counter((c.get("market") or "non indicato") for c in C)
    by_und = defaultdict(dict)
    for c in C:
        for u in c.get("underlyingsRisk") or []:
            s = hubs.get("tickers", {}).get(u.get("ticker"))
            if s:
                by_und[s][c["isin"]] = c
    n_und = len({(u.get("ticker") or u.get("name")) for c in C for u in c.get("underlyingsRisk") or []}) or len(
        {u for c in C for u in c.get("underlyings") or []})
    top_iss = iss.most_common(1)[0] if iss else ("–", 0)
    top_und = sorted(by_und.items(), key=lambda x: -len(x[1]))[:1]

    # storico dei numeri principali (un punto per giorno, si accumula)
    try:
        hist = json.loads(HIST.read_text())
    except (OSError, ValueError):
        hist = []
    point = {"date": TODAY.isoformat(), "certificati": n, "emittenti": len(iss), "cedolaMediana": round(median(cp), 2) if cp else None,
             "sottoBarrieraPct": round(under / len(dist) * 100, 2) if dist else None, "distanzaMediana": round(median(dist), 2) if dist else None,
             "memoriaPct": round(mem / n * 100, 2), "mensiliPct": round(freq_c.get("1m", 0) / max(1, len(cp)) * 100, 2), "nuove30g": len(new30)}
    hist = [h for h in hist if h.get("date") != point["date"]] + [point]
    hist = sorted(hist, key=lambda h: h["date"])[-3650:]
    HIST.write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")))

    global LAST
    LAST = point
    pages = []
    # ---------- panoramica ----------
    kv = [("Certificati seguiti", it(n)), ("Emittenti", it(len(iss))), ("Sottostanti diversi", it(n_und)),
          ("Cedola annua mediana", med(cp)), ("Con effetto memoria", share(mem, n)), ("Cedola mensile", share(freq_c.get("1m", 0), len(cp))),
          ("Sotto la barriera oggi", share(under, len(dist))), ("Distanza mediana dalla barriera", med(dist)),
          ("Durata residua mediana", f"{it(median(y), 1)} anni" if y else "–"), ("Nuovi negli ultimi 30 giorni", it(len(new30)))]
    kvh = '<div class="card"><dl class="kv">' + "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in kv) + "</dl></div>"
    trend = ""
    if len(hist) >= 2:
        rows = hist[-30:][::-1]
        trend = ("<h2>Andamento</h2><div class=\"tw\"><table><thead><tr><th>Data</th><th class=\"r\">Certificati</th><th class=\"r\">Cedola mediana</th>"
                 "<th class=\"r\">Sotto barriera</th><th class=\"r\">Distanza mediana</th><th class=\"r\">Nuovi (30 g)</th></tr></thead><tbody>"
                 + "".join(f'<tr><td>{seo.day(h["date"])}</td><td class="r">{it(h["certificati"])}</td><td class="r">{pct(h.get("cedolaMediana"))}</td>'
                           f'<td class="r">{pct(h.get("sottoBarrieraPct"), 1)}</td><td class="r">{pct(h.get("distanzaMediana"), 1)}</td><td class="r">{it(h.get("nuove30g") or 0)}</td></tr>'
                           for h in rows) + '</tbody></table></div><p class="note">Un punto per giorno di aggiornamento. Storico completo in JSON: '
                 '<a href="/data/stats-history.json">stats-history.json</a>.</p>')
    cats = Counter(c.get("category") or "Altro" for c in C)
    body = (kvh + "<h2>Per tipologia</h2>" + bars([(esc(k), v, [share(v, n)]) for k, v in cats.most_common()], ["Categoria", "Certificati", "Quota"])
            + "<h2>Per mercato</h2>" + bars([(esc(k), v, [share(v, n)]) for k, v in markets.most_common(6)], ["Mercato", "Certificati", "Quota"])
            + "<h2>In dettaglio</h2><ul class=\"tags\">" + "".join(f'<li><a href="/statistiche/{s}">{esc(t)}</a></li>' for s, t in NAV[1:]) + "</ul>" + trend)
    qs = [("Quanti certificati d'investimento sono quotati in Italia?",
           f"Il radar segue oggi {it(n)} certificati d'investimento quotati in Italia sul SeDeX di Borsa Italiana e sul Cert-X/EuroTLX di Euronext, "
           f"emessi da {len(iss)} emittenti (esclusi i prodotti a leva come Turbo e Mini Future)."),
          ("Chi emette più certificati in Italia?", f"{esc(top_iss[0])}, con {it(top_iss[1])} certificati ({share(top_iss[1], n)} del totale). "
           + "Seguono " + ", ".join(f"{esc(k)} ({it(v)})" for k, v in iss.most_common(5)[1:]) + ". Elenco completo: <a href=\"/statistiche/emittenti\">emittenti</a>."),
          ("Qual è la cedola media dei certificati?", f"La cedola annua mediana è del {med(cp)} sui {it(len(cp))} certificati che pagano una cedola; "
           f"metà paga di più e metà di meno. Distribuzione completa: <a href=\"/statistiche/cedole\">cedole</a>."),
          ("Quanti certificati sono sotto la barriera?", f"Oggi {it(under)} certificati, il {share(under, len(dist))} di quelli con la distanza nota, hanno il sottostante "
           f"peggiore sotto la barriera capitale. Dettagli: <a href=\"/statistiche/barriere\">barriere</a>.")]
    if top_und:
        s, cs = top_und[0]
        qs.append(("Qual è il sottostante più usato nei certificati?", f"{esc(und_name.get(s, s))}, presente in {it(len(cs))} certificati. "
                   "Elenco completo: <a href=\"/statistiche/sottostanti\">sottostanti</a>."))
    pages.append(write("", "Statistiche del mercato dei certificati in Italia",
                       f"Quanti certificati sono quotati in Italia, chi li emette, cedola mediana, barriere, scadenze e nuove emissioni: {it(n)} certificati di {len(iss)} emittenti, dati al {OGGI}.",
                       f"Al {OGGI} in Italia sono quotati {it(n)} certificati d'investimento di {len(iss)} emittenti seguiti dal radar: la cedola annua mediana è "
                       f"{pct(point['cedolaMediana'])}, il {pct(point['sottoBarrieraPct'], 1)} ha il sottostante peggiore sotto la barriera e negli ultimi 30 giorni "
                       f"sono stati emessi {it(len(new30))} nuovi certificati (Radar Certificati, su dati SeDeX ed Euronext Cert-X). Sotto: chi li emette, "
                       "quanto pagano, quanto sono lontani dalla barriera e quando scadono.", body, qs))

    # ---------- emittenti ----------
    rows = []
    for k, v in iss.most_common():
        cs = [c for c in C if c.get("issuer") == k]
        rows.append((link(slug_iss.get(k), k), v, [share(v, n), med([c.get("couponPa") for c in cs]), med([c.get("barrierPct") for c in cs], 0),
                                                share(sum(1 for c in cs if c.get("memory")), v), it(sum(1 for c in new30 if c.get("issuer") == k))]))
    body = bars(rows, ["Emittente", "Certificati", "Quota", "Cedola mediana", "Barriera mediana", "Con memoria", "Nuovi 30 g"],
                "Cedola e barriera mediane sui certificati dell'emittente che le hanno; «Nuovi 30 g» = comparsi negli ultimi 30 giorni.")
    top3 = iss.most_common(3)
    qs = [("Quali sono i principali emittenti di certificati in Italia?", "Per numero di certificati quotati: " + ", ".join(
        f"{esc(k)} ({it(v)}, {share(v, n)})" for k, v in iss.most_common(8)) + "."),
          ("Quanto pesano i primi tre emittenti?", f"{', '.join(esc(k) for k, _ in top3)} insieme emettono {it(sum(v for _, v in top3))} certificati, "
           f"il {share(sum(v for _, v in top3), n)} del totale."),
          ("Chi ha emesso più certificati nell'ultimo mese?", ", ".join(f"{esc(k)} ({it(v)})" for k, v in Counter(c.get("issuer") for c in new30).most_common(5)) + "."
           if new30 else "Nessuna nuova emissione rilevata negli ultimi 30 giorni.")]
    pages.append(write("emittenti", "Emittenti di certificati in Italia: classifica",
                       f"I {len(iss)} emittenti di certificati quotati in Italia per numero di certificati, cedola e barriera mediane, nuove emissioni. Dati al {OGGI}.",
                       f"Quanti certificati ha quotati ogni emittente, con le loro cedole e barriere mediane. In testa {esc(top_iss[0])} con {it(top_iss[1])} certificati.",
                       body, qs))

    # ---------- sottostanti ----------
    ranked = sorted(by_und.items(), key=lambda x: -len(x[1]))[:60]
    rows = []
    for s, cs in ranked:
        L = list(cs.values())
        dd = [c["distBarrier"] for c in L if okd(c)]
        rows.append((link(s, und_name.get(s, s)), len(L), [med([c.get("couponPa") for c in L]), med(dd), share(sum(1 for d in dd if d < 0), len(dd))]))
    body = bars(rows, ["Sottostante", "Certificati", "Cedola mediana", "Distanza mediana", "Sotto barriera"],
                "Un certificato su più sottostanti (worst of) conta per ognuno. Distanza = quanto il sottostante peggiore è sopra la barriera.")
    singles = sum(1 for c in C if len(c.get("underlyings") or []) == 1)
    multi = sum(1 for c in C if len(c.get("underlyings") or []) > 1)
    qs = [("Quali sono i sottostanti più usati nei certificati?", "I più frequenti: " + ", ".join(
        f"{esc(und_name.get(s, s))} ({it(len(cs))})" for s, cs in ranked[:10]) + "."),
          ("Quanti certificati sono su un paniere di più titoli?", f"{it(multi)} certificati ({share(multi, n)}) sono su un paniere di più sottostanti, quasi sempre "
           f"«worst of»: conta il peggiore. {it(singles)} sono su un solo sottostante.")]
    pages.append(write("sottostanti", "Sottostanti più usati nei certificati",
                       f"I 60 sottostanti (azioni e indici) più presenti nei certificati quotati in Italia, con cedola mediana, distanza dalla barriera e quota sotto barriera. Dati al {OGGI}.",
                       "Su quali azioni e indici sono costruiti i certificati quotati in Italia, e come stanno oggi rispetto alle barriere.", body, qs))

    # ---------- settori ----------
    sec = defaultdict(list)
    for c in C:
        sec[c.get("sector") or "n.d."].append(c)
    rows = [(link(sec_slug.get(k), k), len(cs), [share(len(cs), n), med([c.get("couponPa") for c in cs]),
                                                 med([c["distBarrier"] for c in cs if okd(c)])]) for k, cs in sorted(sec.items(), key=lambda x: -len(x[1]))]
    body = bars(rows, ["Settore", "Certificati", "Quota", "Cedola mediana", "Distanza mediana"],
                "«Misto» = panieri con titoli di settori diversi.")
    ts = sorted(((k, cs) for k, cs in sec.items() if k not in ("Misto", "n.d.")), key=lambda x: -len(x[1]))
    qs = [("Su quali settori sono i certificati?", "Esclusi i panieri misti, i settori più presenti sono " + ", ".join(
        f"{esc(k)} ({it(len(cs))})" for k, cs in ts[:6]) + ".")]
    if ts:
        hi = max((x for x in ts if len(x[1]) >= 30), key=lambda x: median([c["couponPa"] for c in x[1] if c.get("couponPa")] or [0]), default=None)
        if hi:
            qs.append(("Quale settore ha le cedole più alte?", f"Tra i settori con almeno 30 certificati, {esc(hi[0])} ha la cedola mediana più alta "
                       f"({med([c.get('couponPa') for c in hi[1]])}). Cedole più alte vanno di solito insieme a sottostanti più volatili e a un rischio maggiore."))
    pages.append(write("settori", "Certificati per settore",
                       f"Quanti certificati ci sono per settore del sottostante (banche, tecnologia, energia, lusso...) con cedola e distanza mediane. Dati al {OGGI}.",
                       "Come si distribuiscono i certificati tra i settori dei loro sottostanti.", body, qs))

    # ---------- cedole ----------
    B = [(0, 4), (4, 6), (6, 8), (8, 10), (10, 12), (12, 15), (15, 20), (20, 1000)]
    lab = lambda a, b: f"oltre il {a}%" if b > 100 else f"fino al {b}%" if a == 0 else f"dal {a} al {b}%"
    rows = [(lab(a, b), sum(1 for v in cp if a < v <= b), [share(sum(1 for v in cp if a < v <= b), len(cp))]) for a, b in B]
    FR = [("1m", "mensile"), ("3m", "trimestrale"), ("6m", "semestrale"), ("12m", "annuale"), ("2m", "bimestrale")]
    fr = [(esc(t), freq_c.get(k, 0), [med([c["couponPa"] for c in C if c.get("couponPa") and c.get("freq") == k])]) for k, t in FR if freq_c.get(k)]
    fam = []
    for name, slug, rx in seo.FAMILIES:
        r = seo.re.compile(rx, seo.re.I)
        cs = [c for c in C if c.get("couponPa") and r.search(f'{c.get("type") or ""} {c.get("typeMarket") or ""} {c.get("category") or ""}')]
        if len(cs) >= 20:
            fam.append((link(slug, name), len(cs), [med([c["couponPa"] for c in cs])]))
    fam.sort(key=lambda x: -x[1])
    body = ("<h2>Quante pagano quanto</h2>" + bars(rows, ["Cedola annua", "Certificati", "Quota"])
            + "<h2>Per frequenza di pagamento</h2>" + bars(fr, ["Frequenza", "Certificati", "Cedola mediana"])
            + "<h2>Per tipologia</h2>" + bars(fam, ["Tipologia", "Con cedola", "Cedola mediana"],
                                              "Una cedola più alta non è un rendimento sicuro: di solito compensa un rischio maggiore (sottostanti più volatili, barriera più vicina)."))
    hi15 = sum(1 for v in cp if v > 15)
    qs = [("Quanto rendono in media i certificati con cedola?", f"La cedola annua mediana è del {med(cp)} (su {it(len(cp))} certificati con cedola). "
           f"Il {share(sum(1 for v in cp if v > 10), len(cp))} paga più del 10% annuo, il {share(hi15, len(cp))} più del 15%."),
          ("Quanti certificati pagano la cedola ogni mese?", f"{it(freq_c.get('1m', 0))} certificati, il {share(freq_c.get('1m', 0), len(cp))} di quelli con cedola. "
           f"Lista: <a href=\"/certificati/cedola-mensile\">certificati a cedola mensile</a>."),
          ("Quanti certificati hanno l'effetto memoria?", f"{it(mem)} certificati ({share(mem, n)}): se una cedola salta perché il sottostante è sotto il trigger, "
           "viene pagata più avanti quando torna sopra. Lista: <a href=\"/certificati/effetto-memoria\">effetto memoria</a>.")]
    pages.append(write("cedole", "Cedole dei certificati: quanto pagano",
                       f"Distribuzione delle cedole annue dei certificati quotati in Italia: mediana {med(cp)}, per frequenza (mensile, trimestrale...) e per tipologia. Dati al {OGGI}.",
                       f"Quanto pagano i {it(len(cp))} certificati con cedola: distribuzione, frequenza e tipologia.", body, qs))

    # ---------- barriere ----------
    bp = [c["barrierPct"] for c in C if c.get("barrierPct") and 0 < c["barrierPct"] <= 100]
    BB = [(0, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 100)]
    labb = lambda a, b: f"fino al {b}%" if a == 0 else f"dal {a} al {b}%"
    rows = [(labb(a, b), sum(1 for v in bp if a < v <= b), [share(sum(1 for v in bp if a < v <= b), len(bp))]) for a, b in BB]
    DB = [(-1e9, 0, "sotto la barriera"), (0, 10, "0–10% sopra"), (10, 20, "10–20%"), (20, 30, "20–30%"), (30, 40, "30–40%"), (40, 1e9, "oltre il 40%")]
    rows2 = [(t, sum(1 for d in dist if a <= d < b), [share(sum(1 for d in dist if a <= d < b), len(dist))]) for a, b, t in DB]
    body = ("<h2>Livello della barriera</h2>" + bars(rows, ["Barriera (% del valore iniziale)", "Certificati", "Quota"],
                                                     "Barriera più bassa = il sottostante può scendere di più prima di intaccare il rimborso del capitale.")
            + "<h2>Distanza del sottostante peggiore dalla barriera</h2>" + bars(rows2, ["Distanza oggi", "Certificati", "Quota"],
                                                                                 f"Su {it(len(dist))} certificati con la distanza nota. Liste: "
                                                                                 '<a href="/certificati/barriera-bassa">barriera bassa</a> · <a href="/certificati/difensivi">barriera lontana</a>.'))
    qs = [("Qual è la barriera tipica dei certificati?", f"La barriera mediana è al {med(bp, 0)} del valore iniziale: il sottostante può perdere circa il "
           f"{pct(100 - median(bp), 0) if bp else '–'} prima che il capitale sia a rischio a scadenza. Il {share(sum(1 for v in bp if v <= 50), len(bp))} ha la barriera al 50% o più in basso."),
          ("Quanti certificati sono vicini alla barriera?", f"{it(sum(1 for d in dist if 0 <= d < 10))} certificati ({share(sum(1 for d in dist if 0 <= d < 10), len(dist))}) "
           f"hanno il sottostante peggiore a meno del 10% sopra la barriera; {it(under)} sono già sotto.")]
    pages.append(write("barriere", "Barriere dei certificati e distanza dalla barriera",
                       f"Distribuzione delle barriere capitale dei certificati quotati in Italia (mediana {med(bp, 0)}) e distanza del sottostante peggiore: {share(under, len(dist))} sotto barriera. Dati al {OGGI}.",
                       "Quanto sono basse le barriere e quanto sono lontani oggi i sottostanti.", body, qs))

    # ---------- scadenze ----------
    yr = Counter(c["maturity"][:4] for c in C if c.get("maturity") and c["maturity"][:4] >= str(TODAY.year) and c["maturity"] < "2090")
    oe = sum(1 for c in C if (c.get("maturity") or "") >= "2090")
    rows = [(f"{k}", v, [share(v, n)]) for k, v in sorted(yr.items())[:12]] + ([("open end (senza scadenza)", oe, [share(oe, n)])] if oe else [])
    DUR = [(0, 1, "entro 1 anno", "scadenza-1-anno"), (1, 2, "1–2 anni", "scadenza-2-anni"), (2, 3, "2–3 anni", "scadenza-3-anni"), (3, 99, "oltre 3 anni", "scadenza-oltre-3-anni")]
    rows2 = [(link(s, t), sum(1 for v in y if a < v <= b or (a == 0 and v == 0)), [share(sum(1 for v in y if a < v <= b), len(y))]) for a, b, t, s in DUR]
    body = ("<h2>Durata residua</h2>" + bars(rows2, ["Quanto manca alla scadenza", "Certificati", "Quota"])
            + "<h2>Per anno di scadenza</h2>" + bars(rows, ["Anno", "Certificati", "Quota"]))
    qs = [("Quanto durano i certificati?", f"La durata residua mediana è di {it(median(y), 1) if y else '–'} anni. "
           f"{it(sum(1 for v in y if v <= 1))} scadono entro un anno, {it(sum(1 for v in y if v > 3))} tra più di tre anni"
           + (f"; {it(oe)} sono open end, senza scadenza." if oe else ".") + " Molti possono essere rimborsati prima con l'autocall.")]
    pages.append(write("scadenze", "Scadenze dei certificati",
                       f"Quando scadono i certificati quotati in Italia: durata residua mediana {it(median(y), 1) if y else '–'} anni, per anno di scadenza e fascia di durata. Dati al {OGGI}.",
                       "Quanto manca alla scadenza dei certificati e in che anno scadono.", body, qs))

    # ---------- nuove emissioni ----------
    months = Counter(v[:7] for k, v in first.items() if v > first_day)
    mrows = [(f"{seo.MESI[int(m[5:7]) - 1]} {m[:4]}", v, []) for m, v in sorted(months.items())[-12:]][::-1]
    ni = Counter(c.get("issuer") for c in new30)
    nf = []
    for name, slug, rx in seo.FAMILIES:
        r = seo.re.compile(rx, seo.re.I)
        k = sum(1 for c in new30 if r.search(f'{c.get("type") or ""} {c.get("typeMarket") or ""}'))
        if k >= 3:
            nf.append((link(slug, name), k, [share(k, len(new30))]))
    nf.sort(key=lambda x: -x[1])
    cp30 = [c["couponPa"] for c in new30 if c.get("couponPa")]
    body = ("<h2>Nuovi certificati per mese</h2>" + bars(mrows, ["Mese", "Nuovi certificati"],
                                                         f"Certificati comparsi per la prima volta nel radar, che li segue dal {seo.day(first_day)}.")
            + "<h2>Ultimi 30 giorni per emittente</h2>" + bars([(link(slug_iss.get(k), k), v, [share(v, len(new30))]) for k, v in ni.most_common(15)],
                                                              ["Emittente", "Nuovi", "Quota"])
            + ("<h2>Ultimi 30 giorni per tipologia</h2>" + bars(nf, ["Tipologia", "Nuovi", "Quota"]) if nf else "")
            + '<p><a class="btn" href="/certificati/nuove-emissioni">Elenco delle nuove emissioni</a></p>')
    qs = [("Quanti certificati nuovi vengono emessi?", f"Negli ultimi 30 giorni sono comparsi {it(len(new30))} nuovi certificati"
           + (f", con una cedola annua mediana del {med(cp30)}" if cp30 else "") + ". "
           + ("I più attivi: " + ", ".join(f"{esc(k)} ({v})" for k, v in ni.most_common(4)) + "." if ni else ""))]
    pages.append(write("emissioni", "Nuove emissioni di certificati: statistiche",
                       f"Quanti nuovi certificati arrivano sul mercato italiano ogni mese, chi li emette e di che tipo: {it(len(new30))} negli ultimi 30 giorni. Dati al {OGGI}.",
                       "Il ritmo delle nuove emissioni di certificati in Italia, mese per mese.", body, qs))
    return pages
