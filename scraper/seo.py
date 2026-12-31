"""Radar Certificati - pagine per i motori di ricerca e per le IA, rigenerate a ogni run dopo api.py.

  docs/certificati/<slug>.html   raccolte statiche: per emittente, sottostante, famiglia, settore, liste speciali
  docs/certificati/index.html    indice delle raccolte
  docs/certificati/hubs.json     mappa nome -> slug per i collegamenti nelle schede /certificato/<ISIN> (worker/index.js)
  docs/sitemap.xml               tutte le pagine, schede dei certificati comprese
  docs/llms.txt                  presentazione del sito per gli assistenti IA (standard llms.txt)

Le schede dei singoli certificati non sono file: le costruisce il worker da api/v1/isin/<gg>.json.
"""
import hashlib
import english
import html
import json
import os
import re
import shutil
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from statistics import median
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("RADAR_ROOT") or Path(__file__).resolve().parent.parent)
DOCS = ROOT / "docs"
CERTS = DOCS / "api" / "v1" / "certificates.json"
FIRST = ROOT / "history" / "_first_seen.json"
OUT = DOCS / "certificati"
SITE = "https://radarcertificati.com"
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
TODAY = datetime.now(ZoneInfo("Europe/Rome")).date()
FREQ = {"1m": "mensile", "2m": "bimestrale", "3m": "trimestrale", "6m": "semestrale", "12m": "annuale"}
ROWS = 60
MIN_COMBO = 15  # raccolta emittente × tipologia solo con almeno 15 certificati
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
MESE = f"{MESI[TODAY.month - 1]} {TODAY.year}"
OGGI = TODAY.strftime("%d/%m/%Y")
# Avvertenza mostrata in ogni raccolta: gli elenchi sono ordinamenti meccanici, non consigli.
WARN = ('<p class="warn" id="avvertenze"><b>Non è una raccomandazione.</b> Le informazioni di questa pagina hanno solo scopo informativo: dati pubblici e '
        "calcoli automatici, uguali per tutti, che non tengono conto della situazione di chi legge e non sono consulenza né un invito a comprare o vendere. I certificati sono strumenti complessi: si può perdere anche tutto il capitale investito. Prima di ogni decisione "
        'leggere KID e documentazione dell\'emittente. <a href="/note-legali">Avvertenze complete</a> · <a href="/metodologia">Come sono calcolati i dati</a></p>')
MIN_UND = 3  # raccolte per emittente, tipologia, settore: almeno 3 certificati
MIN_SOTT = 5  # raccolta per sottostante solo con almeno 5 certificati (sotto, pagine troppo povere)
# stesso sottostante con ticker diversi (borse, classi di azioni, ADR, ETC) o ticker abbreviati dalle fonti: un'unica raccolta.
# MRK (Barclays, Crédit Agricole) non è unito a Merck KGaA: dalle fonti non si capisce se sia Merck KGaA o Merck & Co.
ALIAS = {"ADY.V": "Adyen", "ADYEN.AS": "Adyen", "^SPX": "S&P 500", "^GSPC": "S&P 500", "GOOG": "Alphabet", "GOOGL": "Alphabet",
         "BABA": "Alibaba", "9988.HK": "Alibaba", "NOVO-B.CO": "Novo Nordisk", "NVO": "Novo Nordisk",
         "STO.AX": "Banco Santander", "SAN.MC": "Banco Santander", "CL=F": "Petrolio grezzo", "CRUD.MI": "Petrolio grezzo"}

# famiglie di prodotto: (nome, slug, regex su tipo/richiamo/tipologia di mercato). Un certificato può stare in più famiglie.
# Le regex sono usate anche dal worker (JavaScript): solo sintassi comune.
FAMILIES = [
    ("Cash Collect", "cash-collect", r"cash ?collect"),
    ("Phoenix", "phoenix", r"phoenix"),
    ("Express e Autocallable", "express-autocallable", r"express|autocall|athena"),
    ("Credit Linked", "credit-linked", r"credit ?linked"),
    ("a capitale protetto", "capitale-protetto", r"^(?!.*condizionatamente).*(protect|protez|protett|garantit)"),
    ("Bonus Cap", "bonus-cap", r"bonus"),
    ("Reverse Convertible", "reverse-convertible", r"reverse ?conv"),
    ("Discount", "discount", r"discount"),
    ("Twin Win", "twin-win", r"twin ?win"),
    ("Airbag", "airbag", r"airbag"),
    ("Digital", "digital", r"digital"),
    ("a leva (Turbo, Mini Future)", "leva", r"turbo|mini ?future|leva fissa|leverage|knock.?out"),
    ("Maxi Cash Collect", "maxi-cash-collect", r"maxi"),
    ("Low Barrier", "low-barrier", r"low ?barrier"),
    ("Fixed Cash Collect (cedola incondizionata)", "fixed-cash-collect", r"fixed"),
    ("Top Bonus", "top-bonus", r"top ?bonus"),
    ("Step Down", "step-down", r"step.?down"),
    ("Recovery", "recovery", r"recovery"),
    ("Outperformance", "outperformance", r"outperformance"),
    ("Tracker e Benchmark", "tracker-benchmark", r"tracker|benchmark"),
]
FAMILY_TEXT = {
    "cash-collect": "I Cash Collect pagano cedole periodiche condizionate: la cedola arriva se, alla data di osservazione, i sottostanti sono sopra il livello trigger. A scadenza il capitale è rimborsato se il sottostante peggiore è sopra la barriera.",
    "phoenix": "I Phoenix pagano cedole condizionate e possono essere rimborsati in anticipo (autocall); spesso hanno l'effetto memoria, che recupera le cedole non pagate.",
    "express-autocallable": "Gli Express e gli Autocallable puntano al rimborso anticipato: a ogni data di osservazione, se i sottostanti sono sopra il livello di richiamo, restituiscono il nominale più un premio.",
    "credit-linked": "I Credit Linked legano cedole e rimborso al merito di credito di uno o più enti di riferimento (società o Stati): se si verifica un evento di credito il rimborso può ridursi.",
    "capitale-protetto": "I certificati a capitale protetto (Equity Protection e simili) restituiscono a scadenza almeno la quota di nominale protetta, salvo default dell'emittente, partecipando in parte al rialzo del sottostante.",
    "bonus-cap": "I Bonus Cap pagano a scadenza un bonus prefissato se il sottostante non ha toccato la barriera, con guadagno massimo limitato dal cap.",
    "reverse-convertible": "I Reverse Convertible pagano cedole; a scadenza, se il sottostante è sotto la barriera o lo strike, il rimborso segue la performance del sottostante.",
    "discount": "I Discount si comprano a sconto rispetto al sottostante e rimborsano al massimo il cap: rendimento in cambio di un guadagno limitato.",
    "twin-win": "I Twin Win guadagnano sia dal rialzo sia da un ribasso contenuto del sottostante, purché non sia toccata la barriera.",
    "airbag": "Gli Airbag attenuano le perdite sotto la barriera grazie a un fattore di rimborso più favorevole.",
    "digital": "I Digital pagano una cedola fissa se il sottostante rispetta una condizione alla data di osservazione, spesso con protezione del capitale.",
    "leva": "I certificati a leva amplificano i movimenti del sottostante e possono perdere tutto il valore: strumenti per un uso di breve periodo.",
    "maxi-cash-collect": "I Maxi Cash Collect pagano una prima cedola molto alta poco dopo l'emissione e poi cedole più piccole; dopo lo stacco della maxi cedola il prezzo scende di un importo simile. Sono spesso cercati da chi ha minusvalenze da compensare: l'effetto fiscale dipende dalla situazione personale e va verificato con la propria banca o il commercialista.",
    "low-barrier": "I Low Barrier hanno la barriera capitale (e spesso quella della cedola) molto bassa, di solito tra il 30% e il 50% del valore iniziale: più margine prima di rischiare il capitale, in cambio di cedole più contenute.",
    "fixed-cash-collect": "I Fixed Cash Collect pagano cedole fisse, non condizionate all'andamento dei sottostanti; il rimborso del capitale a scadenza resta legato alla barriera.",
    "top-bonus": "I Top Bonus pagano a scadenza il bonus se il sottostante è sopra la barriera alla data di valutazione finale: la barriera è osservata solo a scadenza.",
    "step-down": "Negli Step Down il livello che fa scattare il rimborso anticipato scende a ogni data di osservazione: il richiamo diventa via via più facile.",
    "recovery": "I Recovery sono emessi sotto la pari e puntano a rimborsare il nominale a scadenza se la barriera tiene: pensati per recuperare una perdita, senza cedole o con cedole basse.",
    "outperformance": "Gli Outperformance partecipano in modo più che proporzionale al rialzo del sottostante sopra lo strike e seguono il ribasso uno a uno.",
    "tracker-benchmark": "Tracker e Benchmark replicano in modo lineare il sottostante (un indice, un paniere, una materia prima), senza barriere né cedole: salgono e scendono con lui.",
}
# domande in più per le tipologie: (domanda, risposta). La prima riga è la risposta.
FAMILY_RISK = ("Quali sono i rischi dei certificati {what}?",
               "Rischio di mercato (se a scadenza il sottostante peggiore è sotto la barriera il rimborso segue la sua discesa e si può perdere gran parte "
               "del capitale), rischio emittente (se l'emittente fallisce il certificato non è garantito) e rischio di liquidità (differenza tra denaro e "
               "lettera). Le cedole condizionate possono non essere pagate.")


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def num(v, d=2):
    if v is None:
        return None
    try:
        s = f"{float(v):,.{d}f}".rstrip("0").rstrip(".") if d else f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return None
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def pct(v, d=2):
    n = num(v, d)
    return None if n is None else n + "%"


def day(s):
    if not s:
        return None
    y, m, d = str(s)[:10].split("-")
    return "open end" if int(y) >= 2090 else f"{d}/{m}/{y}"


def slugify(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "x"


SUFFIX = re.compile(r"[\s,]+(s\.?p\.?a\.?|n\.?v\.?|ag|se|plc|s\.?a\.?|inc\.?|corp\.?|corporation|ltd\.?|group|holding|spa|reg|ord|registered shares?|index|price eur|price index|eur|it|im|fp|gy|us|na|ln|sm|dc)$", re.I)


def clean_name(n):
    n = re.sub(r"\s*\([^)]*\)", "", n)
    n = re.sub(r"\s+", " ", n).strip()
    for _ in range(3):
        n = SUFFIX.sub("", n).strip()
    return n


def und_name(names):
    """Nome da mostrare per un sottostante: il più usato tra quelli scritti in minuscolo/maiuscolo misto."""
    c = Counter(clean_name(n) for n in names if n)
    mixed = [(k, v) for k, v in c.most_common() if re.search(r"[a-z]", k) and len(k) > 2]
    best = (mixed or c.most_common())[0][0]
    return pretty(best if re.search(r"[a-z]", best) or len(best) <= 5 else best.title())


# nomi scritti male dalle fonti (maiuscole, ®, refusi): come compaiono nei titoli delle pagine
PRETTY = [(r"\s*®", ""), (r"\bFtse\b", "FTSE"), (r"\bFTSE Mib\b", "FTSE MIB"), (r"(\w)[’']S\b", r"\1’s"), (r"Ressources", "Resources"),
          (r"\bEuro ?stoxx\b|\bEURO STOXX\b|\bEuro STOXX\b", "Euro Stoxx"), (r"^Eurostoxx ?50$", "Euro Stoxx 50"), (r"Nasdaq-100", "Nasdaq 100"),
          (r"^STOXXEU 600 Auto Parts$", "STOXX Europe 600 Automobiles & Parts"), (r"\s*Inc\./VA$", ""), (r"\bEsg\b", "ESG"), (r"\bEtf\b", "ETF")]


def pretty(n):
    for a, b in PRETTY:
        n = re.sub(a, b, n)
    return n.strip()


def cut(t, n):
    """Accorcia alla parola, per stare nei limiti che Google mostra (titolo ~65, descrizione ~160 caratteri)."""
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0].rstrip(",;:·-") + "…"


SHORTWARN = '<p class="note">Ordine automatico secondo il criterio indicato: non è una raccomandazione. <a href="#avvertenze">Avvertenze</a></p>'


def page(title, desc, canonical, body, ld=None, head=""):
    # avvertenza completa sempre in fondo al contenuto, ben visibile prima del piè di pagina
    body = body.replace(WARN, "").replace(SHORTWARN, SHORTWARN) + WARN
    # Google aggiunge già il nome del sito: il suffisso resta solo se il titolo è corto
    if len(title) > 65 and title.endswith(" | Radar Certificati"):
        title = title[: -len(" | Radar Certificati")]
    title, desc = cut(title, 70), cut(re.sub(r"\s+", " ", desc).strip(), 160)
    js = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c") if ld else ""
    ldj = f'<script type="application/ld+json">{js}</script>' if ld else ""
    return f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{canonical}">{head}<link rel="alternate" type="application/rss+xml" title="Nuove emissioni di certificati" href="/feed.xml">
<meta property="og:type" content="website"><meta property="og:site_name" content="Radar Certificati"><meta property="og:locale" content="it_IT">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canonical}">
<meta property="og:image" content="{SITE}/og.png?v=1"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<link rel="icon" href="/icon.svg?v=10" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=10"><link rel="preload" href="/fonts/geist-400-800-latin.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/seo.css?v=6">
{ldj}
</head><body>
<header class="top"><div><a class="brand" href="/"><img src="/icon-64.png" alt="" width="32" height="32">Radar Certificati</a>
<nav><a href="/">Cerca nel radar</a><a href="/certificati/">Raccolte</a><a href="/statistiche/">Statistiche</a><a href="/guida-certificati">Guida</a><a href="/glossario/">Glossario</a></nav></div></header>
<main>{body}</main>
<footer class="foot"><div><p>Radar Certificati è uno screener gratuito e indipendente dei certificati d'investimento quotati in Italia (SeDeX, Cert-X/EuroTLX), aggiornato ogni giorno di borsa alle 09:35 e alle 16:15. Pagina aggiornata il {OGGI}.</p>
<p><b>Avvertenze.</b> Il sito ha solo scopo informativo: non offre consulenza, non fa raccomandazioni d'investimento e non sollecita l'acquisto o la vendita di strumenti finanziari. Elenchi e classifiche sono ordinamenti automatici di dati, uguali per tutti. I dati sono indicativi, raccolti da fonti pubbliche, e possono essere incompleti, in ritardo o errati; le probabilità sono stime statistiche, non previsioni. I certificati sono strumenti complessi che possono far perdere tutto il capitale investito: fanno fede solo KID, prospetto e quotazioni ufficiali. Il sito non è collegato agli emittenti e non riceve compensi da loro.</p>
<p><a href="/note-legali">Note legali e avvertenze</a> · <a href="/metodologia">Metodologia e fonti</a> · <a href="/dati-aperti">Dati aperti</a> · <a href="/gratis">Tutto gratis</a> · <a href="/settimana/">La settimana dei certificati</a> · <a href="/en/" hreflang="en" lang="en">English</a> · <a href="/guida-certificati">Guida ai certificati</a> · <a href="/glossario/">Glossario</a> · <a href="/certificati/">Tutte le raccolte</a> · <a href="/statistiche/">Statistiche del mercato</a> · <a href="/">Cerca nel radar</a></p></div></footer>
</body></html>"""


def und_list(c, k=3):
    u = c.get("underlyings") or []
    return ", ".join(u[:k]) + (f" +{len(u) - k}" if len(u) > k else "")


def table(certs, col=None):
    """col = (titolo, funzione) sostituisce l'ultima colonna (es. data della prossima cedola nel calendario)."""
    rows = []
    for c in certs[:ROWS]:
        d = c.get("distBarrier")
        prob = c.get("probBarrierHold")
        rows.append(
            f'<tr><td><a href="/certificato/{c["isin"]}">{c["isin"]}</a></td><td>{esc((c.get("type") or c.get("category") or "")[:38])}</td>'
            f'<td>{esc(und_list(c))}</td><td>{esc(c.get("issuer"))}</td><td class="r">{pct(c.get("couponPa")) or "–"}</td>'
            f'<td class="r">{pct(c.get("barrierPct"), 0) or "–"}</td><td class="r{" bad" if d is not None and d < 0 else ""}">{pct(d, 1) or "–"}</td>'
            f'<td class="r">{day(c.get("maturity")) or "–"}</td><td class="r">{(col[1](c) or "–") if col else (f"{round(prob * 100)}%" if prob is not None else "–")}</td></tr>')
    more = f'<p class="note">Mostrati {min(ROWS, len(certs))} di {len(certs)}. ' if len(certs) > ROWS else '<p class="note">'
    return ('<div class="tw"><table><thead><tr><th>ISIN</th><th>Tipo</th><th>Sottostanti</th><th>Emittente</th><th class="r">Cedola annua</th>'
            '<th class="r">Barriera</th><th class="r">Distanza</th><th class="r">Scadenza</th><th class="r">' + (col[0] if col else "Prob. tenuta") + '</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table></div>" + more +
            "Distanza = quanto il sottostante peggiore è sopra la barriera capitale; Prob. tenuta = stima statistica che la barriera regga fino a scadenza.</p>")


def by_coupon(certs):
    return sorted(certs, key=lambda c: (c.get("couponPa") is None, -(c.get("couponPa") or 0), -(c.get("distBarrier") or -999)))


def stats(certs, what):
    """Frasi con i numeri della raccolta: rispondono direttamente alle domande ("quanti", "chi", "quanto rende")."""
    n = len(certs)
    iss = Counter(c.get("issuer") for c in certs if c.get("issuer"))
    cps = [c["couponPa"] for c in certs if c.get("couponPa")]
    mem = sum(1 for c in certs if c.get("memory"))
    mon = sum(1 for c in certs if c.get("freq") == "1m")
    under = sum(1 for c in certs if c.get("distBarrier") is not None and c["distBarrier"] < 0)
    mats = sorted(c["maturity"] for c in certs if c.get("maturity") and c["maturity"] < "2090")  # 2099 = open end
    s = [f"Il radar segue <b>{n} certificati {what}</b>" + (f" di {len(iss)} emittenti" if len(iss) > 1 else (f" emessi da {esc(next(iter(iss)))}" if iss and next(iter(iss)) not in what else "")) + "."]
    if len(iss) > 1:
        s.append("I più presenti: " + ", ".join(f"{esc(k)} ({v})" for k, v in iss.most_common(5)) + ".")
    if cps:
        top = max((c for c in certs if c.get("couponPa")), key=lambda c: c["couponPa"])
        s.append(f"La cedola annua mediana è del <b>{pct(median(cps))}</b> (su {len(cps)} certificati con cedola); la più alta è del {pct(top['couponPa'])} "
                 f"(<a href=\"/certificato/{top['isin']}\">{top['isin']}</a>{', a ' + pct(top['distBarrier'], 1) + ' dalla barriera' if top.get('distBarrier') is not None else ''}).")
    if mem or mon:
        s.append(f"{mem} hanno l'effetto memoria e {mon} pagano la cedola ogni mese.")
    if under:
        s.append(f"{under} hanno oggi il sottostante peggiore sotto la barriera.")
    if mats:
        s.append(f"Le scadenze vanno dal {day(mats[0])} al {day(mats[-1])}.")
    return " ".join(s)


def faq(certs, what, fam=None):
    out = []
    if fam and FAMILY_TEXT.get(fam[1]):
        out.append((f"Come funzionano i certificati {fam[0]}?", FAMILY_TEXT[fam[1]]))
    iss = Counter(c.get("issuer") for c in certs if c.get("issuer"))
    out.append((f"Quanti certificati {what} ci sono?", f"Radar Certificati ne segue {len(certs)} quotati in Italia, aggiornati il {TODAY.strftime('%d/%m/%Y')}."))
    cp = [c for c in certs if c.get("couponPa") and (c.get("distBarrier") or 0) > 0]
    if cp:
        t = max(cp, key=lambda c: c["couponPa"])
        out.append((f"Qual è il certificato {what} con la cedola più alta?",
                    f"Tra quelli con il sottostante sopra la barriera, {t['isin']} ({t.get('type') or ''} di {t.get('issuer')}) paga il {pct(t['couponPa'])} annuo "
                    f"con il peggiore a {pct(t.get('distBarrier'), 1)} dalla barriera. Una cedola alta di solito significa rischio più alto."))
    if len(iss) > 1:
        out.append((f"Quali emittenti propongono certificati {what}?", ", ".join(f"{k} ({v})" for k, v in iss.most_common(8)) + "."))
    out.append((f"Esistono i migliori certificati {what}?",
                "Non esiste un certificato migliore in assoluto: dipende dal rischio che si accetta, dall'orizzonte e dal resto del portafoglio. "
                "Questa pagina li mette in ordine con un criterio dichiarato e mostra per ciascuno cedola, barriera, distanza dalla barriera, scadenza e "
                "probabilità stimata di tenuta, così da confrontarli con gli stessi numeri. È un confronto di dati, non una raccomandazione."))
    if fam:
        out.append((FAMILY_RISK[0].format(what=fam[0]), FAMILY_RISK[1]))
    out.append(("Ogni quanto è aggiornato questo elenco?",
                f"Due volte al giorno nei giorni di borsa aperta, alle 09:35 e alle 16:15 (ora italiana). Ultimo aggiornamento: {OGGI}."))
    return out


HUBC = {}  # slug -> certificati ordinati della raccolta (per le pagine in inglese, english.py)
PENDING = []  # (slug, titolo, descrizione, url, corpo con segnaposto <!--REL-->, ld, genitori): scritte da flush()


def hub(slug, h1, what, certs, intro="", crumb=None, sort=by_coupon, extra="", order="per cedola annua", fam=None, parents=(), col=None, radar=None):
    certs = sort(certs)
    HUBC[slug] = certs
    qs = faq(certs, what, fam)
    url = f"{SITE}/certificati/{slug}"
    desc = re.sub("<[^>]+>", "", stats(certs, what))
    desc = (desc if len(desc) <= 128 else desc[:127].rsplit(" ", 1)[0].rstrip(",;") + "…") + " Gratis, senza registrazione."
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "url": url, "description": desc, "dateModified": TODAY.isoformat(),
           "inLanguage": "it", "isPartOf": {"@type": "WebSite", "name": "Radar Certificati", "url": SITE + "/"},
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(certs), "itemListElement": [
               {"@type": "ListItem", "position": i + 1, "url": f"{SITE}/certificato/{c['isin']}", "name": f"{c['isin']} {c.get('type') or ''}".strip()}
               for i, c in enumerate(certs[:ROWS])]}},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qs]},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
              {"@type": "ListItem", "position": 2, "name": "Raccolte", "item": SITE + "/certificati/"},
              {"@type": "ListItem", "position": 3, "name": h1, "item": url}]}]
    q = crumb or ""
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › <a href="/certificati/">Raccolte</a> › {esc(h1)}</p>'
            f'<h1>{esc(h1)}</h1><p class="sub">Aggiornato il {OGGI} · dati di mercato due volte al giorno · gratis, senza registrazione</p>'
            + (f'<p class="lead">{intro}</p>' if intro else "") + f'<p class="lead">{stats(certs, what)}</p>' + SHORTWARN
            + (f'<div class="btns"><a class="btn primary" href="{esc(radar or "/#q=" + q)}">Filtra e confronta tutti nel radar</a></div>' if q or radar else "")
            + f"<h2>Certificati {esc(what)} {order}</h2>" + table(certs, col) + extra
            + "<h2>Domande frequenti</h2>" + "".join(f"<details open><summary>{esc(a)}</summary><p>{esc(b)}</p></details>" for a, b in qs)
            + "<!--REL-->")
    title = f"{h1}: {len(certs)} a confronto ({MESE})"
    if len(title) <= 65:
        title += " | Radar Certificati"
    elif len(title := f"{h1}: {len(certs)} a confronto") > 70:
        title = f"{h1} ({len(certs)})"
    PENDING.append((slug, title, desc, url, body, ld, list(parents)))
    return {"slug": slug, "name": h1, "n": len(certs)}


EMAP = {}


def flush(groups):
    """Scrive le raccolte aggiungendo in fondo i collegamenti alle altre: ogni pagina porta a quelle vicine e alle principali."""
    def links(items, me):
        return "".join(f'<li><a href="/certificati/{i["slug"]}">{esc(i["name"].replace("Certificati ", "", 1))}</a></li>' for i in items if i["slug"] != me)
    EMAP.update(english.en_map(groups))
    for slug, title, desc, url, body, ld, parents in PENDING:
        rel = "<h2>Altre raccolte di certificati</h2>"
        if parents:
            rel += '<ul class="tags">' + links(parents, slug) + "</ul>"
        rel += ('<h3>Liste</h3><ul class="tags">' + links(groups["special"], slug) + "</ul>"
                '<h3>Tipologie</h3><ul class="tags">' + links(groups["families"], slug) + "</ul>"
                '<h3>Emittenti</h3><ul class="tags">' + links(groups["issuers"][:14], slug) + "</ul>"
                '<h3>Sottostanti più seguiti</h3><ul class="tags">' + links(groups["unds"][:24], slug) + "</ul>"
                '<p class="note"><a href="/certificati/">Tutte le raccolte</a> · <a href="/guida-certificati">Guida ai certificati</a></p>')
        (OUT / f"{slug}.html").write_text(page(title, desc, url, body.replace("<!--REL-->", rel), ld, head=english.head_alt(slug, EMAP)))


def redirects(old_hubs, old_pages, hubs):
    """Raccolte pubblicate in passato e non più generate (unite a un'altra, scese sotto la soglia): pagina di rimando, così il link non dà 404.
    Destinazione: la raccolta che ha preso gli stessi ticker/emittenti/settori, altrimenti la ricerca nel radar, altrimenti l'indice."""
    live = {f.stem for f in OUT.glob("*.html")}
    moved = {}
    for kind in ("tickers", "issuers", "sectors"):
        for k, old in (old_hubs.get(kind) or {}).items():
            new = (hubs.get(kind) or {}).get(k)
            if new and new != old and new in live:
                moved.setdefault(old, new)
    for slug, (what, val) in old_pages.items():
        if slug in live:
            continue
        if slug in moved:
            to = f"/certificati/{moved[slug]}"
        elif what == "to" and (not val.startswith("/certificati/") or val == "/certificati/" or val.removeprefix("/certificati/") in live):
            to = val
        elif what == "name":
            to = "/#q=" + quote(val)
        else:
            to = "/certificati/"
        canon = SITE + (to if to.startswith("/certificati/") else "/")
        body = (f'<h1>Questa raccolta è stata spostata</h1><p class="lead">La pagina ora è <a href="{esc(to)}">qui</a>. '
                '<a href="/certificati/">Tutte le raccolte</a></p>')
        out = page("Raccolta spostata | Radar Certificati", "Questa raccolta di certificati è stata spostata.", canon, body)
        out = out.replace('<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">',
                          f'<meta name="robots" content="noindex,follow"><meta http-equiv="refresh" content="0;url={esc(to)}">')
        (OUT / f"{slug}.html").write_text(out)


def llms_full(groups):
    """llms-full.txt: testo completo (guida, glossario, tutte le raccolte) in un solo file per gli assistenti IA."""
    from guida import SECTIONS
    from glossario import VOCI
    plain = lambda h: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", h)).strip()
    out = [f"# Radar Certificati: guida completa, glossario e raccolte (testo per assistenti IA)", "",
           f"> Screener gratuito e indipendente dei certificati d'investimento quotati in Italia, {SITE}. Dati al {TODAY.strftime('%d/%m/%Y')}. "
           "Contenuti informativi: non sono consulenza né raccomandazioni d'investimento.", "",
           f"Indice breve: {SITE}/llms.txt. Come citare: «Radar Certificati, {SITE}».", ""]
    out.append("## Guida ai certificati (domande e risposte)")
    for t, items in SECTIONS:
        out += ["", f"### {t}"]
        for q, a in items:
            out += ["", f"**{q}**", plain(a)]
    out += ["", f"Fonte: {SITE}/guida-certificati", "", "## Glossario"]
    for v in VOCI:
        slug, term, d = v[0], v[1], v[2]
        es = v[3] if len(v) > 3 and isinstance(v[3], str) else ""
        out += ["", f"**{term}** ({SITE}/glossario/{slug}): {plain(d)}" + (f" Esempio: {plain(es)}" if es else "")]
    out += ["", "## Tutte le raccolte di certificati"]
    names = {"special": "Liste", "families": "Per tipologia", "issuers": "Per emittente", "unds": "Per sottostante"}
    for g, hs in groups.items():
        out += ["", f"### {names.get(g, g.capitalize())}"]
        out += [f"- [{h['name']}]({SITE}/certificati/{h['slug']}): {h['n']} certificati" for h in hs]
    out += ["", f"Scheda di ogni certificato: {SITE}/certificato/{{ISIN}}. Metodologia: {SITE}/metodologia. Avvertenze: {SITE}/note-legali", ""]
    (DOCS / "llms-full.txt").write_text("\n".join(out))


def guide(n, n_iss):
    from guida import SECTIONS
    url = SITE + "/guida-certificati"
    plain = lambda h: re.sub("<[^>]+>", "", h)
    qa = [(q, a) for _, items in SECTIONS for q, a in items]
    toc = "".join(f'<li><a href="#s{i}">{esc(t)}</a></li>' for i, (t, _) in enumerate(SECTIONS))
    secs = "".join(f'<h2 id="s{i}">{esc(t)}</h2>' + "".join(f"<details open><summary><h3 style=\"display:inline;font-size:inherit\">{esc(q)}</h3></summary><p>{a}</p></details>" for q, a in items)
                   for i, (t, items) in enumerate(SECTIONS))
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "name": "Guida ai certificati d'investimento", "url": url, "inLanguage": "it",
           "dateModified": TODAY.isoformat(),
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in qa]},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
              {"@type": "ListItem", "position": 2, "name": "Guida ai certificati", "item": url}]}]
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › Guida</p><h1>Guida ai certificati d\'investimento</h1>'
            f'<p class="lead">Cosa sono i certificati, come funzionano cedole, barriere, effetto memoria e rimborso anticipato, quali rischi hanno e come '
            f'sono tassati. Con {n} certificati di {n_iss} emittenti da cercare e confrontare nel <a href="/">radar</a>.</p>'
            f'<ul class="tags">{toc}<li><a href="/certificati/">Tutte le raccolte</a></li></ul>' + secs
            + '<div class="btns"><a class="btn primary" href="/">Cerca un certificato</a><a class="btn" href="/certificati/">Sfoglia le raccolte</a></div>'
            + '<p class="warn"><b>Guida a scopo informativo.</b> Spiega come funzionano i certificati in generale: non è consulenza né una raccomandazione. '
            '<a href="/note-legali">Avvertenze complete</a> · <a href="/metodologia">Metodologia</a></p>')
    (DOCS / "guida-certificati.html").write_text(page("Guida ai certificati d'investimento: Cash Collect, Phoenix, barriera, memoria, tasse | Radar Certificati",
        "Cosa sono i certificati d'investimento, come funzionano Cash Collect, Phoenix ed Express, barriera, trigger, effetto memoria, autocall, rischio emittente e tassazione in Italia.",
        url, body, ld))


def crumbs_ld(name, url):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": name, "item": url}]}


LEGAL = [
    ("Cos'è questo sito", [
        "Radar Certificati è uno strumento gratuito di ricerca e confronto (screener) dei certificati d'investimento quotati in Italia. Raccoglie "
        "dati pubblici, li mette in ordine e li mostra a chiunque nello stesso modo. Ha solo scopo informativo ed educativo."]),
    ("Non è consulenza né raccomandazione", [
        "Nulla di quanto pubblicato costituisce consulenza in materia di investimenti, ricerca in materia di investimenti, raccomandazione "
        "d'investimento ai sensi del Regolamento (UE) n. 596/2014, offerta al pubblico, sollecitazione o invito ad acquistare, vendere o "
        "mantenere strumenti finanziari.",
        "Il sito non conosce chi lo usa: non valuta conoscenze, esperienza, situazione finanziaria, obiettivi o tolleranza al rischio, e quindi "
        "non può dire se uno strumento è adatto o adeguato a una persona. Ogni decisione d'investimento è presa in autonomia da chi la compie, "
        "che ne resta il solo responsabile. Chi non è sicuro dovrebbe rivolgersi a un consulente finanziario abilitato o al proprio intermediario."]),
    ("Elenchi, classifiche, punteggi e profili", [
        "Raccolte, classifiche (per esempio «cedole più alte» o «barriera lontana»), punteggi, certificati in evidenza e portafogli d'esempio sono il "
        "risultato di ordinamenti e filtri automatici su criteri numerici dichiarati (cedola, distanza dalla barriera, scadenza, probabilità "
        "stimata e simili). Non esprimono un giudizio sul singolo strumento né sul suo emittente e non sono un consiglio a comprarlo.",
        "I criteri «Barriera lontana», «Equilibrio» e «Cedola alta» sono soltanto filtri preimpostati che chiunque può modificare: non sono una "
        "profilazione dell'utente né una valutazione di adeguatezza. Espressioni come «migliori» o «più alte» indicano solo la posizione in un "
        "ordinamento per un dato criterio."]),
    ("Rischi dei certificati", [
        "I certificati sono strumenti finanziari derivati complessi e possono non essere adatti a tutti gli investitori. Si può perdere in parte "
        "o del tutto il capitale investito: se il sottostante scende sotto la barriera, se l'emittente (o il garante) diventa insolvente, se si "
        "vende prima della scadenza a un prezzo inferiore a quello d'acquisto. I certificati non sono coperti da sistemi di garanzia dei depositi.",
        "Le cedole condizionate possono non essere pagate; il rimborso anticipato può interrompere il flusso di cedole; la differenza tra denaro "
        "e lettera e la scarsa liquidità possono rendere costosa l'uscita; i certificati in valuta estera espongono anche al cambio. Rendimenti "
        "indicati o passati non sono indicativi di quelli futuri. Prima di investire leggere il KID (documento contenente le informazioni "
        "chiave), il prospetto di base, le condizioni definitive e gli avvisi dell'emittente."]),
    ("Dati, calcoli e stime", [
        "I dati sono raccolti in modo automatico da fonti pubbliche due volte al giorno nei giorni di borsa e possono essere incompleti, in "
        "ritardo, non aggiornati o errati. I prezzi sono indicativi e non in tempo reale. Rendimenti, distanze dalla barriera, punteggi, settori "
        "e calendari sono calcoli del sito, non dati ufficiali.",
        "Le probabilità di tenuta della barriera sono stime statistiche basate su volatilità e correlazioni storiche: non sono previsioni, non "
        "considerano salti di mercato, rimborso anticipato né rischio emittente, e possono rivelarsi sbagliate. Il dettaglio è nella pagina "
        "<a href=\"/metodologia\">Metodologia</a>. In caso di differenza fanno fede solo i documenti e le quotazioni ufficiali dell'emittente e "
        "del mercato."]),
    ("Indipendenza e conflitti d'interesse", [
        "Il sito è indipendente: non è collegato né affiliato agli emittenti, ai mercati o ai fornitori di dati, non riceve da loro compensi, "
        "commissioni o altri vantaggi, non ospita pubblicità e non guadagna dalle operazioni di chi lo consulta. L'ordine dei certificati dipende "
        "solo dai criteri numerici indicati in ogni pagina.",
        "Chi cura il sito può detenere, a titolo personale, alcuni degli strumenti finanziari mostrati. Il sito è un progetto personale e non "
        "rappresenta né impegna alcun intermediario, banca o datore di lavoro."]),
    ("Fiscalità", [
        "Le indicazioni sulla tassazione sono generali, riferite alle persone fisiche residenti in Italia e alla normativa in vigore, che può "
        "cambiare. Il trattamento fiscale dipende dalla situazione di ciascuno: per il proprio caso sentire il commercialista o l'intermediario."]),
    ("Limitazione di responsabilità", [
        "Il sito è offerto «così com'è», senza garanzie di completezza, esattezza, aggiornamento o disponibilità. Nei limiti consentiti dalla "
        "legge, chi lo cura non risponde di perdite o danni derivanti dall'uso delle informazioni pubblicate o dall'impossibilità di usarle."]),
    ("A chi si rivolge", [
        "Il sito è in italiano e riguarda strumenti quotati sui mercati italiani; si rivolge a persone residenti in Italia. Non è destinato a "
        "soggetti residenti in Paesi nei quali la diffusione di queste informazioni richieda autorizzazioni, né a «US persons»."]),
    ("Fonti e marchi", [
        "Liste e prezzi: Borsa Italiana, Euronext e i siti pubblici degli emittenti (tra cui BNP Paribas, UniCredit, Intesa Sanpaolo, Vontobel, "
        "Leonteq, Marex, Citigroup, Société Générale). Prezzi storici dei sottostanti: Yahoo Finance. Nomi e marchi appartengono ai rispettivi "
        "titolari e sono citati solo per identificare gli strumenti.",
        "I dati restano di proprietà dei rispettivi titolari, che non hanno verificato né approvato il sito e non ne rispondono: sono riportati in "
        "misura limitata, a fini informativi e senza scopo di lucro, e vengono rimossi su richiesta dei titolari. Radar Certificati non è affiliato "
        "a nessuno dei marchi citati; nomi di prodotto come Cash Collect, Phoenix o Express sono usati in senso descrittivo e possono essere marchi "
        "registrati dei rispettivi emittenti."]),
    ("Citazioni e riuso dei dati", [
        "Si possono riusare, citando la fonte (Radar Certificati, radarcertificati.com), i calcoli del sito (distanze, settori, statistiche). "
        "Prezzi e quotazioni restano dei rispettivi titolari (emittenti, Borsa Italiana, Euronext), con le loro condizioni, e non sono concessi in "
        "licenza dal sito. Nulla può essere ripubblicato presentandolo come consulenza o raccomandazione d'investimento. L'API pubblica è fornita senza garanzie e può cambiare o "
        "essere sospesa in qualsiasi momento."]),
    ("Privacy e cookie", [
        "Il sito non usa cookie, non ha pubblicità né strumenti di profilazione, e non chiede registrazione. Per sapere quante pagine vengono "
        "viste usa un proprio contatore anonimo, senza cookie: per sapere quanti visitatori ci sono in un giorno usa un'impronta calcolata (hash) (non reversibile) di indirizzo e browser, che non viene mai salvata in chiaro e si cancella il giorno dopo. "
        "Il contatore tiene anche un elenco delle ultime 300 visite (ora, pagina, sito di provenienza, paese o città, tipo di dispositivo), senza indirizzo IP. Preferiti, profilo, "
        "tema e impostazioni restano solo nel browser di chi lo usa (memoria locale) e non vengono inviati a nessuno. Il sito è ospitato da "
        "Cloudflare, che tratta i dati tecnici delle connessioni (per esempio l'indirizzo IP) per erogarlo.",
        "Base giuridica: legittimo interesse a far funzionare il sito, proteggerlo e misurarne l'uso in forma aggregata (art. 6, par. 1, lett. f del "
        "Regolamento (UE) 2016/679). Non si raccolgono nomi, email né altri dati che identifichino chi naviga e nulla viene ceduto a terzi o usato "
        "per pubblicità. Chi ritiene che un suo dato sia trattato ha i diritti previsti dagli articoli 15-22 del Regolamento (accesso, cancellazione, "
        "opposizione) e può presentare reclamo al Garante per la protezione dei dati personali (garanteprivacy.it)."]),
    ("Legge applicabile e aggiornamenti", [
        "Queste note sono regolate dalla legge italiana e possono essere aggiornate in qualsiasi momento: fa fede la versione pubblicata, con la "
        f"data di ultimo aggiornamento indicata in questa pagina ({TODAY.strftime("%d/%m/%Y")}). Nessuna clausola limita i diritti "
        "inderogabili riconosciuti ai consumatori."]),
    ("Errori e segnalazioni", [
        "I dati sono raccolti in automatico e possono contenere errori, che vengono corretti appena individuati. In ogni caso fanno fede "
        "i documenti ufficiali dell'emittente e del mercato."]),
]


def legal():
    url = SITE + "/note-legali"
    body = ('<p class="crumbs"><a href="/">Radar Certificati</a> › Note legali</p><h1>Note legali e avvertenze</h1>'
            '<p class="lead">In breve: Radar Certificati mostra e ordina dati, non dà consigli. I certificati possono far perdere tutto il capitale '
            "investito; prima di decidere leggere sempre il KID e i documenti dell'emittente.</p>"
            + "".join(f"<h2>{esc(t)}</h2>" + "".join(f"<p>{x}</p>" for x in ps) for t, ps in LEGAL)
            + '<div class="btns"><a class="btn primary" href="/">Torna al radar</a><a class="btn" href="/metodologia">Metodologia e fonti</a></div>')
    (DOCS / "note-legali.html").write_text(page("Note legali e avvertenze | Radar Certificati",
        "Radar Certificati ha solo scopo informativo: non è consulenza né raccomandazione d'investimento. Rischi dei certificati, limiti dei dati, indipendenza, privacy.",
        url, body, [crumbs_ld("Note legali", url)]))


METHOD_NAMES = {"volatilita": "Volatilità", "correlazioni": "Correlazioni", "modello": "Modello", "barriera_a_scadenza": "Barriera osservata a scadenza",
                "barriera_continua": "Barriera continua", "solo_peggiore": "Quando è nota solo la distanza del peggiore", "limiti": "Limiti del modello",
                "aggiornamento": "Aggiornamento"}


def method(n, n_iss):
    meta = json.loads((DOCS / "api" / "v1" / "meta.json").read_text())
    url = SITE + "/metodologia"
    m = meta.get("methodology") or {}
    iss = sorted((meta.get("issuers") or {}).items(), key=lambda x: -x[1].get("certificates", 0))
    rows = "".join(f'<tr><td>{esc(k)}</td><td class="r">{v.get("certificates", 0)}</td><td class="r">{v.get("withPrice", 0)}</td>'
                   f'<td class="r">{v.get("withProbability", 0)}</td></tr>' for k, v in iss[:40])
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › Metodologia</p><h1>Metodologia e fonti dei dati</h1>'
            f'<p class="sub">Aggiornato il {OGGI}</p>'
            f'<p class="lead">Radar Certificati segue <b>{n} certificati di {n_iss} emittenti</b> quotati in Italia. Questa pagina spiega da dove vengono '
            'i dati, quando sono aggiornati e come sono calcolati distanza dalla barriera, rendimento e probabilità di tenuta, con i loro limiti.</p>'
            "<h2>Da dove vengono i dati</h2><p>Un programma legge due volte al giorno le pagine pubbliche degli emittenti (BNP Paribas, UniCredit, "
            "Vontobel, Leonteq, Marex, Société Générale, Citigroup, Intesa Sanpaolo e altri) e gli elenchi di Borsa Italiana, Euronext e Vorvel. Quando "
            "più fonti descrivono lo stesso certificato, i dati sono uniti e passano controlli di plausibilità: i valori incoerenti vengono scartati "
            "anziché mostrati. I prezzi storici dei sottostanti vengono da Yahoo Finance.</p>"
            f"<h2>Quando sono aggiornati</h2><p>{esc((meta.get('schedule') or {}).get('description') or '')} Ogni pagina riporta la data dell'ultimo "
            "aggiornamento. I prezzi non sono in tempo reale.</p>"
            "<h2>Distanza dalla barriera</h2><p>È la discesa percentuale che il sottostante peggiore può ancora subire prima di toccare la barriera "
            "capitale: (prezzo attuale − livello barriera) / prezzo attuale. Se è negativa, il sottostante è già sotto la barriera.</p>"
            "<h2>Cedola annua e rendimento</h2><p>La cedola annua è la somma delle cedole previste in un anno in percentuale del nominale, come "
            "dichiarata dall'emittente: è condizionata quando dipende dal livello trigger. Il rendimento a scadenza mostrato nel radar rapporta "
            "cedole future e rimborso al prezzo lettera di oggi, nell'ipotesi che tutte le cedole siano pagate e la barriera tenga: è uno scenario, "
            "non una promessa.</p>"
            "<h2>Probabilità di tenuta della barriera</h2><p>È la stima, con una simulazione Monte Carlo, della probabilità che a scadenza il capitale "
            "non sia intaccato dalla barriera.</p><dl class=\"def\">"
            + "".join(f"<dt>{esc(METHOD_NAMES.get(k, k))}</dt><dd>{esc(v)}</dd>" for k, v in m.items()) + "</dl>"
            "<p>È una stima statistica costruita sul passato: non è una previsione e può rivelarsi sbagliata.</p>"
            "<h2>Copertura per emittente</h2>"
            '<div class="tw"><table><thead><tr><th>Emittente</th><th class="r">Certificati</th><th class="r">Con prezzo</th><th class="r">Con probabilità</th></tr></thead><tbody>'
            + rows + "</tbody></table></div>"
            '<h2>Dati aperti</h2><p>Gli stessi dati sono disponibili in JSON: <a href="/api/v1/meta.json">metadati</a>, '
            '<a href="/api/v1/schema.json">descrizione dei campi</a>. Chi li riusa è pregato di citare la fonte.</p>' + WARN
            + '<div class="btns"><a class="btn primary" href="/">Cerca nel radar</a><a class="btn" href="/guida-certificati">Guida ai certificati</a></div>')
    (DOCS / "metodologia.html").write_text(page("Metodologia e fonti: come Radar Certificati calcola distanze, rendimenti e probabilità",
        f"Da dove vengono i dati di {n} certificati, quando sono aggiornati e come sono calcolati distanza dalla barriera, rendimento e probabilità di tenuta (Monte Carlo), con i limiti del modello.",
        url, body, [crumbs_ld("Metodologia", url)]))


def main():
    certs = [c for c in json.loads(CERTS.read_text())["certificates"] if ISIN_RE.match(c.get("isin") or "")]
    first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
    # raccolte già pubblicate: quelle che spariscono (unite, troppo piccole) diventano rimandi, per non dare 404
    old_hubs = {}
    try:
        old_hubs = json.loads((OUT / "hubs.json").read_text())
    except (OSError, ValueError):
        pass
    old_pages = {}
    for f in OUT.glob("*.html"):
        if f.stem == "index":
            continue
        txt = f.read_text(errors="ignore")
        m = re.search(r'http-equiv="refresh" content="0;url=([^"]+)"', txt)
        h = re.search(r"<h1>Certificati su ([^<]+)</h1>", txt)
        old_pages[f.stem] = ("to", html.unescape(m.group(1))) if m else ("name", html.unescape(h.group(1))) if h else (None, None)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    groups = {"issuers": [], "families": [], "unds": [], "sectors": [], "special": []}

    # emittenti
    by_iss = defaultdict(list)
    for c in certs:
        if c.get("issuer"):
            by_iss[c["issuer"]].append(c)
    hubs = {"issuers": {}, "families": [], "tickers": {}, "sectors": {}}
    full_lists = []
    for name, cs in sorted(by_iss.items(), key=lambda x: -len(x[1])):
        if len(cs) < MIN_UND or name.startswith(("Emittente n.d.", "codice ")):
            continue
        slug = "emittente-" + slugify(name)
        extra = ""
        if len(cs) > ROWS:  # la tabella mostra i primi ROWS: l'elenco completo porta a tutte le schede
            full_lists.append((slug, name, cs))
            extra = f'<p class="btns"><a class="btn" href="/certificati/{slug}-elenco">Elenco completo dei {len(cs)} certificati {esc(name)}</a></p>'
        groups["issuers"].append(hub(slug, f"Certificati {name}", f"emessi da {name}", cs, crumb=name, extra=extra))
        hubs["issuers"][name] = slug
    groups["combo"] = []
    famhub = {}

    # famiglie di prodotto
    for label, slug, rx in FAMILIES:
        cs = [c for c in certs if re.search(rx, f"{c.get('type') or ''} {c.get('callable') or ''} {c.get('typeMarket') or ''}", re.I)]
        if len(cs) < MIN_UND:
            continue
        h1 = f"Certificati {label}"
        short = label.split(" (")[0]
        fam = hub(slug, h1, label, cs, intro=FAMILY_TEXT.get(slug, ""), crumb=short.replace("a capitale ", "").replace("a leva", "leva"), fam=(short, slug))
        groups["families"].append(fam)
        famhub[slug] = (fam, cs)
        hubs["families"].append([label, slug, rx])
        # tipologia × emittente ("Cash Collect UniCredit"): le ricerche più frequenti dopo quelle per nome
        per = defaultdict(list)
        for c in cs:
            if c.get("issuer") in hubs["issuers"]:
                per[c["issuer"]].append(c)
        for name, ics in sorted(per.items(), key=lambda x: -len(x[1])):
            if len(ics) >= MIN_COMBO and len(ics) < len(by_iss[name]):
                groups["combo"].append(hub(f"{slug}-{slugify(name)}", f"Certificati {short} {name}", f"{short} di {name}", ics,
                                           intro=FAMILY_TEXT.get(slug, ""), crumb=f"{short.replace('a capitale ', '').replace('a leva', 'leva')} {name}", fam=(short, slug),
                                           parents=[fam, {"slug": hubs["issuers"][name], "name": f"Tutti i certificati {name}"}]))

    # sottostanti (per ticker: "UNICREDIT", "UniCredit SpA" e "UCG" sono lo stesso titolo)
    by_t, names = defaultdict(dict), defaultdict(list)
    for c in certs:
        for u in c.get("underlyingsRisk") or []:
            if u.get("ticker"):
                by_t[u["ticker"]][c["isin"]] = c
                names[u["ticker"]].append(u.get("name"))
    # stesso titolo con più ticker (borse diverse) o nomi troncati ("...Paschi di Sien"): si uniscono per inizio del nome
    merged, tick_of = {}, {}
    for t, cs in sorted(by_t.items(), key=lambda x: -len(x[1])):
        key = slugify(ALIAS.get(t) or und_name(names[t])).replace("-", "")[:22]  # "Euro Stoxx 50" e "Eurostoxx50" sono lo stesso indice
        g = merged.setdefault(key, {"certs": {}, "names": [], "tickers": []})
        g["certs"].update(cs)
        g["names"] += names[t]
        g["tickers"].append(t)
    used = set()
    combo_fams = [famhub[f[1]] for f in FAMILIES[:2] if f[1] in famhub]  # Cash Collect, Phoenix
    groups["combo_und"], groups["combo_sec"] = [], []
    for key, g in sorted(merged.items(), key=lambda x: -len(x[1]["certs"])):
        if len(g["certs"]) < MIN_SOTT:
            continue
        name = next((ALIAS[t] for t in g["tickers"] if t in ALIAS), None) or und_name(g["names"])
        slug = "su-" + slugify(name)
        if slug in used:
            slug += "-" + slugify(g["tickers"][0])
        used.add(slug)
        uh = hub(slug, f"Certificati su {name}", f"su {name}", list(g["certs"].values()), crumb=name)
        groups["unds"].append(uh)
        for t in g["tickers"]:
            hubs["tickers"][t] = slug
        # tipologia × sottostante ("Cash Collect su Intesa Sanpaolo")
        for fam, fcs in combo_fams:
            fset = {c["isin"] for c in fcs}
            ucs = [c for i, c in g["certs"].items() if i in fset]
            if len(ucs) >= MIN_COMBO and len(ucs) < len(g["certs"]):
                short = fam["name"].removeprefix("Certificati ")
                groups["combo_und"].append(hub(f"{fam['slug']}-su-{slug[3:]}", f"Certificati {short} su {name}", f"{short} su {name}", ucs,
                                               intro=FAMILY_TEXT.get(fam["slug"], ""), crumb=f"{short} {name}", fam=(short, fam["slug"]),
                                               parents=[uh, fam]))

    # settori
    by_s = defaultdict(list)
    for c in certs:
        if c.get("sector") and c["sector"] != "Misto":
            by_s[c["sector"]].append(c)
    for s, cs in sorted(by_s.items(), key=lambda x: -len(x[1])):
        if len(cs) < MIN_UND:
            continue
        slug = "settore-" + slugify(s)
        sh = hub(slug, f"Certificati settore {s}", f"sul settore {s}", cs)
        groups["sectors"].append(sh)
        hubs["sectors"][s] = slug
        # tipologia × settore ("certificati bancari Cash Collect")
        for fam, fcs in combo_fams:
            fset = {c["isin"] for c in fcs}
            scs = [c for c in cs if c["isin"] in fset]
            short = fam["name"].removeprefix("Certificati ")
            if len(scs) >= MIN_COMBO and len(scs) < len(cs):
                h1 = {"Banche": f"Certificati bancari {short}", "Indici": f"Certificati {short} su indici"}.get(s, f"Certificati {short} settore {s}")
                groups["combo_sec"].append(hub(f"{fam['slug']}-{slugify(s)}", h1, f"{short} del settore {s}", scs,
                                               intro=FAMILY_TEXT.get(fam["slug"], ""), fam=(short, fam["slug"]), parents=[sh, fam]))

    # liste speciali
    soon = (TODAY + timedelta(days=180)).isoformat()
    sp = groups["special"]
    sp.append(hub("cedole-piu-alte", "Certificati con le cedole più alte", "con le cedole più alte (barriera ad almeno il 25%, scadenza oltre 6 mesi)",
                  [c for c in certs if c.get("couponPa") and (c.get("distBarrier") or -1) >= 25 and (c.get("maturity") or "") >= soon],
                  intro="Ordinamento per cedola annua dei certificati con il sottostante peggiore ad almeno il 25% dalla barriera e scadenza oltre 6 mesi. Non è una raccomandazione: a cedole più alte corrispondono rischi più alti."))
    sp.append(hub("difensivi", "Certificati con barriera lontana e cedola", "con barriera lontana (peggiore ad almeno il 40% dalla barriera)",
                  [c for c in certs if c.get("couponPa") and (c.get("distBarrier") or -1) >= 40],
                  intro="Certificati a cedola con il sottostante peggiore ad almeno il 40% sopra la barriera capitale: un margine ampio prima della barriera, che però non elimina il rischio di perdere il capitale né il rischio emittente."))
    sp.append(hub("cedola-mensile", "Certificati con cedola mensile", "con cedola mensile", [c for c in certs if c.get("freq") == "1m"], crumb="mensile"))
    sp.append(hub("cedola-mensile-alta", "Certificati con cedola mensile dal 10% annuo in su", "con cedola mensile dal 10% annuo in su (peggiore ad almeno il 20% dalla barriera)",
                  [c for c in certs if c.get("freq") == "1m" and (c.get("couponPa") or 0) >= 10 and (c.get("distBarrier") or -1) >= 20],
                  intro="Certificati con cedola mensile pari ad almeno il 10% annuo e il sottostante peggiore ad almeno il 20% sopra la barriera, ordinati per cedola. "
                        "Cedole più alte significano rischi più alti: sottostanti più volatili, barriere più vicine nel tempo, rischio emittente."))
    prot = re.compile(dict((f[1], f[2]) for f in FAMILIES)["capitale-protetto"], re.I)
    # per paese delle azioni sottostanti (dal ticker: .MI Milano, senza suffisso Stati Uniti, ecc.); solo certificati con tutti i sottostanti azioni di quell'area
    def area(c):
        ts = [u.get("ticker") for u in (c.get("underlyingsRisk") or [])]
        if not ts or not all(t and not t.startswith("^") and "=" not in t and "-" not in t for t in ts):
            return None
        suf = {t.rsplit(".", 1)[1] if "." in t else "US" for t in ts}
        if suf == {"MI"}: return "it"
        if suf == {"US"}: return "us"
        if suf <= {"MI", "DE", "PA", "AS", "MC", "BR", "LS", "HE", "VI", "IR", "F"}: return "eu"
        return None
    for key, slug, h1, what, intro in [
        ("it", "su-azioni-italiane", "Certificati su azioni italiane", "su azioni italiane (Piazza Affari)",
         "Certificati con sottostanti soltanto azioni quotate a Piazza Affari (Enel, ENI, Intesa Sanpaolo, UniCredit, Stellantis, Leonardo e altre), ordinati per cedola. "),
        ("us", "su-azioni-americane", "Certificati su azioni americane", "su azioni americane (Stati Uniti)",
         "Certificati con sottostanti soltanto azioni quotate negli Stati Uniti (tecnologia, banche, farmaceutica e altre), ordinati per cedola. "
         "Anche se il certificato è in euro, il sottostante si muove in dollari: conta la clausola quanto, se c'è. "),
        ("eu", "su-azioni-europee", "Certificati su azioni europee dell'area euro", "su azioni dell'area euro",
         "Certificati con sottostanti soltanto azioni quotate nelle borse dell'area euro (Milano, Francoforte, Parigi, Amsterdam, Madrid e altre), ordinati per cedola. ")]:
        sp.append(hub(slug, h1, what, [c for c in certs if area(c) == key or (key == "eu" and area(c) == "it")],
                      intro=intro + "Con più sottostanti conta di solito il peggiore: più azioni nel paniere significano più probabilità che una scenda sotto la barriera."))
    for lv in (8, 10, 12):
        dal = "dall'" if lv == 8 else "dal "
        sp.append(hub(f"cedola-dal-{lv}-per-cento", f"Certificati con cedola {dal}{lv}% annuo in su", f"con cedola {dal}{lv}% annuo in su",
                      [c for c in certs if c.get("freq") and (c.get("couponPa") or 0) >= lv and not c.get("belowBarrier") and (c.get("distBarrier") is None or c["distBarrier"] >= 0)],
                      intro=f"Certificati con cedola periodica pari ad almeno il {lv}% annuo e sottostante peggiore oggi sopra la barriera, ordinati per cedola. "
                            "La cedola è lorda e quasi sempre condizionata: si incassa solo se il sottostante peggiore resta sopra il trigger. "
                            "Cedole più alte significano rischi più alti: sottostanti più volatili, barriere più vicine, rischio emittente."))
    sp.append(hub("capitale-protetto-con-cedola", "Certificati a capitale protetto con cedola", "a capitale protetto con cedola",
                  [c for c in certs if c.get("couponPa") and c.get("freq") and prot.search(f"{c.get('type') or ''} {c.get('callable') or ''} {c.get('typeMarket') or ''}")],
                  intro="Certificati della famiglia a capitale protetto che prevedono anche una cedola. La protezione vale a scadenza, nella misura "
                        "indicata dall'emittente (non sempre il 100%), e dipende dalla solidità dell'emittente: prima della scadenza il prezzo può scendere."))
    sp.append(hub("sotto-barriera", "Certificati con sottostante sotto la barriera", "con il sottostante peggiore sotto la barriera",
                  [c for c in certs if c.get("distBarrier") is not None and -100 <= c["distBarrier"] < 0 and (c.get("barrierPct") or 0) < 100
                   and not prot.search(f"{c.get('type') or ''} {c.get('callable') or ''} {c.get('typeMarket') or ''}")
                   and not re.search(r"reverse|shark", c.get("type") or "", re.I)],
                  sort=lambda cs: sorted(cs, key=lambda c: -c["distBarrier"]), order="per distanza dalla barriera, dalla più piccola",
                  intro="Certificati in cui il sottostante peggiore oggi quota sotto la barriera capitale. Con barriera a scadenza conta solo l'ultimo giorno; "
                        "con barriera continua il tocco è definitivo e il rimborso a scadenza dipende dal sottostante peggiore (di solito al massimo il nominale). Le cedole condizionate si "
                        "fermano finché il peggiore resta sotto il trigger."))
    sp.append(hub("effetto-memoria", "Certificati con effetto memoria", "con effetto memoria", [c for c in certs if c.get("memory")],
                  intro="Con l'effetto memoria le cedole non pagate in una data di osservazione vengono recuperate alla prima data successiva in cui la condizione è rispettata."))
    sp.append(hub("barriera-bassa", "Certificati con barriera bassa", "con barriera capitale al 40% o meno",
                  [c for c in certs if c.get("couponPa") and c.get("barrierPct") and c["barrierPct"] <= 40],
                  intro="Certificati a cedola con la barriera capitale fissata al 40% del valore iniziale o più in basso: il sottostante deve più che dimezzarsi prima che il capitale sia a rischio. La barriera bassa riduce il rischio, non lo elimina."))
    sp.append(hub("sotto-la-pari", "Certificati sotto la pari", "sotto la pari (prezzo lettera sotto il nominale, barriera non toccata)",
                  [c for c in certs if c.get("couponPa") and c.get("ask") and c.get("nominal") and c.get("currency") == "EUR"
                   and 0.5 * c["nominal"] <= c["ask"] < c["nominal"] and (c.get("distBarrier") or -1) > 0],
                  intro="Certificati a cedola che oggi quotano in lettera sotto il valore nominale (tra il 50% e il 100%), con il sottostante peggiore ancora sopra la barriera. Un prezzo sotto la pari alza il rendimento potenziale a scadenza, ma di solito indica che il mercato vede più rischio: sottostanti scesi, barriera più vicina o cedole a rischio."))
    sp.append(hub("cedola-trimestrale", "Certificati con cedola trimestrale", "con cedola trimestrale", [c for c in certs if c.get("freq") == "3m"], crumb="trimestrale"))
    sp.append(hub("cedola-annuale", "Certificati con cedola annuale o semestrale", "con cedola annuale o semestrale",
                  [c for c in certs if c.get("freq") in ("12m", "6m")], crumb="annuale o semestrale"))
    sp.append(hub("certificati-in-dollari", "Certificati in dollari USA", "in dollari USA",
                  [c for c in certs if c.get("currency") == "USD"],
                  intro="Certificati denominati in dollari USA: oltre ai rischi del certificato, chi investe in euro è esposto al cambio euro/dollaro, che può aumentare o ridurre il risultato."))
    sp.append(hub("singolo-sottostante", "Certificati su un solo sottostante", "su un solo sottostante (non worst of)",
                  [c for c in certs if c.get("couponPa") and len(c.get("underlyings") or []) == 1],
                  intro="Certificati a cedola legati a un solo titolo o indice: non c'è il meccanismo «worst of», in cui conta il sottostante che va peggio in un paniere."))
    sp.append(hub("barriera-europea", "Certificati con barriera europea (a scadenza)", "con barriera osservata solo a scadenza",
                  [c for c in certs if c.get("barrierType") == "scadenza"],
                  intro="Con la barriera europea conta solo il valore del sottostante alla data di valutazione finale: le discese intermedie non fanno perdere la protezione, che però si perde se a scadenza il sottostante è sotto la barriera. Con la barriera continua, invece, basta toccarla una volta in qualsiasi momento."))
    sp.append(hub("richiamabili-emittente", "Certificati richiamabili dall'emittente (softcallable)", "richiamabili a discrezione dell'emittente",
                  [c for c in certs if c.get("callable") in ("Softcallable", "Callable emittente", "Low Strike Softcallable")],
                  intro="In questi certificati è l'emittente a poter decidere il rimborso anticipato del nominale, di solito quando gli conviene: il flusso di cedole può quindi interrompersi prima della scadenza."))
    soon30 = (TODAY + timedelta(days=30)).isoformat()
    sp.append(hub("prossimi-autocall", "Certificati con data di autocall nei prossimi 30 giorni", "con data di possibile rimborso anticipato nei prossimi 30 giorni",
                  [c for c in certs if TODAY.isoformat() <= (c.get("nextCallDate") or "") <= soon30], order="per data di autocall",
                  sort=lambda cs: sorted(cs, key=lambda c: c.get("nextCallDate") or ""),
                  intro="Certificati che hanno una data di osservazione per il rimborso anticipato (autocall) nei prossimi 30 giorni. Il rimborso avviene solo se il sottostante è al livello richiesto in quella data."))
    for yr in range(TODAY.year, TODAY.year + 4):
        sp.append(hub(f"scadenza-{yr}", f"Certificati in scadenza nel {yr}", f"in scadenza nel {yr}",
                      [c for c in certs if (c.get("maturity") or "")[:4] == str(yr) and (c.get("maturity") or "") >= TODAY.isoformat()],
                      order="per data di scadenza", sort=lambda cs: sorted(cs, key=lambda c: c.get("maturity") or ""), crumb=f"scadenza {yr}"))
    for mk, sl in (("SeDeX", "mercato-sedex"), ("Cert-X", "mercato-cert-x")):
        sp.append(hub(sl, f"Certificati quotati su {mk}", f"quotati su {mk}", [c for c in certs if c.get("market") == mk], crumb=mk))
    end = (TODAY + timedelta(days=180)).isoformat()
    sp.append(hub("in-scadenza", "Certificati in scadenza nei prossimi 6 mesi", f"in scadenza entro il {day(end)}",
                  [c for c in certs if TODAY.isoformat() <= (c.get("maturity") or "") <= end], order="per data di scadenza",
                  sort=lambda cs: sorted(cs, key=lambda c: c["maturity"]),
                  intro="Certificati che arrivano a scadenza nei prossimi sei mesi, dal più vicino. A ridosso della scadenza conta soprattutto la distanza del sottostante peggiore dalla barriera."))
    # durata: le ricerche «certificati a 1 / 2 / 3 anni»
    def yrs_left(c):
        m = c.get("maturity") or ""
        return (date.fromisoformat(m[:10]) - TODAY).days / 365.25 if m and m < "2090" else None
    for slug, h1, what, lo, hi, intro in [
        ("scadenza-1-anno", "Certificati con scadenza entro 1 anno", "con scadenza entro 1 anno", 0, 1,
         "Certificati a cedola che scadono entro dodici mesi: orizzonte breve, con la distanza del peggiore dalla barriera che conta più di tutto."),
        ("scadenza-2-anni", "Certificati a 2 anni", "con scadenza tra 1 e 2 anni", 1, 2,
         "Certificati a cedola con scadenza tra uno e due anni da oggi."),
        ("scadenza-3-anni", "Certificati a 3 anni", "con scadenza tra 2 e 3 anni", 2, 3,
         "Certificati a cedola con scadenza tra due e tre anni da oggi."),
        ("scadenza-oltre-3-anni", "Certificati oltre 3 anni", "con scadenza oltre 3 anni", 3, 99,
         "Certificati a cedola con scadenza oltre tre anni da oggi (esclusi gli open end)."),
    ]:
        rng = ("" if lo == 0 else f"&matmin={lo}") + ("" if hi == 99 else f"&mat={hi}")
        sp.append(hub(slug, h1, what, [c for c in certs if c.get("couponPa") and (y := yrs_left(c)) is not None and lo < y <= hi],
                      intro=intro + " Nel radar si filtrano con la scelta «Durata».", radar=f"/#p=bilanciato&cpn=1&illiq=1{rng}"))
    cal = (TODAY + timedelta(days=30)).isoformat()
    sp.append(hub("prossime-cedole", "Calendario cedole dei certificati", "con data cedola nei prossimi 30 giorni",
                  [c for c in certs if TODAY.isoformat() <= (c.get("nextCouponDate") or "") <= cal], order="per data della prossima cedola",
                  sort=lambda cs: sorted(cs, key=lambda c: (c["nextCouponDate"], -(c.get("couponPa") or 0))),
                  col=("Prossima cedola", lambda c: day(c.get("nextCouponDate"))),
                  intro="Certificati con una data cedola nei prossimi 30 giorni, in ordine di data. La cedola condizionata è pagata solo se alla data di osservazione i sottostanti rispettano il livello trigger; le date sono quelle comunicate dagli emittenti e vanno verificate sui loro avvisi."))
    # il primo giorno dell'archivio (e i caricamenti in blocco) non sono nuove emissioni
    bulk = [d for d, n in Counter(first.values()).items() if n > 500]
    recent = max([(TODAY - timedelta(days=30)).isoformat()] + [(date.fromisoformat(d) + timedelta(days=1)).isoformat() for d in bulk])
    new = [c for c in certs if first.get(c["isin"], "") >= recent]
    if len(new) >= MIN_UND:
        sp.append(hub("nuove-emissioni", "Nuove emissioni di certificati", "comparsi negli ultimi 30 giorni", new,
                      sort=lambda cs: sorted(cs, key=lambda c: first.get(c["isin"], ""), reverse=True),
                      intro="Certificati comparsi sul mercato italiano negli ultimi 30 giorni, dal più recente."))

    # elenchi completi per emittente: un link a ogni scheda (anche quelle oltre le prime righe delle tabelle)
    elenchi = []
    for slug, name, cs in full_lists:
        cs = sorted(cs, key=lambda c: (c.get("maturity") or "9999", c["isin"]))
        li = "".join(f'<li><a href="/certificato/{c["isin"]}">{c["isin"]}</a> {esc(c.get("type") or "")} · '
                     f'{esc(", ".join((c.get("underlyings") or [])[:3]))}{" · scad. " + day(c["maturity"]) if c.get("maturity") else ""}</li>' for c in cs)
        body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › <a href="/certificati/">Raccolte</a> › <a href="/certificati/{slug}">{esc(name)}</a> › Elenco</p>'
                f'<h1>Tutti i certificati {esc(name)}: elenco completo</h1><p class="lead">I {len(cs)} certificati emessi da {esc(name)} seguiti dal radar, '
                f'in ordine di scadenza, con il link alla scheda di ciascuno. Per confrontarli con filtri e ordinamenti: <a href="/certificati/{slug}">raccolta {esc(name)}</a> '
                'o il <a href="/">radar</a>.</p>' + SHORTWARN + f'<ul class="isinlist">{li}</ul>')
        (OUT / f"{slug}-elenco.html").write_text(page(f"Tutti i certificati {name}: elenco completo ({len(cs)})",
            f"Elenco completo dei {len(cs)} certificati d'investimento emessi da {name} quotati in Italia, con ISIN, tipologia, sottostanti e scadenza.",
            f"{SITE}/certificati/{slug}-elenco", body))
        elenchi.append({"slug": f"{slug}-elenco", "name": f"Elenco {name}", "n": len(cs)})

    flush(groups)
    HUBC["__all__"] = certs
    en_urls = english.write(DOCS, groups, HUBC, EMAP, TODAY)
    groups["elenchi"] = elenchi
    redirects(old_hubs, old_pages, hubs)
    hubs["special"] = sorted(h["slug"] for h in groups.get("special", []))  # liste tematiche: la scheda collega solo quelle che esistono
    (OUT / "hubs.json").write_text(json.dumps(hubs, ensure_ascii=False, separators=(",", ":")))

    # indice delle raccolte
    def lst(items, cls="tags"):
        return f'<ul class="{cls}">' + "".join(f'<li><a href="/certificati/{i["slug"]}">{esc(i["name"])}</a> <small>{i["n"]}</small></li>' for i in items) + "</ul>"
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › Raccolte</p><h1>Tutti i certificati d\'investimento quotati in Italia</h1>'
            f'<p class="lead">{len(certs)} certificati di {len(by_iss)} emittenti, raggruppati per emittente, sottostante, tipologia e settore. '
            'Ogni raccolta mostra cedole, barriere, distanza dalla barriera, scadenze e probabilità stimata di tenuta; ogni certificato ha la sua scheda.</p>'
            '<div class="btns"><a class="btn primary" href="/">Cerca e filtra nel radar</a><a class="btn" href="/statistiche/">Statistiche del mercato</a><a class="btn" href="/guida-certificati">Guida ai certificati</a></div>'
            + WARN + "<h2>Liste</h2>" + lst(sp) + "<h2>Per tipologia</h2>" + lst(groups["families"]) + "<h2>Per emittente</h2>" + lst(groups["issuers"])
            + "<h2>Per tipologia ed emittente</h2>" + lst(sorted(groups["combo"], key=lambda h: -h["n"]))
            + "<h2>Per tipologia e sottostante</h2>" + lst(sorted(groups["combo_und"], key=lambda h: -h["n"]))
            + "<h2>Per settore</h2>" + lst(groups["sectors"]) + "<h2>Per tipologia e settore</h2>" + lst(sorted(groups["combo_sec"], key=lambda h: -h["n"])) + "<h2>Per sottostante</h2>" + lst(groups["unds"], "cols"))
    (OUT / "index.html").write_text(page(f"Certificati d'investimento: {len(certs)} certificati per emittente, sottostante e tipologia | Radar Certificati",
                                         f"Elenco dei {len(certs)} certificati quotati in Italia per emittente, sottostante, tipologia (Cash Collect, Phoenix, Express, Credit Linked...) e settore.",
                                         SITE + "/certificati/", body,
                                         [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Raccolte di certificati d'investimento",
                                           "url": SITE + "/certificati/", "inLanguage": "it-IT", "isPartOf": {"@type": "WebSite", "name": "Radar Certificati", "url": SITE + "/"},
                                           "mainEntity": {"@type": "ItemList", "numberOfItems": len(groups["families"]) + len(groups["issuers"]),
                                                          "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": h["name"], "url": f"{SITE}/certificati/{h['slug']}"}
                                                                              for i, h in enumerate(groups["families"] + groups["issuers"])]}},
                                          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                                              {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
                                              {"@type": "ListItem", "position": 2, "name": "Raccolte", "item": SITE + "/certificati/"}]}]))

    # feed RSS: nuove emissioni (aggregatori, lettori RSS, assistenti IA)
    from email.utils import format_datetime
    from datetime import datetime as _dt, time as _tm
    from zoneinfo import ZoneInfo as _Z
    feed_new = sorted([c for c in certs if first.get(c["isin"], "") >= (TODAY - timedelta(days=30)).isoformat()],
                      key=lambda c: (first.get(c["isin"], ""), c["isin"]), reverse=True)[:60]
    def rdate(d):
        return format_datetime(_dt.combine(date.fromisoformat(d), _tm(9, 35), tzinfo=_Z("Europe/Rome")))
    items = []
    for c in feed_new:
        u = ", ".join((c.get("underlyings") or [])[:4]) or "sottostante n.d."
        bits = [f"cedola annua {pct(c['couponPa'])}" if c.get("couponPa") else "", f"barriera {pct(c['barrierPct'], 0)}" if c.get("barrierPct") else "",
                f"scadenza {day(c['maturity'])}" if c.get("maturity") else ""]
        desc = f"{c.get('type') or 'Certificato'} di {c.get('issuer') or 'emittente n.d.'} su {u}: " + ", ".join(b for b in bits if b) + ". Dati indicativi, non è una raccomandazione."
        items.append(f"<item><title>{esc(c['isin'])} · {esc(c.get('type') or 'Certificato')} su {esc(u)} ({esc(c.get('issuer') or '')})</title>"
                     f"<link>{SITE}/certificato/{c['isin']}</link><guid isPermaLink=\"true\">{SITE}/certificato/{c['isin']}</guid>"
                     f"<pubDate>{rdate(first.get(c['isin']) or TODAY.isoformat())}</pubDate><description>{esc(desc)}</description></item>")
    (DOCS / "feed.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f'<title>Radar Certificati · nuove emissioni di certificati</title><link>{SITE}/certificati/nuove-emissioni</link>'
        f'<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/><language>it-IT</language>'
        '<description>Certificati d\'investimento comparsi sul mercato italiano negli ultimi 30 giorni. Informazione automatica da fonti pubbliche, non è consulenza né raccomandazione.</description>'
        f'<lastBuildDate>{format_datetime(_dt.now(_Z("Europe/Rome")))}</lastBuildDate>' + "".join(items) + "</channel></rss>\n")

    live = [c for c in certs if not c.get("expired")]
    # pagina «tutto gratis»: cosa offre il radar senza registrazione né abbonamento
    feats = [("Screener di tutto il mercato", f"{len(live)} certificati quotati su SeDeX e Cert-X, con filtri per cedola, barriera, distanza, scadenza (1, 2, 3 anni), emittente, sottostante e settore."),
             ("Distanza dalla barriera e probabilità stimata", "Per ogni certificato, aggiornate ogni giorno di borsa, con il sottostante peggiore indicato."),
             ("Scenari a scadenza", "Quanto rimborserebbe il certificato se il sottostante peggiore scendesse o salisse, rispetto al prezzo di oggi."),
             ("Calendario cedole e rimborsi anticipati", "Le prossime date di cedola e di osservazione autocall, con i livelli di rimborso."),
             ("Portafoglio personale", "Si incolla l'elenco del dossier della banca e il radar trova da solo gli ISIN: cedole attese, esposizione per emittente, sottostante e settore. Nessun limite di certificati o di tempo, i dati restano sul dispositivo."),
             ("Confronto fianco a fianco", "Fino a quattro certificati affiancati: cedola, barriera, distanza, scadenza, emittente."),
             ("Certificati simili", "In ogni scheda, gli altri certificati sugli stessi sottostanti."),
             ("Esportazione in Excel e dati aperti", "Ogni ricerca si scarica in Excel; tutto il mercato in CSV e via API gratuita."),
             ("Resoconto settimanale e statistiche", "Nuove emissioni, emittenti più attivi, cedole e barriere del mercato, ogni settimana."),
             ("Guida e glossario", "Le regole dei certificati spiegate in parole semplici, con le domande più cercate.")]
    gbody = ('<p class="crumbs"><a href="/">Radar Certificati</a> › Tutto gratis</p><h1>Tutto gratis, senza registrazione</h1>'
             '<p class="lead">Radar Certificati è gratuito: niente account, niente abbonamenti, niente funzioni a pagamento, niente cookie di profilazione. '
             'Nessuna funzione è riservata.</p>'
             + "".join(f"<h2>{esc(t)}</h2><p>{esc(d)}</p>" for t, d in feats)
             + '<div class="btns"><a class="btn primary" href="/">Apri il radar</a><a class="btn" href="/guida-certificati">Guida ai certificati</a></div>'
             '<p class="note">Il sito è un servizio informativo indipendente, non collegato agli emittenti e non offre consulenza: le informazioni non sono raccomandazioni. '
             '<a href="/note-legali">Note legali</a> · <a href="/metodologia">Metodologia</a></p>')
    (DOCS / "gratis.html").write_text(page("Screener certificati gratis, senza registrazione | Radar Certificati",
        f"Screener gratuito di {len(live)} certificati quotati in Italia: distanza dalla barriera, scenari, calendario cedole, portafoglio e confronto. Senza registrazione né abbonamento.",
        SITE + "/gratis", gbody,
        [{"@context": "https://schema.org", "@type": "WebApplication", "name": "Radar Certificati", "url": SITE + "/", "applicationCategory": "FinanceApplication",
          "operatingSystem": "Web", "inLanguage": "it-IT", "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
          "featureList": [t for t, _ in feats]}]))

    # dati aperti: CSV di tutti i certificati + pagina con la descrizione (Google Dataset Search)
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = [("isin", "ISIN"), ("issuer", "Emittente"), ("type", "Tipologia"), ("underlyings", "Sottostanti"), ("couponPa", "Cedola annua %"),
            ("freq", "Frequenza cedola"), ("memory", "Effetto memoria"), ("barrierPct", "Barriera %"), ("barrierType", "Tipo barriera"),
            ("distBarrier", "Distanza dalla barriera %"), ("maturity", "Scadenza"), ("market", "Mercato"), ("currency", "Valuta"), ("sector", "Settore")]
    w.writerow([c[1] for c in cols] + ["Scheda"])
    live = [c for c in certs if not c.get("expired")]
    for c in live:
        row = []
        for k, _ in cols:
            v = c.get(k)
            row.append("; ".join(v) if isinstance(v, list) else ("sì" if v is True else "no" if v is False else "" if v is None else v))
        w.writerow(row + [f"{SITE}/certificato/{c['isin']}"])
    (DOCS / "data" / "dataset").mkdir(parents=True, exist_ok=True)
    (DOCS / "data" / "dataset" / "certificati.csv").write_text(buf.getvalue(), encoding="utf-8")
    dbody = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › Dati aperti</p><h1>Dati aperti sui certificati quotati in Italia</h1>'
             f'<p class="lead">Al {TODAY.strftime("%d/%m/%Y")} il file contiene {len(live)} certificati d\'investimento quotati in Italia, con emittente, tipologia, '
             'sottostanti, cedola, barriera, distanza dalla barriera, scadenza e mercato. Si aggiorna ogni giorno di borsa insieme al radar.</p>'
             '<div class="btns"><a class="btn primary" href="/data/dataset/certificati.csv" download>Scarica il CSV</a>'
             '<a class="btn" href="/api/v1/meta.json">API JSON</a><a class="btn" href="/data/stats-history.json">Storico delle statistiche</a></div>'
             '<h2>Cosa contiene</h2><div class="tw"><table><thead><tr><th>Colonna</th></tr></thead><tbody>'
             + "".join(f"<tr><td>{esc(c[1])}</td></tr>" for c in cols) + '<tr><td>Scheda (link alla pagina del certificato)</td></tr></tbody></table></div>'
             '<h2>API pubblica</h2><p>Per chi sviluppa: <code>/api/v1/certificates.json</code> (tutti i certificati), <code>/api/v1/isin/&lt;gruppo&gt;.json</code> '
             '(dettaglio e storico prezzi), <code>/api/v1/underlyings.json</code>, descrizione dei campi in <a href="/api/v1/schema.json">schema.json</a> '
             'e <a href="/api/v1/meta.json">meta.json</a>. Esempio: <code>curl -s https://radarcertificati.com/api/v1/meta.json</code>. '
             'L\'API è gratuita, senza chiave e senza garanzie: può cambiare o essere sospesa.</p>'
             '<h2>Come citare e riusare</h2><p>Si possono riusare, citando la fonte («Radar Certificati, dati al ' + TODAY.strftime("%d/%m/%Y")
             + ', radarcertificati.com»), i calcoli del sito (distanze, settori, statistiche). Prezzi e quotazioni restano dei rispettivi titolari '
             '(emittenti, Borsa Italiana, Euronext), con le loro condizioni, e non sono concessi in licenza dal sito. Nulla può essere ripubblicato '
             'presentandolo come consulenza o raccomandazione. Dati indicativi, possono contenere errori: fanno fede i documenti ufficiali. '
             '<a href="/metodologia">Metodologia</a> · <a href="/note-legali">Note legali</a></p>')
    (DOCS / "dati-aperti.html").write_text(page("Dati aperti sui certificati quotati in Italia (CSV e API) | Radar Certificati",
        f"Scarica gratis i dati di {len(live)} certificati quotati in Italia in CSV o via API: emittente, sottostanti, cedola, barriera, scadenza. Aggiornati ogni giorno.",
        SITE + "/dati-aperti", dbody,
        [{"@context": "https://schema.org", "@type": "Dataset", "name": "Certificati d'investimento quotati in Italia",
          "description": f"Elenco giornaliero di {len(live)} certificati d'investimento quotati in Italia (SeDeX, Cert-X/EuroTLX) con emittente, tipologia, sottostanti, cedola, barriera, distanza dalla barriera, scadenza e mercato.",
          "url": SITE + "/dati-aperti", "inLanguage": "it-IT", "dateModified": TODAY.isoformat(), "temporalCoverage": TODAY.isoformat(),
          "spatialCoverage": "Italia", "isAccessibleForFree": True, "keywords": ["certificati", "certificates", "SeDeX", "Cert-X", "cash collect", "phoenix"],
          "creator": {"@type": "Organization", "name": "Radar Certificati", "url": SITE + "/"},
          "license": SITE + "/note-legali", "usageInfo": SITE + "/dati-aperti",
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": SITE + "/data/dataset/certificati.csv"},
                           {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": SITE + "/api/v1/certificates.json"}]},
         {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
             {"@type": "ListItem", "position": 2, "name": "Dati aperti", "item": SITE + "/dati-aperti"}]}]))

    # statistiche del mercato (docs/statistiche/)
    import statistiche
    spages = statistiche.main(certs, first, groups, hubs)
    LP = statistiche.LAST
    import settimana
    wpages = settimana.main(certs, first)
    # glossario dei certificati (docs/glossario/)
    import glossario
    gpages = glossario.main()

    # sitemap: pagine fisse, raccolte, statistiche, schede
    allh = [h for g in groups.values() for h in g]
    # lastmod delle pagine generate: cambia solo se cambia il contenuto (impronta del file senza le date del giorno)
    lmf = DOCS / "data" / "lastmod.json"
    try:
        lmold = json.loads(lmf.read_text())
    except (OSError, ValueError):
        lmold = {}
    lmnew = {}

    def lm(u):
        rel = u.removeprefix(SITE)
        f = DOCS / (rel.lstrip("/") + "index.html" if rel.endswith("/") else rel.lstrip("/") + ".html")
        if not f.exists():
            return TODAY.isoformat()
        txt = re.sub(r"\d{4}-\d{2}-\d{2}(T[\d:.+Z-]+)?|\d{1,2}/\d{1,2}/\d{4}", "", f.read_text(errors="ignore"))
        h = hashlib.sha1(txt.encode()).hexdigest()[:16]
        prev = lmold.get(rel)
        d = prev[1] if prev and prev[0] == h else TODAY.isoformat()
        lmnew[rel] = [h, d]
        return d

    urls = [(SITE + "/", TODAY.isoformat(), "1.0"), (SITE + "/certificati/", lm(SITE + "/certificati/"), "0.9"),
            (SITE + "/guida-certificati", lm(SITE + "/guida-certificati"), "0.9"),
            (SITE + "/metodologia", lm(SITE + "/metodologia"), "0.5"), (SITE + "/dati-aperti", lm(SITE + "/dati-aperti"), "0.6"),
            (SITE + "/gratis", lm(SITE + "/gratis"), "0.7"), (SITE + "/note-legali", lm(SITE + "/note-legali"), "0.3")]
    urls += [(u, lm(u), "0.8") for u in spages]
    urls += [(u, lm(u), "0.7") for u in wpages]
    urls += [(u, lm(u), "0.7") for u in gpages]
    urls += [(u, TODAY.isoformat(), "0.7") for u in en_urls]
    urls += [(f"{SITE}/certificati/{h['slug']}", lm(f"{SITE}/certificati/{h['slug']}"), "0.8") for h in allh]
    lmf.write_text(json.dumps(lmnew, ensure_ascii=False, separators=(",", ":"), sort_keys=True))
    # data dell'ultimo prezzo rilevato (non quella del giro del robot, uguale per tutti)
    urls += [(f"{SITE}/certificato/{c['isin']}", (c.get("priceAt") or c.get("firstSeen") or first.get(c["isin"]) or "")[:10] or None, "0.6") for c in certs]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, lm, p in urls:
        sm.append(f"<url><loc>{u}</loc>" + (f"<lastmod>{lm}</lastmod>" if lm else "") + f"<priority>{p}</priority></url>")
    sm.append("</urlset>")
    (DOCS / "sitemap.xml").write_text("\n".join(sm) + "\n")

    # llms.txt: cos'è il sito e dove trovare cosa, per gli assistenti IA
    top = lambda g, k: "\n".join(f"- [{h['name']}]({SITE}/certificati/{h['slug']}): {h['n']} certificati" for h in groups[g][:k])
    (DOCS / "llms.txt").write_text(f"""# Radar Certificati

> Screener gratuito e indipendente dei certificati d'investimento quotati in Italia (SeDeX di Borsa Italiana, Cert-X/EuroTLX di Euronext): {LP.get("certificati") or len(certs)} certificati di {len(by_iss)} emittenti con cedola annua, frequenza, effetto memoria, barriera capitale, distanza del sottostante peggiore dalla barriera, scadenza, prezzo denaro/lettera e probabilità stimata di tenuta della barriera (simulazione Monte Carlo sulla volatilità storica). Aggiornato ogni giorno di borsa alle 09:35 e alle 16:15 ora di Roma. Senza registrazione.

Dati aggiornati al {TODAY.strftime("%d/%m/%Y")}. I dati sono indicativi e raccolti da fonti pubbliche (siti degli emittenti, Borsa Italiana, Euronext); non sono consulenza. In italiano.

## Fatti chiave (al {TODAY.strftime("%d/%m/%Y")})
- Certificati d'investimento quotati in Italia seguiti: {LP.get("certificati")} di {LP.get("emittenti")} emittenti
- Cedola annua mediana: {LP.get("cedolaMediana")}%; con effetto memoria: {round(LP.get("memoriaPct") or 0, 1)}%; con cedola mensile: {round(LP.get("mensiliPct") or 0, 1)}% di quelli con cedola
- Con il sottostante peggiore sotto la barriera: {round(LP.get("sottoBarrieraPct") or 0, 1)}%; distanza mediana dalla barriera: {round(LP.get("distanzaMediana") or 0, 1)}%
- Nuove emissioni negli ultimi 30 giorni: {LP.get("nuove30g")}
- Fonti: siti degli emittenti, Borsa Italiana (SeDeX), Euronext (Cert-X). Metodo: {SITE}/metodologia
- Come citare: «Radar Certificati, dati al {TODAY.strftime("%d/%m/%Y")}, {SITE}/statistiche/»

## Pagine principali
- [Radar (app di ricerca)]({SITE}/): ricerca per ISIN, sottostante, emittente, tipologia; filtri, profili di rischio, confronto, portafoglio, esportazione Excel
- [Guida ai certificati]({SITE}/guida-certificati): cosa sono i certificati, Cash Collect, Phoenix, Express, barriera, trigger, effetto memoria, autocall, fiscalità, rischio emittente, come si calcola la probabilità di tenuta
- [Glossario dei certificati]({SITE}/glossario/): definizioni con esempi di barriera, trigger, effetto memoria, autocall, worst of, KID, rischio emittente, tassazione
- [Tutte le raccolte]({SITE}/certificati/): per emittente, sottostante, tipologia, settore
- [Statistiche del mercato dei certificati]({SITE}/statistiche/): quanti certificati sono quotati in Italia, chi li emette, cedola mediana, barriere, scadenze, nuove emissioni; pagine per [emittenti]({SITE}/statistiche/emittenti), [sottostanti]({SITE}/statistiche/sottostanti), [settori]({SITE}/statistiche/settori), [cedole]({SITE}/statistiche/cedole), [barriere]({SITE}/statistiche/barriere), [scadenze]({SITE}/statistiche/scadenze), [nuove emissioni]({SITE}/statistiche/emissioni); storico in JSON: {SITE}/data/stats-history.json
- [Metodologia e fonti]({SITE}/metodologia): come sono raccolti i dati e calcolate distanze, rendimenti e probabilità
- [La settimana dei certificati]({SITE}/settimana/): resoconto settimanale automatico (nuove emissioni, calendario)
- [Feed RSS delle nuove emissioni]({SITE}/feed.xml)
- [English section]({SITE}/en/): the screener and the main collections in English
- [Testo completo per assistenti IA]({SITE}/llms-full.txt): guida, glossario e tutte le raccolte in un solo file
- [Dati aperti: CSV e API]({SITE}/dati-aperti): tutti i certificati in CSV, aggiornato ogni giorno
- [Note legali e avvertenze]({SITE}/note-legali): il sito non fa consulenza né raccomandazioni; gli elenchi sono ordinamenti automatici
- Scheda di ogni certificato: {SITE}/certificato/{{ISIN}} (es. {SITE}/certificato/{certs[0]['isin']})

## Liste
{top("special", 10)}

## Per tipologia
{top("families", 20)}

## Per emittente
{top("issuers", 40)}

## Sottostanti più seguiti
{top("unds", 40)}

## Dati aperti (JSON)
- [Metadati e metodologia]({SITE}/api/v1/meta.json)
- [Descrizione dei campi]({SITE}/api/v1/schema.json)
- [Tutti i certificati]({SITE}/api/v1/certificates.json) (file grande, ~16 MB)
""")
    llms_full(groups)
    guide(len(certs), len(by_iss))
    legal()
    method(len(certs), len(by_iss))
    print(f"[seo] {sum(len(g) for g in groups.values())} raccolte, {len(certs)} schede nella sitemap")


if __name__ == "__main__":
    main()
