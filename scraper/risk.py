"""Radar Certificati - volatilità dei sottostanti e probabilità di tenuta barriera.

Gira dopo lo scraping e aggiorna docs/data/certs.json.

1. Mappa ogni sottostante a un ticker Yahoo (scraper/underlyings_map.json; il campo
   "manual" è una correzione a mano e non viene mai sovrascritto).
2. Scarica 1 anno di chiusure (Yahoo, fallback stooq) e calcola vol1y, vol3m e le
   correlazioni a coppie. Solo nella prima run del giorno: le run successive
   riusano scraper/risk_state.json.
3. Monte Carlo con moti browniani geometrici correlati (drift 0) per ogni
   certificato con prezzo, scadenza e distanza dalla barriera.

Uso: python scraper/risk.py [--offline] [--force]
  --offline  niente rete: usa solo cache e stato salvato (test)
  --force    ricalcola le volatilità anche se già fatte oggi
"""
import hashlib
import itertools
import json
import math
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from aliases import FIX_RAW, VOL_PROXY

import os
ROOT = Path(os.environ.get("RADAR_ROOT") or Path(__file__).resolve().parent.parent)
DATA = ROOT / "docs" / "data" / "certs.json"
MAP = ROOT / "scraper" / "underlyings_map.json"
STATE = ROOT / "scraper" / "risk_state.json"
PRICES = ROOT / "data" / "prices"
RETURNS = ROOT / "docs" / "data" / "returns.json"
NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")
TODAY = datetime.now(ZoneInfo("Europe/Rome")).date()
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
PAUSE = 0.5
N_EUROPEAN = 20_000
N_CONTINUOUS = 5_000
MIN_SIM = 0.6
OK_TYPES = {"EQUITY", "INDEX", "ETF"}
BAD_EXCH = {"PNK", "OTC", "OQB", "OQX", "OEM", "OBB"}  # OTC/pink sheets: liquidità scarsa
STOP = {"inc", "corp", "corporation", "co", "company", "spa", "s p a", "sa", "nv", "n v", "ag", "se", "plc", "ltd",
        "limited", "group", "holding", "holdings", "the", "adr", "class", "cl", "ordinary", "shares", "reg", "sab",
        "de", "cv", "asa", "oyj", "ab", "a s", "as", "bhd", "tbk", "kgaa", "s a", "n a", "com"}


# ---------------------------------------------------------------- utilità

def log(*a):
    print("[risk]", *a, flush=True)


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def clean_name(s):
    """Nome per la ricerca: senza note tra parentesi, simboli e code tipo ' - Barriera US'."""
    s = re.sub(r"\([^)]*\)|®|™|\*", " ", str(s or ""))
    s = re.sub(r"\s+-\s+barriera.*$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def core(s):
    """Nome normalizzato senza forme societarie, per il confronto di similarità."""
    words = [w for w in norm(clean_name(s)).split() if w not in STOP]
    return " ".join(words)


def similarity(a, b):
    a, b = core(a), core(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    r = SequenceMatcher(None, a, b).ratio()
    # "amazon" vs "amazon com": il nome breve contenuto all'inizio del lungo
    if b.startswith(a + " ") or a.startswith(b + " "):
        r = max(r, 0.8)
    return round(r, 3)


def http_json(url, retries=2):
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if i == retries:
                raise
            time.sleep(2 * (i + 1))


def http_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode()


def load(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def dump(p, obj, compact=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if compact
                 else json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True))


# ---------------------------------------------------------------- sottostanti dei certificati

def split_list(name):
    """'A2A, NextEra, RWE, Veolia' (un solo campo) -> 4 nomi; i nomi con una virgola restano interi."""
    parts = [p.strip() for p in str(name).split(",") if p.strip()]
    return parts if len(parts) >= 3 else [str(name).strip()]


def cert_underlyings(c):
    """[(nome, dist|None, isin|None)] del certificato."""
    det = c.get("underlyingsDetail") or []
    if det:
        return [(u.get("name"), u.get("dist"), u.get("isin")) for u in det if u.get("name")]
    out = []
    for u in c.get("underlyings") or []:
        for n in split_list(u):
            out.append((n, None, None))
    return out


def all_underlyings(certs):
    found = {}
    for c in certs:
        for name, _, isin in cert_underlyings(c):
            k = core(name) or norm(name)
            if not k:
                continue
            e = found.setdefault(k, {"name": clean_name(name), "isin": None})
            if isin and ISIN_RE.match(isin):
                e["isin"] = isin
    return found


# ---------------------------------------------------------------- mappa nome -> ticker

def yahoo_search(q):
    url = "https://query1.finance.yahoo.com/v1/finance/search?" + urllib.parse.urlencode(
        {"q": q, "quotesCount": 8, "newsCount": 0, "listsCount": 0, "enableFuzzyQuery": "false"})
    return http_json(url).get("quotes") or []


def pick(quotes, name, by_isin=False):
    """Primo risultato accettabile: tipo EQUITY/INDEX/ETF e nome simile (>= 0.6).
    Con la ricerca per ISIN l'identità è già certa: basta il tipo."""
    best = None
    for q in quotes:
        if q.get("quoteType") not in OK_TYPES or q.get("exchange") in BAD_EXCH:
            continue
        ynames = [q.get("shortname") or "", q.get("longname") or ""]
        sim = max(similarity(name, y) for y in ynames)
        sym = (q.get("symbol") or "").split(".")[0].lstrip("^")
        if norm(clean_name(name)).replace(" ", "") == norm(sym).replace(" ", ""):
            sim = max(sim, 0.9)  # "AMD" -> AMD
        ok = by_isin or sim >= MIN_SIM
        if ok and (best is None or sim > best[1] + 0.05):
            best = (q, sim)
    if not best:
        return None
    q, sim = best
    return {"ticker": q["symbol"], "yahooName": q.get("longname") or q.get("shortname"),
            "type": q.get("quoteType"), "exchange": q.get("exchange"), "score": sim,
            "sector": q.get("sectorDisp") or q.get("sector"), "industry": q.get("industryDisp") or q.get("industry")}


def update_map(unds, offline, only_new=False):
    m = load(MAP, {})
    retry_before = (TODAY - timedelta(days=7)).isoformat()
    searched = 0
    for k, u in sorted(unds.items()):
        e = m.setdefault(k, {"name": u["name"], "isin": None, "ticker": None, "manual": None})
        if u.get("isin") and not e.get("isin"):
            e["isin"] = u["isin"]
            e.pop("checkedAt", None)  # con l'ISIN vale la pena riprovare
        if e.get("manual") is not None or offline or (only_new and e.get("checkedAt")):
            continue  # nelle run successive alla prima del giorno: solo i nomi mai cercati
        if e.get("checkedAt") and (e.get("ticker") or e["checkedAt"] >= retry_before):
            continue
        res = None
        try:
            if e.get("isin"):
                res = pick(yahoo_search(e["isin"]), e["name"], by_isin=True)
                time.sleep(PAUSE)
            if not res:
                res = pick(yahoo_search(clean_name(e["name"])), e["name"])
                time.sleep(PAUSE)
        except Exception as ex:
            log("ricerca fallita", e["name"], repr(ex)[:120])
            time.sleep(PAUSE)
            continue
        searched += 1
        e.update({"ticker": None, "yahooName": None, "type": None, "exchange": None, "score": None})
        if res:
            e.update(res)
        e["checkedAt"] = TODAY.isoformat()
    sec = 0 if offline else backfill_sectors(m)
    dump(MAP, m)
    log(f"mappa: {len(m)} nomi, {searched} ricerche nuove, {sec} settori Yahoo")
    return m


def backfill_sectors(m, limit=80):
    """Settore e industria Yahoo per i titoli che le regole sui nomi (sectors.py) non classificano:
    al massimo `limit` ricerche per run, ogni nome una volta ogni 30 giorni."""
    from sectors import classify
    old = (TODAY - timedelta(days=30)).isoformat()
    todo = [e for e in m.values() if e.get("ticker") and (e.get("type") or "EQUITY") == "EQUITY" and not e.get("sector")
            and e.get("sectorCheckedAt", "") < old and not classify(e.get("name"), {**e, "type": None})]
    n = 0
    for e in todo[:limit]:
        try:
            for q in yahoo_search(e["ticker"]):
                if q.get("symbol") == e["ticker"]:
                    e["sector"] = q.get("sectorDisp") or q.get("sector")
                    e["industry"] = q.get("industryDisp") or q.get("industry")
                    break
        except Exception as ex:
            log("settore non trovato", e["ticker"], repr(ex)[:80])
        e["sectorCheckedAt"] = TODAY.isoformat()
        n += 1
        time.sleep(PAUSE)
    return n


# codici Bloomberg/abbreviazioni che la ricerca Yahoo per nome non trova
ALIASES_RAW = {
    "SPX": "^GSPC", "S&P500": "^GSPC", "S AND P 500": "^GSPC", "S&P 500": "^GSPC", "NDX": "^NDX",
    "SX5E": "^STOXX50E", "ES50": "^STOXX50E", "EUROSTOXX50": "^STOXX50E", "EURO STOXX 50 Price EUR": "^STOXX50E",
    "NKY": "^N225", "N225": "^N225", "NIKKEI225": "^N225", "FTSE 100 INDEX": "^FTSE", "CAC": "^FCHI", "AEX": "^AEX",
    "FMIB": "FTSEMIB.MI", "FTMIB": "FTSEMIB.MI", "FTSEMIB": "FTSEMIB.MI", "DAX EUR INDEX": "^GDAXI",
    "Korea Stock Exchange KOSPI 200 Index": "^KS200", "EUR/USD": "EURUSD=X",
    "Société Générale S.A.": "GLE.PA", "SG": "GLE.PA", "DBK": "DBK.DE", "STLA": "STLAM.MI", "LDO": "LDO.MI",
    "SPM": "SPM.MI", "BPER": "BPE.MI", "Basket: 1 x Banca Monte dei Paschi di Siena S.p.A.": "BMPS.MI",
    "Terna Rete Elettrica Nazionale S.p.A.": "TRN.MI", "Spotify Technologies SA": "SPOT", "STOXX® Europe 600 (Price) Index (EUR)": "^STOXX",
    "EURO STOXX® Insurance (Price) Index (EUR)": "^SXIE", "STOXX® Europe 600 Health Care (Price) Index (EUR)": "^SXDP",
    "STOXX® Europe 600 Utilities (Price) Index (EUR)": "^SX6P", "STOXX® Europe 600 Automobiles & Parts (Price) Index (EUR)": "^SXAP",
    "EURO STOXX® Utilities (Price) Index (EUR)": "^SX6E", "ALPHABET A": "GOOGL", "Nexi S.p.A.": "NEXI.MI",
    "MicroStrategy Incorporated": "MSTR", "Estee Lauder Cos Inc/The": "EL",
    "SX7E": "^SX7E", "EURO STOXX Banks Price EUR": "^SX7E", "EURO STOXX Utilities": "^SX6E",
    "EURO STOXX ® UTILITIES INDEX": "^SX6E", "EUROSTOXX TECHNOLOGY": "^SX8E",
    "EURO STOXX® Technology (Price) Index (EUR)": "^SX8E", "EUROSTOXX INSURANCE": "^SXIE",
    "EUROSTOXX OIL&GAS": "^SXEE", "EURO STOXX® Oil & Gas (Price) Index (EUR)": "^SXEE",
    "EURO STOXX® Automobiles & Parts (Price) Index (EUR)": "^SXAE", "SD3E": "^SD3E",
    "EUROSTOXX Select Dividend 30": "^SD3E", "EURO STOXX® Select Dividend 30 (Price) Index (EUR)": "^SD3E",
    "STOXX 600 BASIC RESOURCES": "^SXPP", "SXPP": "^SXPP", "STOXX® Europe 600 Basic Resources (Price) Index (EUR)": "^SXPP",
    "STOXX® Europe 600 Basic Resources Index": "^SXPP", "SXEP": "^SXEP", "STOXX® Europe 600 Oil & Gas Index": "^SXEP",
    "STOXX® Europe 600 Oil & Gas (Price) Index (EUR)": "^SXEP", "STOXX® Europe 600 Technology Index": "^SX8P",
    "DJ Stoxx Auto Index": "^SXAP", "DOW JONES STOXX HEALTHCARE INDEX": "^SXDP", "SX6P": "^SX6P",
}
ALIASES = {norm(k): v for k, v in ALIASES_RAW.items()}
FIX = {norm(k): v for k, v in FIX_RAW.items()}


# indici settoriali STOXX: codice del settore; suffisso E = EURO STOXX (area euro), P = STOXX Europe 600
STOXX_SECTORS = [(r"bank|\bban\b", "SX7"), (r"health", "SXD"), (r"utilit", "SX6"), (r"techn", "SX8"), (r"oil|energy", "SXE"),
                 (r"insur", "SXI"), (r"auto", "SXA"), (r"basic res", "SXP"), (r"industrial", "SXN"), (r"construct", "SXO"),
                 (r"telecom", "SXK"), (r"food", "SX3"), (r"chemic", "SX4"), (r"media", "SXM"), (r"retail", "SXR"),
                 (r"travel", "SXT"), (r"personal", "SXQ"), (r"financial serv", "SXF")]


def stoxx_sector(name):
    """'STOXX® Europe 600 Basic Resources (Price) Index (EUR)' -> ^SXPP; 'EURO STOXX Technology' -> ^SX8E.
    Solo indici di prezzo standard: niente decrement, ESG, net/gross return, iSTOXX."""
    n = norm(name)
    if "stoxx" not in n or re.search(r"decrement|istoxx|esg|select|dividend|\bnet\b|\bnr\b|gross|return|\b50\b|global", n):
        return None
    sec = next((code for rx, code in STOXX_SECTORS if re.search(rx, n)), None)
    if not sec:
        return None
    area = "E" if re.search(r"euro ?stoxx|e ?stoxx|\beurostoxx", n) else "P" if re.search(r"600|europe|\bdj stoxx|stoxxeu", n) else None
    return f"^{sec}{area}" if area else None


def ticker_of(m, name):
    """Ticker del sottostante: correzione a mano nella mappa, poi tabella aliases.py, indici settoriali STOXX,
    poi ricerca automatica."""
    e = m.get(core(name) or norm(name)) or {}
    t = e.get("manual") if e.get("manual") is not None else (FIX.get(norm(name)) or stoxx_sector(name) or e.get("ticker"))
    if not t:
        t = ALIASES.get(norm(name))
    return t if t and t != "-" else None


def comparable(ticker, close, strike):
    """Strike e chiusura nella stessa scala? Oltre al rapporto, lo strike deve stare vicino ai prezzi dell'ultimo anno:
    un ETF usato al posto di un indice (EXX1.DE ≈ 27 € per l'EURO STOXX Banks ≈ 260 punti) passerebbe il solo rapporto
    e darebbe −370% dalla barriera."""
    if not 0.1 <= close / strike <= 5:
        return False
    cl = [x[1] for x in fetch_closes(ticker, True) if x[1]] if ticker else []
    if len(cl) >= 40:
        cl = [comparable_close(ticker, x, strike) for x in cl]
        if strike > 3 * max(cl) or strike < min(cl) / 3:
            return False
    return True


def comparable_close(ticker, close, strike):
    """Londra: Yahoo quota in pence (GBp), gli strike sono in sterline."""
    if ticker and ticker.endswith(".L") and strike and close / strike > 20:
        return close / 100
    return close


# ---------------------------------------------------------------- prezzi e volatilità

def stooq_symbol(t):
    if t.startswith("^"):
        return None
    return t.lower() + ".us" if "." not in t else None


STOXX_RE = re.compile(r"^\^(S[XD][A-Z0-9]{2,4})$")  # ^SX7E, ^SXDP, ^SD3E… (non ^STOXX50E/^STOXX, che Yahoo ha)


def stoxx_closes(ticker, cached):
    """Indici STOXX settoriali: Yahoo non ha lo storico, il sito STOXX dà gli ultimi 3 mesi.
    Si uniscono alla cache (data/prices, conservata tra le run) così lo storico cresce fino a un anno."""
    sym = STOXX_RE.match(ticker).group(1).lower()
    old = {d: v for d, v in (cached or {}).get("closes", [])}
    try:
        txt = http_text(f"https://www.stoxx.com/document/Indices/Current/HistoricalData/h_3m{sym}.txt")
        for line in txt.strip().splitlines()[1:]:
            p = line.split(";")
            if len(p) >= 3 and re.match(r"\d{2}\.\d{2}\.\d{4}$", p[0]) and p[2].strip():
                d = f"{p[0][6:10]}-{p[0][3:5]}-{p[0][0:2]}"
                old[d] = float(p[2])
    except Exception as ex:
        log("STOXX fallito", ticker, repr(ex)[:100])
    time.sleep(PAUSE)
    since = (TODAY - timedelta(days=370)).isoformat()
    return sorted((d, v) for d, v in old.items() if d >= since)


def fetch_closes(ticker, offline):
    """[(data, chiusura)] dell'ultimo anno; cache giornaliera in data/prices/ (non pubblicata)."""
    f = PRICES / (re.sub(r"[^A-Za-z0-9._^-]", "_", ticker) + ".json")
    cached = load(f, None)
    if cached and (offline or cached.get("fetchedAt") == TODAY.isoformat()):
        return [tuple(x) for x in cached["closes"]]
    if offline:
        return []
    if STOXX_RE.match(ticker):
        closes = stoxx_closes(ticker, cached)
        if closes:
            dump(f, {"fetchedAt": TODAY.isoformat(), "closes": closes}, compact=True)
        return closes
    closes = []
    try:
        d = http_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range=1y&interval=1d")
        r = d["chart"]["result"][0]
        ts, cl = r.get("timestamp") or [], r["indicators"]["quote"][0].get("close") or []
        closes = [(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), c) for t, c in zip(ts, cl) if c]
    except Exception as ex:
        log("chart Yahoo fallito", ticker, repr(ex)[:100])
    time.sleep(PAUSE)
    if len(closes) < 40 and stooq_symbol(ticker):
        try:
            since = (TODAY - timedelta(days=370)).strftime("%Y%m%d")
            txt = http_text(f"https://stooq.com/q/d/l/?s={stooq_symbol(ticker)}&i=d&d1={since}")
            rows = [r.split(",") for r in txt.strip().splitlines()[1:]]
            closes = [(r[0], float(r[4])) for r in rows if len(r) > 4 and r[4] not in ("", "null")]
        except Exception as ex:
            log("stooq fallito", ticker, repr(ex)[:100])
        time.sleep(PAUSE)
    if closes:
        dump(f, {"fetchedAt": TODAY.isoformat(), "closes": closes}, compact=True)
    return closes


def log_returns(closes):
    c = np.array([x[1] for x in closes], dtype=float)
    return np.diff(np.log(c))


def vols(closes):
    r = log_returns(closes)
    r = r[np.abs(r) <= 0.4]  # salti oltre il 40% in un giorno: dati sbagliati (frazionamenti, cambi di scala), non volatilità
    v1 = float(np.std(r[-252:], ddof=1) * math.sqrt(252)) if len(r) >= 40 else None
    v3 = float(np.std(r[-63:], ddof=1) * math.sqrt(252)) if len(r) >= 20 else None
    return v1, v3


def ticker_stats(t, offline):
    """(chiusure per le correlazioni, voce di stato) di un ticker, o (None, None) senza dati.
    Indici senza storico su Yahoo (VOL_PROXY): volatilità dall'ETF che li replica; l'ultimo valore
    dell'indice resta quello vero se Yahoo lo dà (serve alla distanza), altrimenti manca."""
    cl = fetch_closes(t, offline)
    src = cl
    proxy = None
    if len(cl) < 40 and t in VOL_PROXY:
        src = fetch_closes(VOL_PROXY[t], offline)
        proxy = VOL_PROXY[t]
    if not src:
        return None, None
    v1, v3 = vols(src)
    if v1 is None and v3 is None:
        return None, None
    e = {"vol1y": round(v1, 4) if v1 else None, "vol3m": round(v3, 4) if v3 else None,
         "volUsed": round(max(x for x in (v1, v3) if x is not None), 4),
         "observations": len(src), "lastClose": cl[-1][1] if cl else None, "lastDate": cl[-1][0] if cl else None,
         "updatedAt": NOW}
    if proxy:
        e["volProxy"] = proxy
    return src, e


def correlation(ca, cb):
    """Correlazione dei log-rendimenti a date allineate (solo date comuni)."""
    a, b = dict(ca), dict(cb)
    days = sorted(set(a) & set(b))
    if len(days) < 40:
        return None
    ra = np.diff(np.log([a[d] for d in days]))
    rb = np.diff(np.log([b[d] for d in days]))
    if np.std(ra) == 0 or np.std(rb) == 0:
        return None
    return round(float(np.corrcoef(ra, rb)[0, 1]), 4)


def update_state(certs, m, offline, force):
    st = load(STATE, {})
    if st.get("date") == TODAY.isoformat() and not force:
        log("volatilità già calcolate oggi: riuso", STATE.name)
        return add_new_tickers(st, certs, m, offline)
    tickers = sorted({t for c in certs for n, _, _ in cert_underlyings(c) if (t := ticker_of(m, n))})
    log(f"scarico prezzi per {len(tickers)} ticker")
    closes, und = {}, {}
    for t in tickers:
        cl, e = ticker_stats(t, offline)
        if e is None:
            continue
        closes[t], und[t] = cl, e
    # correlazioni solo per le coppie che compaiono insieme in un certificato
    pairs = set()
    for c in certs:
        ts = sorted({t for n, _, _ in cert_underlyings(c) if (t := ticker_of(m, n)) and t in und})
        pairs |= {(a, b) for i, a in enumerate(ts) for b in ts[i + 1:]}
    corr = {}
    for a, b in sorted(pairs):
        r = correlation(closes[a], closes[b])
        if r is not None:
            corr[f"{a}|{b}"] = r
    st = {"date": TODAY.isoformat(), "updatedAt": NOW, "underlyings": und, "corr": corr}
    dump(STATE, st)
    log(f"volatilità: {len(und)} ticker, {len(corr)} correlazioni")
    return st


def add_new_tickers(st, certs, m, offline):
    """Run successive alla prima del giorno: volatilità e correlazioni solo dei ticker nuovi (es. sottostanti
    di certificati appena arricchiti dalle schede), senza riscaricare gli altri."""
    und, corr = st.setdefault("underlyings", {}), st.setdefault("corr", {})
    tried = set(st.get("tried", []))
    tickers = sorted({t for c in certs for n, _, _ in cert_underlyings(c) if (t := ticker_of(m, n))})
    new = [t for t in tickers if t not in und and t not in tried]
    if not new or offline:
        return st
    log(f"ticker nuovi: {len(new)}")
    closes = {}
    for t in new:
        tried.add(t)
        cl, e = ticker_stats(t, offline)
        if e is None:
            continue
        closes[t], und[t] = cl, e
    for c in certs:
        ts = sorted({t for n, _, _ in cert_underlyings(c) if (t := ticker_of(m, n)) and t in und})
        for i, a in enumerate(ts):
            for b in ts[i + 1:]:
                if (a in closes or b in closes) and f"{a}|{b}" not in corr:
                    ca = closes.get(a) or ticker_stats(a, True)[0]
                    cb = closes.get(b) or ticker_stats(b, True)[0]
                    r = correlation(ca, cb) if ca and cb else None
                    if r is not None:
                        corr[f"{a}|{b}"] = r
    st["tried"] = sorted(tried)
    dump(STATE, st)
    log(f"volatilità aggiunte: {len(closes)} ticker nuovi")
    return st


# ---------------------------------------------------------------- distanza dai prezzi dei sottostanti

def as_num(v):
    """Numero da un campo che una sorgente può aver dato come testo ("60")."""
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def refresh_distance(c, m, st):
    """Per i certificati con distanza non aggiornata dall'emittente (distAt valorizzato): se sono noti
    strike di ogni sottostante e barriera %, ricalcola le distanze dalle ultime chiusure.
    Altrimenti resta l'ultima distanza nota con la sua data (distAt)."""
    det, bp = c.get("underlyingsDetail") or [], as_num(c.get("barrierPct"))
    for u in det:
        if u.get("strike") is not None and not isinstance(u["strike"], (int, float)):
            u["strike"] = as_num(u["strike"])
    # distanza fresca dall'emittente ma solo per alcuni sottostanti (spesso BNP): le mancanti si calcolano
    # dalle chiusure; se una di queste è più vicina alla barriera, il peggiore vero è quello
    if not c.get("distAt") and any(u.get("dist") is not None and not u.get("distCalc") for u in det):
        return fill_missing_distances(c, det, bp, m, st)
    if not det or not bp or not all(u.get("strike") for u in det):
        return False
    if not strike_order_ok(c, det, m, st):
        c["distNote"] = "strike dei sottostanti in ordine non verificabile"
        if c.get("distSource") == "chiusure sottostanti":
            for k in ("distBarrier", "worstName", "distAt", "distSource"):
                c.pop(k, None)
        for x in det:
            x.pop("dist", None)
        return False
    U = st.get("underlyings", {})
    rows = []
    for u in det:
        t = ticker_of(m, u.get("name"))
        v = U.get(t or "")
        if not v or not v.get("lastClose"):
            # manca il prezzo di un sottostante: se il peggiore arriva fresco dall'emittente, si completano gli altri
            return fill_missing_distances(c, det, bp, m, st) if not c.get("distAt") and c.get("distBarrier") is not None else False
        v = {**v, "lastClose": comparable_close(t, v["lastClose"], u["strike"])}
        # strike e chiusura devono essere confrontabili (stessa quotazione e valuta): altrimenti niente distanza
        if not comparable(t, v["lastClose"], u["strike"]):
            c["distNote"] = f"strike di {u.get('name')} non confrontabile con la chiusura di {ticker_of(m, u.get('name'))}"
            if c.get("distSource") == "chiusure sottostanti":  # toglie una distanza ricalcolata in precedenza
                for k in ("distBarrier", "worstName", "distAt", "distSource"):
                    c.pop(k, None)
                for x in det:
                    x.pop("dist", None)
            return False
        rows.append((u, v))
    for u, v in rows:
        u["dist"] = round((1 - u["strike"] * bp / 100 / v["lastClose"]) * 100, 2)
    w = min(rows, key=lambda r: r[0]["dist"])
    c.update({"distBarrier": w[0]["dist"], "worstName": w[0].get("name"),
              "distAt": min(v["lastDate"] for _, v in rows), "distSource": "chiusure sottostanti"})
    c.pop("distNote", None)  # nota di un calcolo precedente non riuscito
    return True


def strike_order_ok(c, det, m, st):
    """UniCredit: gli strike (ordine della pagina) potevano finire sui sottostanti in ordine alfabetico (Eni ↔ Enel).
    Se i rapporti chiusura/strike non stanno tutti tra 0,4 e 2,5 si prova a scambiare gli strike: vale l'abbinamento
    con i rapporti più vicini a 1, se li porta tutti tra 1/3 e 3. Se l'ordine attuale è già il migliore il sottostante
    si è mosso davvero (crollo, rialzo forte) e resta com'è; altrimenti l'ordine non è verificabile (False: niente distanza)."""
    if not 2 <= len(det) <= 4 or "unicredit" not in (c.get("issuer") or "").lower():
        return True
    U, cl = st.get("underlyings", {}), []
    for u in det:
        t = ticker_of(m, u.get("name"))
        v = U.get(t or "")
        if not v or not v.get("lastClose"):
            return True  # ci pensano i controlli successivi
        cl.append((t, v["lastClose"]))
    rat = lambda ks: [comparable_close(t, x, k) / k for (t, x), (k, _) in zip(cl, ks)]
    ks = [(u["strike"], u.get("barrierLevel")) for u in det]
    if all(0.4 <= r <= 2.5 for r in rat(ks)):
        return True
    score = lambda ks: sum(abs(math.log(r)) for r in rat(ks))
    best = min(itertools.permutations(ks), key=score)
    if [k for k, _ in best] == [k for k, _ in ks]:
        return True
    if not all(1 / 3 <= r <= 3 for r in rat(best)):
        return False
    for u, (k, b) in zip(det, best):
        u["strike"] = k
        if b is not None:
            u["barrierLevel"] = b
    return True


def fill_missing_distances(c, det, bp, m, st):
    """Completa le distanze che l'emittente non dà, da strike e ultima chiusura (segnate distCalc).
    Restano quelle dell'emittente; se una calcolata è la più bassa, diventa lei il peggiore."""
    if not bp:
        return False
    U = st.get("underlyings", {})
    # la distanza del peggiore dichiarata dall'emittente, prima di qualsiasi calcolo
    issuer = [u for u in det if u.get("dist") is not None and not u.get("distCalc")]
    if c.get("distSource") == "chiusure sottostanti parziali" and issuer:
        w0 = min(issuer, key=lambda u: u["dist"])
        c.update({"distBarrier": w0["dist"], "worstName": w0.get("name")})
        c.pop("distSource", None)
    # distanze di una scheda letta nei giorni scorsi (es. Leonteq, riletta ogni 3 giorni): si aggiornano dalle chiusure
    stale = bool(c.get("detailAt")) and c["detailAt"][:10] < TODAY.isoformat()
    done = False
    for u in det:
        if u.get("dist") is not None and not u.get("distCalc") and not stale:
            continue
        t = ticker_of(m, u.get("name"))
        v = U.get(t or "")
        if not u.get("strike") or not v or not v.get("lastClose"):
            continue  # resta l'ultima distanza nota
        close = comparable_close(t, v["lastClose"], u["strike"])
        if not comparable(t, close, u["strike"]):
            if u.get("distCalc"):  # toglie una distanza calcolata in precedenza su una scala sbagliata
                u.pop("dist", None)
                u.pop("distCalc", None)
            continue
        u["dist"] = round((1 - u["strike"] * bp / 100 / close) * 100, 2)
        u["distCalc"] = True
        done = True
    known = [u for u in det if u.get("dist") is not None]
    if c.get("distSource") == "chiusure sottostanti parziali":  # il peggiore calcolato può essere stato tolto
        c.pop("distSource")
        if issuer:
            w0 = min(issuer, key=lambda u: u["dist"])
            c.update({"distBarrier": w0["dist"], "worstName": w0.get("name")})
        else:
            c.pop("distBarrier", None)
            c.pop("worstName", None)
    if known:
        w = min(known, key=lambda u: u["dist"])
        if c.get("distBarrier") is None or w["dist"] < c["distBarrier"]:
            c.update({"distBarrier": w["dist"], "worstName": w.get("name"), "distSource": "chiusure sottostanti parziali"})
    return done


# ---------------------------------------------------------------- rendimenti settimanali per il sito

def write_returns(st, weeks=52):
    """docs/data/returns.json: rendimenti logaritmici settimanali (ultime 52 settimane, venerdì di chiusura) di ogni
    sottostante con volatilità, per la correlazione e la simulazione del portafoglio nel sito.
    Settimane senza prezzo = null. Dalla cache dei prezzi: nessuna nuova richiesta."""
    import math
    ends = [TODAY - timedelta(days=(TODAY.weekday() - 4) % 7 + 7 * k) for k in range(weeks, -1, -1)]  # venerdì
    keys = [d.isoformat() for d in ends]
    out = {}
    for t in sorted(st.get("underlyings", {})):
        cl = ticker_stats(t, True)[0] or []
        if len(cl) < 40:
            continue
        last, i, row = {}, 0, []
        for k in keys:  # ultima chiusura entro ogni venerdì
            while i < len(cl) and cl[i][0] <= k:
                last["v"] = cl[i][1]
                i += 1
            row.append(last.get("v"))
        r = [round(math.log(b / a), 4) if a and b and a > 0 and b > 0 and a != b else (0.0 if a and b else None)
             for a, b in zip(row, row[1:])]
        if sum(x is not None for x in r) >= 26:
            out[t] = r
    dump(RETURNS, {"version": 1, "updatedAt": NOW, "weeks": keys[1:], "returns": out}, compact=True)
    log(f"rendimenti settimanali: {len(out)} sottostanti")


# ---------------------------------------------------------------- Monte Carlo

def nearest_corr(c):
    """Matrice di correlazione definita positiva più vicina (autovalori tagliati, diagonale 1)."""
    w, v = np.linalg.eigh((c + c.T) / 2)
    w = np.clip(w, 1e-6, None)
    a = v @ np.diag(w) @ v.T
    d = np.sqrt(np.diag(a))
    a = a / np.outer(d, d)
    np.fill_diagonal(a, 1.0)
    return a


def cholesky(c):
    try:
        return np.linalg.cholesky(c), False
    except np.linalg.LinAlgError:
        return np.linalg.cholesky(nearest_corr(c)), True


def seed_of(isin):
    return int(hashlib.sha256(isin.encode()).hexdigest()[:8], 16)


def mc_hold(levels, sig, corr, T, continuous, seed):
    """Probabilità che tutti i sottostanti restino sopra la barriera.

    levels: S0/B per sottostante; sig: volatilità annue; corr: matrice di correlazione.
    Moto browniano geometrico con drift 0 sul prezzo: ln S_t/B = ln L - σ²t/2 + σ W_t.
    """
    rng = np.random.default_rng(seed)
    L, _ = cholesky(corr)
    x0 = np.log(levels)
    if not continuous:
        z = rng.standard_normal((N_EUROPEAN, len(levels))) @ L.T
        xT = x0 - 0.5 * sig ** 2 * T + sig * math.sqrt(T) * z
        return float(np.mean(np.all(xT >= 0, axis=1)))
    if np.any(x0 < 0):
        return 0.0  # barriera continua già toccata
    steps = max(1, int(math.ceil(T * 252)))
    dt = T / steps
    x = np.tile(x0, (N_CONTINUOUS, 1))
    alive = np.ones(N_CONTINUOUS, dtype=bool)
    drift, vol = -0.5 * sig ** 2 * dt, sig * math.sqrt(dt)
    for _ in range(steps):
        x += drift + vol * (rng.standard_normal((N_CONTINUOUS, len(levels))) @ L.T)
        alive &= np.all(x >= 0, axis=1)
    return float(np.mean(alive))


def years_to(d):
    try:
        return (date.fromisoformat(d) - TODAY).days / 365.25
    except Exception:
        return None


def risk_for(c, m, st):
    """Campi di rischio di un certificato (None dove mancano i dati)."""
    und = cert_underlyings(c)
    U = st.get("underlyings", {})
    rows = []
    for name, dist, _ in und:
        t = ticker_of(m, name)
        v = U.get(t) if t else None
        rows.append({"name": name, "ticker": t, "vol1y": v and v["vol1y"], "vol3m": v and v["vol3m"],
                     "dist": dist, "_vol": v and v["volUsed"]})
    out = {"probBarrierHold": None, "probMethod": None, "probHorizonYears": None, "worstVol": None,
           "underlyingsRisk": [{k: r[k] for k in ("name", "ticker", "vol1y", "vol3m", "dist")} for r in rows] or None,
           "riskAt": NOW}
    T = years_to(c.get("maturity"))
    dist = c.get("distBarrier")
    # il prezzo non serve: la probabilità dipende da distanza, volatilità e tempo (prima mancava a chi era senza prezzo)
    if T is None or T <= 0 or dist is None or not rows:
        return out
    # capitale protetto, barriera dal 100% in su o reverse bonus (si perde se il sottostante sale): la «tenuta della
    # barriera» del modello non ha senso
    kind = " ".join(str(c.get(k) or "") for k in ("type", "typeMarket", "category", "commercialName"))
    bp = as_num(c.get("barrierPct"))
    if c.get("category") == "Protetto" or re.search(r"protet|protection|garantit|capital ?prot|reverse(?! ?conv)", kind, re.I) \
            or (bp is not None and bp >= 100):
        return out
    T = min(T, 15.0)
    continuous = c.get("barrierType") == "continua"
    full = all(r["dist"] is not None and r["_vol"] for r in rows)
    # distanze per sottostante che non tornano con quella del peggiore (es. Vontobel letta giorni prima): solo il peggiore
    if full and abs(min(r["dist"] for r in rows) - dist) > 2:
        full = False
    if full:
        sel = rows
        method = "mc_continua" if continuous else "mc_europea"
    else:
        # nota solo la distanza del peggiore: un solo sottostante (limite superiore se sono più d'uno)
        wn = c.get("worstName")
        w = next((r for r in rows if wn and r["name"] == wn), None) or (rows[0] if len(rows) == 1 else None)
        if w is not None and w["_vol"]:
            vol = w["_vol"]
        elif len(rows) > 1 and all(r["_vol"] for r in rows):
            vol = max(r["_vol"] for r in rows)  # peggiore non identificato: la vol più alta (prudente)
            out["probNote"] = "peggiore non identificato: usata la volatilità più alta tra i sottostanti"
        else:
            return out
        sel = [{"name": w["name"] if w else None, "dist": dist, "_vol": vol, "ticker": w and w["ticker"]}]
        method = ("mc_continua" if continuous else "mc_europea") if len(rows) == 1 else "solo_peggiore"
    dists = np.array([r["dist"] for r in sel], dtype=float)
    if np.any(dists >= 100):
        return out
    levels = 1.0 / (1.0 - dists / 100.0)
    sig = np.array([r["_vol"] for r in sel], dtype=float)
    n = len(sel)
    corr = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = sorted((sel[i]["ticker"] or "", sel[j]["ticker"] or ""))
            rho = st.get("corr", {}).get(f"{a}|{b}")
            if a == b and a:
                rho = 1.0
            corr[i, j] = corr[j, i] = rho if rho is not None else 0.0  # correlazione ignota: 0 (prudente)
    p = mc_hold(levels, sig, corr, T, continuous, seed_of(c["isin"]))
    if c.get("distAt") and (TODAY - date.fromisoformat(c["distAt"][:10])).days > 3:
        out["probNote"] = ((out.get("probNote") + "; ") if out.get("probNote") else "") + \
            f"distanza dalla barriera del {c['distAt'][:10]}"
    worst = int(np.argmin(dists))
    out.update({"probBarrierHold": round(p, 3), "probMethod": method, "probHorizonYears": round(T, 2),
                "worstVol": round(float(sig[worst]), 4)})
    return out


# ---------------------------------------------------------------- main

def main():
    offline = "--offline" in sys.argv
    force = "--force" in sys.argv
    meta = json.loads(DATA.read_text())
    certs = meta["certs"]
    # solo i sottostanti dei certificati con distanza dalla barriera: per gli altri la probabilità non si calcola
    unds = all_underlyings([c for c in certs if c.get("distBarrier") is not None or c.get("underlyingsDetail")])
    log(f"{len(certs)} certificati, {len(unds)} sottostanti distinti")
    first_today = load(STATE, {}).get("date") != TODAY.isoformat() or force
    m = update_map(unds, offline, only_new=not first_today)
    st = update_state(certs, m, offline, force)
    t0, n_prob, n_dist = time.time(), 0, 0
    for c in certs:
        for k in ("probBarrierHold", "probMethod", "probHorizonYears", "worstVol", "underlyingsRisk", "riskAt", "probNote"):
            c.pop(k, None)
        n_dist += refresh_distance(c, m, st)
        r = risk_for(c, m, st)
        c.update({k: v for k, v in r.items() if k != "probNote" or v})
        n_prob += r["probBarrierHold"] is not None
    write_returns(st)
    meta["riskAt"] = NOW
    DATA.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    mapped = sum(1 for k in unds if ticker_of(m, unds[k]["name"]))
    log(f"sottostanti mappati {mapped}/{len(unds)}; certificati con probabilità {n_prob}; distanze ricalcolate {n_dist}; MC {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
