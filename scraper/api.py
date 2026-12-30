"""Radar Certificati - API JSON pubblica (file statici in docs/api/v1/), rigenerata a ogni run.

  certificates.json    tutti i certificati
  isin/<gg>.json       certificati raggruppati in 256 file (gg = isin_bucket(ISIN)), con lo storico prezzi
  underlyings.json     sottostanti con ticker e volatilità
  meta.json            totali per emittente, orari, metodologia
  schema.json          descrizione dei campi
"""
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from risk import core, norm
from sectors import cert_sector, classify_name

TODAY = datetime.now(timezone.utc).astimezone(__import__("zoneinfo").ZoneInfo("Europe/Rome")).date().isoformat()
ROOT = Path(os.environ.get("RADAR_ROOT") or Path(__file__).resolve().parent.parent)
DATA = ROOT / "docs" / "data" / "certs.json"
MAP = ROOT / "scraper" / "underlyings_map.json"
STATE = ROOT / "scraper" / "risk_state.json"
OUT = ROOT / "docs" / "api" / "v1"
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")

DISCLAIMER = ("Dati indicativi raccolti da fonti pubbliche. Le probabilità sono stime statistiche basate su "
              "volatilità storica, non previsioni né consulenza. Verificare KID e term sheet.")

SCHEMA = {
    "isin": "Codice ISIN del certificato.",
    "issuer": "Emittente reale del certificato.",
    "platform": "Piattaforma di emissione/distribuzione, se diversa dall'emittente (es. Leonteq).",
    "source": "Sorgente interna da cui è stato raccolto il dato.",
    "type": "Tipo di prodotto dichiarato dall'emittente (es. Cash Collect, Phoenix Memory).",
    "underlyings": "Nomi dei sottostanti.",
    "underlyingsDetail": "Dettaglio per sottostante fornito dall'emittente: nome, strike, distanza dalla barriera in %, ISIN.",
    "worstName": "Sottostante peggiore (più vicino alla barriera), se indicato dall'emittente.",
    "couponPa": "Cedola potenziale annua in % del nominale.",
    "freq": "Frequenza della cedola: 1m mensile, 3m trimestrale, 6m semestrale, 12m annuale.",
    "distBarrier": "Distanza in % del sottostante peggiore dalla barriera capitale (negativa = sotto barriera).",
    "distAt": "Data dell'ultima distanza dalla barriera nota, quando non è aggiornata a ogni run (es. certificati con prezzo da Borsa Italiana).",
    "distSource": "Origine della distanza se ricalcolata (es. 'chiusure sottostanti': da strike, barriera e ultime chiusure).",
    "barrierPct": "Barriera capitale in % dello strike.",
    "barrierType": "Tipo di osservazione della barriera: 'scadenza' (solo a scadenza) o 'continua'. Assente se non noto.",
    "triggerPct": "Trigger della cedola in % dello strike.",
    "autocallPct": "Livello di richiamo anticipato in % dello strike.",
    "maturity": "Data di scadenza (YYYY-MM-DD).",
    "bid": "Prezzo denaro (stessa unità del nominale).",
    "ask": "Prezzo lettera (stessa unità del nominale).",
    "priceSource": "Origine di denaro/lettera se diversa dall'emittente (es. 'Borsa Italiana' per gli ISIN UniCredit senza prezzo su onemarkets).",
    "priceUrl": "Pagina da cui sono stati letti denaro/lettera, se diversa da url.",
    "priceAt": "Data e ora (UTC) dell'ultimo denaro/lettera validi.",
    "nominal": "Valore nominale (di solito 100 o 1000).",
    "currency": "Valuta del certificato.",
    "market": "Mercato di quotazione.",
    "callable": "Tipo di richiamo anticipato (es. Autocall, Softcallable).",
    "memory": "true se le cedole non pagate vengono recuperate (effetto memoria).",
    "nextCouponDate": "Prossima data di osservazione della cedola.",
    "nextCallDate": "Prossima data di possibile richiamo.",
    "url": "Pagina del prodotto sul sito dell'emittente.",
    "category": "Categoria: Cash Collect/Phoenix, Express, Bonus Cap, Protetto, Leva, Altro.",
    "callSchedule": "Calendario dei richiami anticipati [data di osservazione, livello %] se l'emittente lo pubblica; nextCallDate e autocallPct sono la prima data futura.",
    "sector": "Settore del certificato: quello comune a tutti i sottostanti (Banche, Tecnologia, Energia, Indici...) o \"Misto\".",
    "sectors": "Settore di ciascun sottostante, nello stesso ordine di underlyings (null se non classificato).",
    "typeMarket": "Tipologia secondo Borsa Italiana/Euronext.",
    "issuerCode": "Codice emittente nella directory Euronext.",
    "updatedAt": "Data e ora (UTC) dell'ultima rilevazione del certificato.",
    "probBarrierHold": "Probabilità stimata (0-1) che tutti i sottostanti restino sopra la barriera capitale fino a scadenza. Ignora il richiamo anticipato. null se mancano dati.",
    "probMethod": "Metodo: 'mc_europea' (barriera a scadenza, 20.000 scenari), 'mc_continua' (barriera continua, 5.000 scenari a passi giornalieri), 'solo_peggiore' (nota solo la distanza del peggiore: limite superiore della probabilità reale).",
    "probNote": "Nota sul calcolo, se presente (es. peggiore non identificato: usata la volatilità più alta).",
    "probHorizonYears": "Orizzonte della simulazione in anni (dalla data del calcolo alla scadenza).",
    "worstVol": "Volatilità annua usata per il sottostante peggiore (max tra 1 anno e 3 mesi).",
    "underlyingsRisk": "Per sottostante: nome, ticker Yahoo, vol1y, vol3m (annualizzate), distanza dalla barriera in % se nota.",
    "riskAt": "Data e ora (UTC) del calcolo di rischio.",
}

METHOD = {
    "volatilita": "Deviazione standard dei log-rendimenti giornalieri di chiusura × √252, su 1 anno (vol1y) e 3 mesi (vol3m). "
                  "Nel modello si usa volUsed = max(vol1y, vol3m), scelta prudente.",
    "correlazioni": "Correlazione a coppie dei log-rendimenti giornalieri sulle date comuni dell'ultimo anno. "
                    "Se la matrice non è definita positiva si usa la più vicina (autovalori tagliati). Correlazione non disponibile = 0 (prudente).",
    "modello": "Moti browniani geometrici correlati (Cholesky) con drift 0 sul prezzo; livello iniziale di ogni sottostante "
               "rispetto alla barriera = 1/(1 - distanza/100).",
    "barriera_a_scadenza": "20.000 scenari sul valore finale: la barriera tiene se tutti i sottostanti chiudono sopra la barriera a scadenza.",
    "barriera_continua": "5.000 scenari a passi giornalieri: la barriera tiene se nessun sottostante la tocca in nessuna chiusura.",
    "solo_peggiore": "Se l'emittente fornisce solo la distanza del peggiore, si simula solo quello: è un limite superiore della probabilità reale. "
                     "Se il peggiore non è identificato si usa la volatilità più alta tra i sottostanti.",
    "limiti": "Volatilità storica, rendimenti normali (niente salti né code grasse), nessun richiamo anticipato, nessun rischio emittente, "
              "nessun effetto cambio. Barriera di tipo non noto trattata come barriera a scadenza. Seed fisso per ISIN: numeri stabili tra run.",
    "aggiornamento": "Volatilità e correlazioni una volta al giorno (prima run); probabilità ricalcolate a ogni run con distanze e prezzi aggiornati.",
}


# storico prezzi: archivio del robot, fuori dalla cartella pubblicata (arriva al sito dentro i gruppi isin/<gg>.json)
HIST = ROOT / "history"
BUCKETS = 256


ARCHIVE = ROOT / "history" / "_archivio.json"   # certificati spariti dalle fonti (scaduti, rimborsati, ritirati): ultimo stato noto
ARCHIVE_OUT = ROOT / "docs" / "data" / "archivio"


def archive_gone(certs):
    """Prima di riscrivere l'API: chi c'era al giro precedente e ora non c'è più va nell'archivio (la sua scheda resta online
    con l'ultimo stato noto invece di diventare una pagina inesistente). Chi ricompare esce dall'archivio."""
    arch = load(ARCHIVE, {})
    now = {c["isin"] for c in certs}
    try:
        old = json.loads((OUT / "certificates.json").read_text())
    except (OSError, ValueError):
        old = None
    if old:
        prev = old.get("certificates") or []
        gone = [c for c in prev if c.get("isin") not in now]
        # una fonte che non risponde farebbe «sparire» migliaia di certificati in un colpo: in quel caso non si archivia nulla
        if len(gone) <= max(300, len(prev) * 0.05):
            day = (old.get("updatedAt") or TODAY)[:10]
            for c in gone:
                keep = {k: c.get(k) for k in ("isin", "issuer", "type", "category", "underlyings", "couponPa", "freq", "memory", "barrierPct",
                                               "barrierType", "triggerPct", "maturity", "nominal", "bid", "ask", "priceAt", "market", "currency",
                                               "distBarrier", "worstName", "sector", "firstSeen", "expired")}
                arch[c["isin"]] = {"certificate": keep, "lastSeen": day}
        else:
            print(f"[api] {len(gone)} certificati spariti in un giro: fonte probabilmente non disponibile, archivio non toccato")
    for i in list(arch):
        if i in now:
            del arch[i]
    dump(ARCHIVE, dict(sorted(arch.items())))
    shutil.rmtree(ARCHIVE_OUT, ignore_errors=True)
    groups = {}
    for i, e in arch.items():
        groups.setdefault(isin_bucket(i), {})[i] = e
    for g, items in groups.items():
        dump(ARCHIVE_OUT / f"{g}.json", {"version": 1, "certificates": items})
    print(f"[api] archivio: {len(arch)} certificati non più quotati")


def isin_ok(isin):
    """Cifra di controllo dell'ISIN (Luhn sulle cifre, lettere = 10..35): scarta i segnaposto come XS0000002000."""
    d = "".join(str(int(ch, 36)) for ch in isin[:11])
    tot = 0
    for i, ch in enumerate(reversed(d)):
        x = int(ch) * (2 if i % 2 == 0 else 1)
        tot += x // 10 + x % 10
    return (10 - tot % 10) % 10 == int(isin[11])


def isin_bucket(isin):
    """Gruppo del certificato: FNV-1a a 32 bit dell'ISIN modulo 256, in esadecimale (stessa funzione nel sito).
    Prima c'era un file per ISIN: ~14.000 file riscritti a ogni run rendevano lenta e incerta la pubblicazione."""
    h = 0x811C9DC5
    for b in isin.encode():
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h % BUCKETS:02x}"
LIST = ROOT / "docs" / "data" / "list.json"
HIST_DAYS = 250
# prima data in cui il radar ha visto ogni ISIN: "nuove emissioni" = comparsi da poco, dopo l'avvio dell'archivio
FIRST = ROOT / "history" / "_first_seen.json"

def add_similar(groups):
    """Per ogni scheda, fino a 6 certificati sugli stessi sottostanti (stessa cesta prima, poi almeno uno in comune):
    link diretti tra le schede, così i motori di ricerca le trovano tutte e chi legge confronta. Ordine neutro (scadenza vicina)."""
    allc = [e["certificate"] for items in groups.values() for e in items.values()]
    live = [c for c in allc if not c.get("expired") and c.get("underlyings")]
    by_und = {}
    for c in live:
        for u in c["underlyings"]:
            by_und.setdefault(u, []).append(c)
    def key(c):
        m = c.get("maturity") or "9999"
        return (0 if (c.get("bid") or c.get("ask")) else 1, m, c["isin"])
    for items in groups.values():
        for isin, e in items.items():
            c = e["certificate"]; us = c.get("underlyings") or []
            if not us:
                continue
            same = frozenset(us); pool = {}
            for u in us:
                for o in by_und.get(u, ()):
                    if o["isin"] != isin:
                        pool[o["isin"]] = o
            ranked = sorted(pool.values(), key=lambda o: (0 if frozenset(o["underlyings"]) == same else 1, key(o)))[:6]
            e["similar"] = [[o["isin"], o.get("type") or o.get("category") or "Certificato", o.get("issuer") or "",
                             o.get("couponPa"), o.get("barrierPct"), (o.get("maturity") or "")[:10]] for o in ranked]


# colonne del file leggero per la lista del sito (docs/data/list.json): il dettaglio è in api/v1/isin/<gruppo>.json
LIST_COLS = ["isin", "issuer", "platform", "type", "typeMarket", "category", "underlyings", "worstName", "distBarrier", "distAt",
             "barrierPct", "barrierType", "triggerPct", "autocallPct", "couponPa", "freq", "memory", "callable",
             "maturity", "bid", "ask", "nominal", "priceAt", "nextCouponDate", "nextCallDate", "market", "currency",
             "probBarrierHold", "probMethod", "worstVol", "updatedAt", "sector", "sectors", "firstSeen", "chg1d", "undCanon", "area"]

CATEGORIES = [  # (categoria, regex sul testo tipo/nome/richiamo) - il primo che corrisponde vince
    ("Altro", r"credit ?-?linked"),  # rischio di credito di un emittente terzo, non capitale protetto
    ("Leva", r"turbo|mini ?future|leva fissa|leverage|factor|warrant|knock.?out|\bcw\b"),
    ("Protetto", r"protet|protection|garantit|capital ?prot|benchmark"),
    ("Bonus Cap", r"bonus"),
    ("Cash Collect/Phoenix", r"cash ?collect|phoenix|premi|coupon|cedol|memory|income|step ?down|softcall|reverse conv"),
    ("Express", r"express|athena|autocall"),
]


MARKET_FIX = {"sedex": "SeDeX", "eurotlx": "Cert-X", "cert-x": "Cert-X", "euronext milan": "Euronext Milan"}
# stessi indici con ticker Yahoo diversi: un solo nome per la ricerca
TICKER_SAME = {"^SPX": "^GSPC", "SPX": "^GSPC", "^NKX": "^N225", "N225": "^N225"}


def is_certificate(c):
    """Scarta le righe che non sono certificati: ISIN di azioni letti come prodotti (Leonteq elenca anche i sottostanti)."""
    return bool(c.get("type") or c.get("typeMarket") or c.get("couponPa") or c.get("barrierPct") or c.get("bid")
                or c.get("maturity") or c.get("underlyings"))


def canonical_names(certs):
    """Nome canonico per ticker: il più frequente tra quelli senza simboli di marca (S&P 500, non S&P 500® (Price Return) Index)."""
    by = {}
    for c in certs:
        for u in c.get("underlyingsRisk") or []:
            t = TICKER_SAME.get(u.get("ticker"), u.get("ticker"))
            if t and u.get("name"):
                by.setdefault(t, Counter())[u["name"]] += 1
    out = {}
    for t, cn in by.items():
        clean = [(n, k) for n, k in cn.items() if not re.search(r"[®™]|\bindex\b|\(|\bprice\b", n, re.I)] or list(cn.items())
        out[t] = max(clean, key=lambda x: (x[1], -len(x[0])))[0]
    return out


CODE = re.compile(r"[A-Z0-9.\-&]{1,6}")  # sigle di borsa (UCG, CBK, SX5E): non sono nomi da mostrare


def display_names(certs):
    """Nome da mostrare per ticker, per unire le grafie dello stesso sottostante (S&P 500 / S&P 500 (Price Return)):
    senza simboli di marca né sigle, preferendo le grafie non tutte maiuscole, poi la più usata."""
    by = {}
    for c in certs:
        for u in c.get("underlyingsRisk") or []:
            t = TICKER_SAME.get(u.get("ticker"), u.get("ticker"))
            if t and u.get("name"):
                by.setdefault(t, Counter())[re.sub(r"\s+", " ", u["name"]).strip()] += 1
    out = {}
    for t, cn in by.items():
        ok = [n for n in cn if not CODE.fullmatch(n) and not re.search(r"[®™,]|\bindex\b|\(|\bprice\b|\bnet\b|\btr\b|\bregistered\b|\bshs\b", n, re.I)]
        if ok:
            out[t] = max(ok, key=lambda n: (not n.isupper(), cn[n], len(n)))
    return out


def same_und(a, b):
    """Due grafie dello stesso sottostante? (contro i ticker sbagliati nella mappa: niente nomi di società diverse)"""
    from difflib import SequenceMatcher
    ka, kb = und_key(a), und_key(b)
    return bool(ka and kb) and (CODE.fullmatch(a) or ka in kb or kb in ka or SequenceMatcher(None, ka, kb).ratio() >= 0.6)


def category(c):
    """Categoria del certificato dal tipo dichiarato (se non già assegnata dalla sorgente)."""
    txt = " ".join(str(c.get(k) or "") for k in ("type", "name", "callable", "typeMarket")).lower()
    for cat, rx in CATEGORIES:
        if re.search(rx, txt):
            return cat
    if c.get("couponPa") and c.get("barrierPct"):
        return "Cash Collect/Phoenix"
    return "Altro"


def update_history(c, day):
    """Storico giornaliero denaro/lettera per ISIN (ultimi 250 giorni): una riga per giorno, l'ultima run vince."""
    f = HIST / f"{c['isin']}.json"
    h = load(f, [])
    if c.get("bid") and c.get("ask") and (c.get("priceAt") or "")[:10] == day:
        h = [r for r in h if r[0] != day] + [[day, c["bid"], c["ask"]]]
        h = sorted(h)[-HIST_DAYS:]
        dump(f, h)
    return h


EU_SUF = {"MI", "DE", "PA", "AS", "MC", "BR", "LS", "HE", "VI", "IR", "F"}


def und_area(c):
    """Area delle azioni sottostanti dal ticker (.MI Milano, senza suffisso Stati Uniti): «it», «us», «eu» o None (misti, indici, altro)."""
    ts = [u.get("ticker") for u in (c.get("underlyingsRisk") or [])]
    if not ts or not all(t and not t.startswith("^") and "=" not in t and "-" not in t for t in ts):
        return None
    suf = {t.rsplit(".", 1)[1] if "." in t else "US" for t in ts}
    return "it" if suf == {"MI"} else "us" if suf == {"US"} else "eu" if suf <= EU_SUF else None


def list_columns(certs, cols=LIST_COLS):
    """list.json per colonne: c[col] = valori nell'ordine dei certificati. Testi ripetuti (emittente, tipo, date…)
    e liste (sottostanti, settori) usano il dizionario d[col]: c[col][i] è l'indice in d[col] (per le liste, una lista di indici).
    null resta null. Il sito (load() in docs/index.html) ricostruisce gli oggetti; legge ancora il vecchio formato a righe."""
    c, d = {}, {}
    for k in cols:
        vals = [x.get(k) for x in certs]
        if any(isinstance(v, list) for v in vals):
            idx, d[k] = {}, []
            def pos(x, idx=idx, dk=d[k]):
                key = json.dumps(x, ensure_ascii=False)
                if key not in idx:
                    idx[key] = len(dk)
                    dk.append(x)
                return idx[key]
            c[k] = [[pos(x) for x in v] if isinstance(v, list) else None for v in vals]
        elif all(v is None or isinstance(v, str) for v in vals) and len(set(vals)) * 3 < len(vals):
            idx, d[k] = {}, []
            for v in vals:
                if v is not None and v not in idx:
                    idx[v] = len(d[k])
                    d[k].append(v)
            c[k] = [None if v is None else idx[v] for v in vals]
        else:
            c[k] = vals
    return c, d


def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def load(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


# tipologie scritte in codice dalle fonti (Citi, Iccrea…): nome leggibile in italiano
TYPE_SAME = {"CreditLinked": "Credit Linked Certificate", "Credit Linked": "Credit Linked Certificate", "Equity Protection Con Cap": "Equity Protection with Cap",
             "Barrier Reverse Convertibles": "Barrier Reverse Convertible", "Cash Collect Worst-Of": "Cash Collect Worst Of",
             "Reverse Convertibles": "Reverse Convertible", "Cash Collect Airbag": "Airbag Cash Collect", "Protection": "Protection Certificate",
             "Cash Collect Worst-of": "Cash Collect Worst Of", "Credit-Linked": "Credit Linked Certificate", "Credit Linked Certificates": "Credit Linked Certificate",
             "Wof Memory PhoenixAutocall": "Wof Memory Phoenix Autocall", "Digital": "Digitale"}
# campo "richiamo" scritto in modi diversi dalle fonti: "-" e "No" = nessun richiamo; numeri o "Si" senza tipo = non noto
CALLABLE_SAME = {"-": "No", "no": "No", "si": None, "sì": None, "yes": None}
TYPE_IT = {
    "AUTO_CALLABLE_COUPON_BARRIER": "Phoenix Autocallable", "ISSUER_CALLABLE_COUPON_BARRIER": "Phoenix richiamabile dall'emittente",
    "AUTO_CALLABLE_GUARANTEED_COUPON": "Autocallable a cedola fissa", "AUTO_CALLABLE_TWIN_WIN": "Twin Win Autocallable",
    "AUTO_CALLABLE_SNOWBALLING": "Autocallable con effetto memoria", "ISSUER_CALLABLE_CATAPULT": "Catapult richiamabile dall'emittente",
    "ISSUER_CALLABLE_FIXED_COUPON": "Cedola fissa richiamabile dall'emittente", "BULLET_COUPON_BARRIER": "Cedola con barriera (senza richiamo)",
    "BULLET_DUAL_DIRECTIONAL_NOTE": "Dual Directional", "PRINCIPAL_PROTECTED_NOTE": "Capitale protetto",
    "CLN_SINGLE_NAME": "Credit Linked (singolo emittente)", "FI_AUTOCALL": "Autocallable su tassi", "FI_FIXED_RATE": "Tasso fisso",
    "FI_FIXED_TO_FLOAT": "Da fisso a variabile", "FI_FIXED_TO_COLLARED_FLOAT": "Da fisso a variabile con minimo e massimo",
    "FI_INFLATION_LINKED": "Legato all'inflazione", "FLOAT_RATE": "Tasso variabile", "RANGE_ACCRUAL": "Range Accrual",
    "ELKS_REV_CON": "Reverse Convertible", "DIGITAL": "Digitale", "UPTURN_BUFFER_BARRIER": "Upturn con barriera",
    "COUPON LOCKER": "Coupon Locker", "ICCREA EQPT": "Equity Protection",
}
# sigle Euronext non riconosciute: niente "codice XX" sul sito
ISSUER_CODE = {"codice INF": "Infinity Etn Public Limited Company"}


def sg_turbo(c):
    """Société Générale: la ricerca per classe "Cash Collect Worst-Of" restituisce anche Turbo open end (es. DE000FA0B1Z7):
    e Warrant a pochi centesimi: righe senza sottostanti, cedola né barriera. Non sono Cash Collect: si tolgono."""
    px = c.get("ask") or c.get("bid") or 0
    return c.get("source") == "socgen" and not c.get("underlyings") and c.get("couponPa") is None \
        and c.get("barrierPct") is None and (not c.get("maturity") or px < 30)


SPLIT_UND = re.compile(r",\s+(?!(?:inc|corp|ltd|co|plc|llc|s\.?a|n\.?v|s\.?p\.?a|ag|se)\.?(?:,|$))", re.I)


# nomi dei sottostanti scritti in modi diversi dagli emittenti ("ENEL", "Enel SpA", "Enel S.p.A."): un solo nome mostrato
UND_FIX = {"bancamontedeipaschidisien": "Banca Monte dei Paschi di Siena", "montedeipaschidisiena": "Banca Monte dei Paschi di Siena", "eurostoxx50": "EURO STOXX 50", "eurostoxxbanks": "EURO STOXX Banks", "eurostoxxbanksindex": "EURO STOXX Banks", "estoxx50": "EURO STOXX 50",
           "ftsemib": "FTSE MIB", "ftsemibindex": "FTSE MIB", "sp500": "S&P 500", "nikkei225": "Nikkei 225", "nasdaq100": "Nasdaq 100",
           "unicredit": "UniCredit", "stmicroelectronics": "STMicroelectronics", "bancomontedeipaschidisiena": "Banca Monte dei Paschi di Siena",
           "bperbanca": "BPER Banca", "intesasanpaolo": "Intesa Sanpaolo", "bancobpm": "Banco BPM", "bnpparibas": "BNP Paribas", "nvidia": "Nvidia",
           "axa": "AXA", "asml": "ASML", "ucg": "UniCredit", "stm": "STMicroelectronics", "isp": "Intesa Sanpaolo", "asmlholding": "ASML", "societegenerale": "Société Générale", "deutschebank": "Deutsche Bank"}
UND_SUFFIX = re.compile(r"[\s,]+(s\.?\s?p\.?\s?a\.?|n\.?\s?v\.?|ag|se|s\.a\.?|sa|inc\.?|corp\.?|corporation|plc|nv plc|holding|holdings|index)$", re.I)


def und_key(u):
    u = re.sub(r"[®™]", "", u).strip()
    for _ in range(2):
        u = UND_SUFFIX.sub("", u).strip()
    return re.sub(r"[^0-9a-zà-ÿ&]", "", u.lower()).replace("&", "")


UND_VARIANTS = {}  # nome scelto -> grafie originali (per riconoscere il settore anche col nome nuovo)


def normalize_unds(certs):
    """Sceglie per ogni gruppo di grafie un solo nome: quello della mappa, altrimenti la grafia più usata
    (preferendo quelle non tutte maiuscole e senza sigle societarie)."""
    from collections import Counter, defaultdict
    groups = defaultdict(Counter)
    for c in certs:
        for u in c.get("underlyings") or []:
            groups[und_key(u)][u] += 1
    best = {}
    for k, cnt in groups.items():
        if not k:
            continue
        if k in UND_FIX:
            best[k] = UND_FIX[k]; continue
        def score(v):
            clean = re.sub(r"[®™]", "", UND_SUFFIX.sub("", v)).strip()
            return (not v.isupper(), clean == v, cnt[v])
        v = max(cnt, key=score)
        best[k] = re.sub(r"[®™]", "", UND_SUFFIX.sub("", v)).strip() or v
    UND_VARIANTS.clear()
    for k, cnt in groups.items():
        if k in best:
            UND_VARIANTS.setdefault(best[k], set()).update(cnt)
    n = 0
    for c in certs:
        us = c.get("underlyings")
        if us:
            new = []
            for u in us:
                v = best.get(und_key(u), u)
                n += v != u
                if v not in new:
                    new.append(v)
            c["underlyings"] = new
    return n


def tidy(c, canon=None):
    # sottostanti: spazi in più e più nomi scritti in una sola voce ("Leonardo, Stellantis, Poste Italiane")
    if isinstance(c.get("underlyings"), list):
        out = []
        for u in c["underlyings"]:
            u = re.sub(r"\s+", " ", str(u or "")).strip()
            parts = SPLIT_UND.split(u) if u.count(",") >= 2 else [u]
            out += [p.strip() for p in parts if p.strip() and p.strip() not in out]
        c["underlyings"] = out
        # stesso ticker scritto in modi diversi (S&P 500 / S&P 500 (Price Return), Alphabet A / C): il nome canonico
        if canon:
            ren = {}
            for u in c.get("underlyingsRisk") or []:
                n = canon.get(TICKER_SAME.get(u.get("ticker"), u.get("ticker")))
                if n and u.get("name") and same_und(u["name"], n):
                    ren[und_key(u["name"])] = n
            new = []
            for u in out:
                v = ren.get(und_key(u), u)
                if v not in new:
                    new.append(v)
            c["underlyings"] = new
        if len(c["underlyings"]) == 1 and not c.get("worstName") and c.get("distBarrier") is not None:
            c["worstName"] = c["underlyings"][0]
    for k in ("type", "typeMarket"):
        if isinstance(c.get(k), str):
            c[k] = re.sub(r"\s+", " ", c[k]).strip()
        if c.get(k) in TYPE_IT:
            c[k] = TYPE_IT[c[k]]
        if c.get(k):
            c[k] = TYPE_SAME.get(c[k], c[k].rstrip(". "))
    if isinstance(c.get("callable"), str):
        v = re.sub(r"\s+", " ", c["callable"]).strip()
        v = CALLABLE_SAME.get(v.lower(), v)
        c["callable"] = v if v and re.search(r"[a-z]", v, re.I) else None
    # premio sopra il 40% annuo senza frequenza nota (es. BNP 78%): non si sa come annualizzarlo, resta fuori dai filtri
    if isinstance(c.get("couponPa"), (int, float)) and c["couponPa"] > 40 and not c.get("freq"):
        c["couponSuspect"] = c.pop("couponPa")
    # distanze oltre -100% (formule diverse tra le fonti): il sottostante non può perdere più del 100%
    if isinstance(c.get("distBarrier"), (int, float)) and c["distBarrier"] < -100:
        c["distBarrier"] = -100.0
    # barriera sopra il 100% su prodotti non protetti: è un livello di prezzo, non una percentuale
    if isinstance(c.get("barrierPct"), (int, float)) and (c["barrierPct"] > 100 or c["barrierPct"] <= 0) \
            and "protect" not in (c.get("type") or "").lower() and "reverse" not in (c.get("type") or "").lower():
        c["barrierPct"] = None
    iss = c.get("issuer") or ""
    if iss.startswith("codice "):
        c["issuer"] = ISSUER_CODE.get(iss) or f"Emittente n.d. (sigla {iss[7:]})"
    # distanza dalla barriera positiva ma prezzo crollato (sotto il 30% del nominale): un sottostante crollato
    # manca dal calcolo del peggiore (es. Varta, Wolfspeed). Meglio nessuna distanza che una distanza rassicurante e falsa
    px, n, d, b = c.get("bid") or c.get("ask"), c.get("nominal"), c.get("distBarrier"), c.get("barrierPct")
    if isinstance(px, (int, float)) and isinstance(n, (int, float)) and n > 0 and isinstance(d, (int, float)) \
            and d > 0 and (b or 0) <= 100 and not (n >= 500 and 40 <= px <= 150):
        if px / n < 0.3:
            for k in ("distBarrier", "probBarrierHold", "worstName", "worstVol"):
                c[k] = None
            c["distSuspect"] = d
    return c


def main():
    meta = json.loads(DATA.read_text())
    certs = sorted(meta["certs"], key=lambda c: c["isin"])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    updated = meta.get("updatedAt") or now

    n0 = len(certs)
    certs = [c for c in certs if is_certificate(c) and not sg_turbo(c)]
    canon = canonical_names(certs)
    print(f"[api] scartate {n0 - len(certs)} righe che non sono certificati")
    m = load(MAP, {})
    certs = [c for c in certs if ISIN_RE.match(c["isin"]) and isin_ok(c["isin"])]
    # scaduti (scadenza passata) e righe che nessuna fonte aggiorna da 3 settimane: fuori dalla lista, archive_gone
    # le mette nell'archivio (la scheda resta online con l'ultimo stato noto)
    stale = (datetime.fromisoformat(TODAY) - timedelta(days=21)).date().isoformat()
    n1 = len(certs)
    certs = [c for c in certs if not (c.get("maturity") and str(c["maturity"])[:10] < TODAY)
             and not (c.get("updatedAt") and str(c["updatedAt"])[:10] < stale)]
    print(f"[api] tolti {n1 - len(certs)} certificati scaduti o non più aggiornati (vanno nell'archivio)")
    # prezzo di oltre 30 giorni fa: meglio nessun prezzo che uno vecchio
    old_px = (datetime.fromisoformat(TODAY) - timedelta(days=30)).date().isoformat()
    for c in certs:
        if c.get("priceAt") and str(c["priceAt"])[:10] < old_px:
            for k in ("bid", "ask"):
                c[k] = None
    disp = display_names(certs)
    for c in certs:
        tidy(c, disp)
    print(f"[api] nomi dei sottostanti uniformati: {normalize_unds(certs)}")
    # il peggiore deve avere lo stesso nome usato nella lista dei sottostanti (dopo l'uniformazione)
    for c in certs:
        if c.get("worstName") and c.get("underlyings"):
            k = und_key(c["worstName"])
            c["worstName"] = next((u for u in c["underlyings"] if und_key(u) == k), c["worstName"])
    for c in certs:
        c["category"] = category(c)
        if c.get("market"):
            c["market"] = MARKET_FIX.get(c["market"].strip().lower(), c["market"])
        # nomi canonici dei sottostanti (solo se diversi dal nome scritto dall'emittente): per cercare S&P 500 anche in "S&P500"
        alt = []
        for u in c.get("underlyingsRisk") or []:
            n = canon.get(TICKER_SAME.get(u.get("ticker"), u.get("ticker")))
            if n and n != u.get("name") and n not in alt:
                alt.append(n)
        c["undCanon"] = alt or None
        # date "prossima cedola/richiamo" già passate (sorgente non riletta): meglio nessuna data che una data sbagliata
        # (il richiamo con calendario completo è ricalcolato sotto; la cedola no, quindi si azzera sempre)
        for k in ("nextCouponDate", "nextCallDate"):
            if c.get(k) and c[k] < TODAY and (k == "nextCouponDate" or not c.get("callSchedule")):
                c[k] = None
        # settore di ogni sottostante (stesso ordine di underlyings) e del certificato ("Misto" se diversi)
        look = lambda p: m.get(core(p) or norm(p))
        secs = [classify_name(n, look) or next((x for v in sorted(UND_VARIANTS.get(n, ())) if (x := classify_name(v, look))), None)
                for n in c.get("underlyings") or []]
        c["sectors"] = secs or None
        c["sector"] = cert_sector(secs)
        # prossimo richiamo dal calendario completo (Leonteq, UniCredit, Marex): resta giusto anche senza rileggere la scheda
        cs = sorted(x for x in c.get("callSchedule") or [] if x and x[0])
        if cs:
            nxt = next((x for x in cs if x[0] >= TODAY), None)
            c["nextCallDate"] = nxt[0] if nxt else None
            if nxt and nxt[1] is not None:
                c["autocallPct"] = nxt[1]
    archive_gone(certs)
    shutil.rmtree(OUT, ignore_errors=True)
    dump(OUT / "certificates.json", {"version": 1, "updatedAt": updated, "count": len(certs),
                                     "disclaimer": DISCLAIMER, "certificates": certs})
    day = updated[:10]
    groups = {}
    first = load(FIRST, {})
    for c in certs:
        if ISIN_RE.match(c["isin"]):
            hist = update_history(c, day)
            c["firstSeen"] = first.setdefault(c["isin"], hist[0][0] if hist else day)
            # variazione del prezzo medio rispetto alla seduta precedente (solo con il prezzo di oggi)
            if len(hist) >= 2 and hist[-1][0] == day:
                m1, m0 = (hist[-1][1] + hist[-1][2]) / 2, (hist[-2][1] + hist[-2][2]) / 2
                c["chg1d"] = round((m1 / m0 - 1) * 100, 2) if m0 else None
            groups.setdefault(isin_bucket(c["isin"]), {})[c["isin"]] = {"certificate": c, "history": hist}
    dump(FIRST, dict(sorted(first.items())))
    add_similar(groups)
    for g, items in groups.items():
        dump(OUT / "isin" / f"{g}.json", {"version": 2, "updatedAt": updated, "disclaimer": DISCLAIMER, "certificates": items})
    # area delle azioni sottostanti per la ricerca («azioni italiane», «usa»): it, us, eu o niente
    for x in certs:
        x["area"] = und_area(x)
    # file leggero per la lista del sito: per colonne, con dizionari per i testi ripetuti (vedi list_columns)
    c, d = list_columns(certs)
    dump(LIST, {"version": 2, "updatedAt": updated, "riskAt": meta.get("riskAt"), "count": len(certs),
                "sources": meta.get("sources", []), "cols": LIST_COLS, "c": c, "d": d})

    st = load(STATE, {})
    vols = st.get("underlyings", {})
    used = Counter(u["name"] for c in certs for u in c.get("underlyingsRisk") or [])
    unds = []
    for k, e in sorted(m.items()):
        t = e.get("manual") if e.get("manual") is not None else e.get("ticker")
        t = t if t and t != "-" else None
        v = vols.get(t) or {}
        unds.append({"name": e.get("name"), "isin": e.get("isin"), "ticker": t, "manual": e.get("manual") is not None,
                     "vol1y": v.get("vol1y"), "vol3m": v.get("vol3m"), "volUsed": v.get("volUsed"),
                     "lastClose": v.get("lastClose"), "lastDate": v.get("lastDate"), "updatedAt": v.get("updatedAt"),
                     "checkedAt": e.get("checkedAt")})
    dump(OUT / "underlyings.json", {"version": 1, "updatedAt": st.get("updatedAt"), "count": len(unds),
                                    "mapped": sum(1 for u in unds if u["ticker"]),
                                    "disclaimer": DISCLAIMER, "underlyings": unds})

    by = {}
    for c in certs:
        b = by.setdefault(c.get("issuer") or "n.d.", {"certificates": 0, "withPrice": 0, "withProbability": 0, "lastUpdate": None})
        b["certificates"] += 1
        b["withPrice"] += bool(c.get("bid") and c.get("ask"))
        b["withProbability"] += c.get("probBarrierHold") is not None
        if c.get("updatedAt") and (not b["lastUpdate"] or c["updatedAt"] > b["lastUpdate"]):
            b["lastUpdate"] = c["updatedAt"]
    dump(OUT / "meta.json", {
        "version": 1, "updatedAt": updated, "riskAt": meta.get("riskAt"), "generatedAt": now,
        "count": len(certs), "withProbability": sum(c.get("probBarrierHold") is not None for c in certs),
        "issuers": dict(sorted(by.items(), key=lambda x: -x[1]["certificates"])),
        "sources": meta.get("sources", []),
        "schedule": {"cron_utc": ["35 7,8 * * 1-5", "15 14,15 * * 1-5"], "timezone": "Europe/Rome",
                     "description": "Lun-ven alle 09:35 e alle 16:15 ora di Roma, con l'ora legale e con l'ora solare, "
                                    "esclusi i giorni di chiusura di Borsa Italiana."},
        "methodology": METHOD,
        "endpoints": ["certificates.json", "isin/{gruppo}.json (gruppo = FNV-1a 32 bit dell'ISIN mod 256, 2 cifre esadecimali)", "underlyings.json", "meta.json", "schema.json"],
        "disclaimer": DISCLAIMER,
    })
    dump(OUT / "schema.json", {"version": 1, "disclaimer": DISCLAIMER, "fields": SCHEMA})
    print(f"[api] {len(certs)} certificati, {len(unds)} sottostanti -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
