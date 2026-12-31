"""English section (docs/en/): landing page with a short guide and English versions of the main collections.

Called by seo.py after the Italian collections are built. Each English page points to its Italian twin (hreflang) and vice versa:
the Italian pages get the link from seo.flush() through en_map(). Data tables link to the Italian certificate pages.
Informational only: every page carries WARN_EN ("not a recommendation"); no advice words.
"""
import json
import re
from statistics import median

SITE = "https://radarcertificati.com"

FAM_EN = {
    "cash-collect": "Cash Collect", "phoenix": "Phoenix", "express-autocallable": "Express and Autocallable", "credit-linked": "Credit Linked",
    "capitale-protetto": "capital protected", "bonus-cap": "Bonus Cap", "reverse-convertible": "Reverse Convertible", "discount": "Discount",
    "twin-win": "Twin Win", "airbag": "Airbag", "digital": "Digital", "leva": "leverage (Turbo, Mini Future)", "maxi-cash-collect": "Maxi Cash Collect",
    "low-barrier": "Low Barrier", "fixed-cash-collect": "Fixed Cash Collect (unconditional coupon)", "top-bonus": "Top Bonus", "step-down": "Step Down",
    "recovery": "Recovery", "outperformance": "Outperformance", "tracker-benchmark": "Tracker and Benchmark",
}
SECT_EN = {
    "Assicurazioni": "Insurance", "Auto": "Automotive", "Banche": "Banks", "Consumi e lusso": "Consumer and luxury", "Crypto": "Crypto",
    "Energia": "Energy", "Finanza": "Financials", "Indici": "Indices", "Industria e difesa": "Industrials and defence",
    "Materie prime": "Commodities", "Salute": "Healthcare", "Tassi e credito": "Rates and credit", "Tecnologia": "Technology",
    "Telecom e media": "Telecom and media", "Trasporti e turismo": "Transport and travel", "Utility": "Utilities", "Valute": "Currencies",
}
SPECIAL_EN = {
    "cedola-mensile": ("monthly-coupon", "Certificates with monthly coupons", "paying a monthly coupon"),
    "cedola-trimestrale": ("quarterly-coupon", "Certificates with quarterly coupons", "paying a quarterly coupon"),
    "effetto-memoria": ("memory-coupon", "Certificates with memory coupon", "with memory effect on coupons"),
    "cedole-piu-alte": ("highest-coupons", "Certificates sorted by annual coupon", "sorted by annual coupon"),
    "cedola-dal-8-per-cento": ("coupon-8-percent", "Certificates with an annual coupon of 8% or more", "with an annual coupon of 8% or more"),
    "cedola-dal-10-per-cento": ("coupon-10-percent", "Certificates with an annual coupon of 10% or more", "with an annual coupon of 10% or more"),
    "cedola-dal-12-per-cento": ("coupon-12-percent", "Certificates with an annual coupon of 12% or more", "with an annual coupon of 12% or more"),
    "capitale-protetto-con-cedola": ("capital-protected-with-coupon", "Capital protected certificates with coupon", "capital protected with a coupon"),
    "sotto-la-pari": ("below-par", "Certificates trading below par", "trading below par"),
    "barriera-bassa": ("deep-barrier", "Certificates with a deep barrier", "with a deep capital barrier"),
    "nuove-emissioni": ("new-issues", "New certificate issues", "recently issued"),
    "in-scadenza": ("maturing-soon", "Certificates maturing soon", "maturing soon"),
    "scadenza-2027": ("maturity-2027", "Certificates maturing in 2027", "maturing in 2027"),
    "scadenza-2028": ("maturity-2028", "Certificates maturing in 2028", "maturing in 2028"),
    "scadenza-2029": ("maturity-2029", "Certificates maturing in 2029", "maturing in 2029"),
    "su-azioni-italiane": ("on-italian-stocks", "Certificates on Italian stocks", "on Italian stocks (Borsa Italiana)"),
    "su-azioni-americane": ("on-us-stocks", "Certificates on US stocks", "on US stocks"),
    "su-azioni-europee": ("on-eurozone-stocks", "Certificates on euro area stocks", "on euro area stocks"),
    "certificati-in-dollari": ("usd-certificates", "Certificates denominated in US dollars", "denominated in US dollars"),
    "mercato-sedex": ("sedex-market", "Certificates listed on SeDeX (Borsa Italiana)", "listed on SeDeX"),
    "mercato-cert-x": ("cert-x-market", "Certificates listed on Cert-X (EuroTLX)", "listed on Cert-X"),
    "singolo-sottostante": ("single-underlying", "Certificates on a single underlying", "on a single underlying"),
}
UND_MAX = 60  # English pages for the most followed underlyings

WARN_EN = ('<p class="warn" id="disclaimer"><b>Not a recommendation.</b> This page is for information only: public data and automatic '
           'calculations, which may contain errors or delays. It is not investment advice and does not say whether a product suits you. '
           'Certificates are complex products: you can lose part or all of the capital, and you bear the issuer credit risk. '
           'Before investing read the KID and the final terms on the issuer website. <a href="/note-legali">Legal notes (Italian)</a></p>')


def esc(s):
    return (str(s or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def pct(v, d=2):
    if v is None:
        return None
    try:
        return f"{float(v):,.{d}f}%"
    except (TypeError, ValueError):
        return None


def day(s):
    s = str(s or "")[:10]
    return f"{s[8:10]}/{s[5:7]}/{s[0:4]}" if len(s) == 10 else ""


def en_map(groups):
    """{Italian slug: (English slug, h1, what)} for the collections that get an English page."""
    m = {}
    for h in groups.get("families", []):
        if h["slug"] in FAM_EN:
            n = FAM_EN[h["slug"]]
            m[h["slug"]] = ({"capitale-protetto": "capital-protected", "leva": "leverage"}.get(h["slug"], h["slug"]), f"{n[0].upper() + n[1:]} certificates" if n[0].islower() else f"{n} certificates", f"of type {n}")
    for h in groups.get("issuers", []):
        name = h["name"].replace("Certificati ", "", 1)
        m[h["slug"]] = ("issuer-" + h["slug"].replace("emittente-", "", 1), f"Certificates issued by {name}", f"issued by {name}")
    for h in groups.get("unds", [])[:UND_MAX]:
        name = h["name"].replace("Certificati su ", "", 1)
        m[h["slug"]] = ("on-" + h["slug"].replace("su-", "", 1), f"Certificates on {name}", f"on {name}")
    for h in groups.get("sectors", []):
        it = h["name"].replace("Certificati del settore ", "").replace("Certificati settore ", "").replace("Settore ", "")
        en = next((v for k, v in SECT_EN.items() if k.lower() == it.lower() or h["slug"] == "settore-" + re.sub(r"[^a-z0-9]+", "-", k.lower()).strip("-")), None)
        if en:
            m[h["slug"]] = ("sector-" + re.sub(r"[^a-z0-9]+", "-", en.lower()).strip("-"), f"Certificates in the {en.lower()} sector", f"in the {en.lower()} sector")
    for h in groups.get("special", []):
        if h["slug"] in SPECIAL_EN:
            m[h["slug"]] = SPECIAL_EN[h["slug"]]
    return m


def head_alt(it_slug, emap):
    """hreflang links for an Italian collection page that has an English twin."""
    if it_slug not in emap:
        return ""
    return (f'<link rel="alternate" hreflang="it" href="{SITE}/certificati/{it_slug}">'
            f'<link rel="alternate" hreflang="en" href="{SITE}/en/certificates/{emap[it_slug][0]}">'
            f'<link rel="alternate" hreflang="x-default" href="{SITE}/certificati/{it_slug}">')


def page_en(title, desc, url, it_url, body, ld=None):
    js = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c") if ld else ""
    title = title if len(title) <= 70 else title[:69].rstrip() + "…"
    desc = re.sub(r"\s+", " ", desc).strip()
    desc = desc if len(desc) <= 160 else desc[:159].rstrip() + "…"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{url}"><link rel="alternate" hreflang="it" href="{it_url}"><link rel="alternate" hreflang="x-default" href="{it_url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Radar Certificati"><meta property="og:locale" content="en_GB">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/og.png?v=1"><meta name="twitter:card" content="summary_large_image">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<link rel="icon" href="/icon.svg?v=10" type="image/svg+xml"><link rel="stylesheet" href="/seo.css?v=6">
{f'<script type="application/ld+json">{js}</script>' if ld else ""}
</head><body>
<header class="top"><div><a class="brand" href="/en/"><img src="/icon-64.png" alt="" width="32" height="32">Radar Certificati</a>
<nav><a href="/en/">Home (EN)</a><a href="/en/certificates/">Collections</a><a href="/">Screener (Italian)</a><a href="{it_url}" hreflang="it" lang="it">Italiano</a></nav></div></header>
<main>{body}{WARN_EN}</main>
<footer class="foot"><div><p>Radar Certificati is a free, independent screener of the investment certificates (structured products) listed in Italy
on SeDeX (Borsa Italiana) and Cert-X/EuroTLX (Euronext), updated every trading day at 09:35 and 16:15 Rome time. No registration, no fees.</p>
<p><b>Disclaimer.</b> Information only: no investment advice, no recommendation, no solicitation. Lists are automatic orderings by the stated criterion.
Data come from public sources (issuers, Borsa Italiana, Euronext) and may be incomplete or delayed.</p>
<p><a href="/en/">English home</a> · <a href="/en/certificates/">All English collections</a> · <a href="/metodologia" lang="it">Methodology (Italian)</a> · <a href="/dati-aperti" lang="it">Open data</a> · <a href="/note-legali" lang="it">Legal notes</a></p></div></footer>
</body></html>"""


def stats_en(cs, what):
    n = len(cs)
    iss = len({c.get("issuer") for c in cs if c.get("issuer")})
    cp = [c["couponPa"] for c in cs if c.get("couponPa")]
    bp = [c["barrierPct"] for c in cs if c.get("barrierPct") and 0 < c["barrierPct"] <= 100]
    ds = [c["distBarrier"] for c in cs if c.get("distBarrier") is not None and -100 <= c["distBarrier"] <= 100]
    s = f"The radar follows <b>{n}</b> certificates {esc(what)} from {iss} issuer{'s' if iss != 1 else ''}"
    if cp:
        s += f"; median annual coupon <b>{pct(median(cp))}</b>"
    if bp:
        s += f", median capital barrier {pct(median(bp), 0)} of the initial level"
    if ds:
        s += f", median distance of the worst underlying from the barrier {pct(median(ds), 1)}"
    return s + "."


def table_en(cs, rows=60):
    tr = []
    for c in cs[:rows]:
        d, p = c.get("distBarrier"), c.get("probBarrierHold")
        und = ", ".join((c.get("underlyings") or [])[:3]) + (" …" if len(c.get("underlyings") or []) > 3 else "")
        tr.append(f'<tr><td><a href="/certificato/{c["isin"]}" hreflang="it">{c["isin"]}</a></td><td>{esc((c.get("type") or "")[:38])}</td>'
                  f'<td>{esc(und)}</td><td>{esc(c.get("issuer"))}</td><td class="r">{pct(c.get("couponPa")) or "–"}</td>'
                  f'<td class="r">{pct(c.get("barrierPct"), 0) or "–"}</td><td class="r{" bad" if d is not None and d < 0 else ""}">{pct(d, 1) or "–"}</td>'
                  f'<td class="r">{day(c.get("maturity")) or "–"}</td><td class="r">{f"{round(p * 100)}%" if p is not None else "–"}</td></tr>')
    more = f"Showing {min(rows, len(cs))} of {len(cs)}. " if len(cs) > rows else ""
    return ('<div class="tw"><table><thead><tr><th>ISIN</th><th>Type</th><th>Underlyings</th><th>Issuer</th><th class="r">Annual coupon</th>'
            '<th class="r">Barrier</th><th class="r">Distance</th><th class="r">Maturity</th><th class="r">Barrier hold prob.</th></tr></thead><tbody>'
            + "".join(tr) + f'</tbody></table></div><p class="note">{more}Distance = how far the worst underlying is above the capital barrier. '
            "Barrier hold probability = statistical estimate (Monte Carlo on historical volatility) that the barrier holds until maturity. "
            "Certificate pages are in Italian.</p>")


def faq_en(cs, what):
    cp = sorted(c["couponPa"] for c in cs if c.get("couponPa"))
    q = [(f"How many certificates {what} are listed in Italy?",
          f"The radar currently follows {len(cs)} certificates {what} listed on SeDeX (Borsa Italiana) and Cert-X (EuroTLX). The list is refreshed twice every trading day.")]
    if cp:
        q.append((f"What annual coupon do certificates {what} pay?",
                  f"The median annual coupon is {pct(median(cp))}, ranging from {pct(cp[0])} to {pct(cp[-1])}. Coupons are gross and usually conditional: "
                  "they are paid only if the worst underlying is above the coupon trigger on the observation date. Higher coupons come with higher risks."))
    q.append((f"What are the risks of certificates {what}?",
              "If the worst underlying ends below the capital barrier at maturity, the repayment follows its fall and part or all of the capital can be lost. "
              "Certificates also carry the credit risk of the issuer, and before maturity the market price can be well below the nominal value."))
    return q


GUIDE_EN = [
    ("What are investment certificates?",
     "Certificates are securitised derivatives issued by banks. They follow one or more underlyings (shares, indices, rates, commodities) with predefined "
     "rules on coupons, capital barrier and repayment. In Italy they trade like shares on SeDeX (Borsa Italiana) and Cert-X/EuroTLX (Euronext)."),
    ("How does a Cash Collect certificate work?",
     "It pays a periodic coupon if, on each observation date, the worst underlying is above the coupon trigger. At maturity it repays the nominal value if "
     "the worst underlying is above the capital barrier; otherwise the repayment follows the performance of the worst underlying."),
    ("What is the memory effect?",
     "With memory, a coupon that is not paid because the underlying is below the trigger is not lost: it is paid later, together with the current one, "
     "on the first date the condition is met again."),
    ("What is a Phoenix or an Autocallable certificate?",
     "Phoenix certificates combine conditional coupons with possible early redemption (autocall): if on an observation date the underlyings are above "
     "the autocall level, the certificate is repaid early at nominal value plus the coupon."),
    ("What does the capital barrier mean?",
     "It is the level, as a percentage of the initial value of the underlying, below which capital protection is lost. A European barrier is observed "
     "only at maturity; a continuous (American) barrier is observed every day and a single touch is final."),
    ("What does worst of mean?",
     "With several underlyings, coupons and repayment depend on the one performing worst. More underlyings increase the chance that one of them falls below the barrier."),
    ("What is the issuer risk?",
     "A certificate is a debt of the issuing bank: if the issuer defaults, coupons and capital may not be paid regardless of the underlyings. "
     "The radar shows the issuer of every certificate."),
    ("How are certificates taxed in Italy?",
     "For Italian residents, coupons, premiums and capital gains on certificates are generally taxed at 26% and are classed as 'redditi diversi', "
     "so they can be offset against capital losses. Tax treatment depends on individual circumstances."),
    ("How does Radar Certificati work?",
     "Every trading day at 09:35 and 16:15 Rome time a robot collects prices and terms from issuers, Borsa Italiana and Euronext, computes the distance "
     "of the worst underlying from the barrier and estimates the probability that the barrier holds (Monte Carlo on historical volatility). "
     "It is free, needs no registration and does not give advice."),
    ("Can I download the data?",
     "Yes: the full list is available as CSV and JSON on the open data page, updated every trading day."),
]


def write(docs, groups, hubc, emap, today):
    """Write docs/en/: landing page, collections index and English collections. Returns the list of English URLs (for the sitemap)."""
    out = docs / "en"
    import shutil
    shutil.rmtree(out, ignore_errors=True)
    (out / "certificates").mkdir(parents=True)
    urls = []
    date = today.strftime("%d/%m/%Y")
    pages = []
    for it_slug, (en_slug, h1, what) in emap.items():
        if it_slug not in hubc:
            continue
        cs = hubc[it_slug]
        if len(cs) < 3:
            continue
        pages.append((it_slug, en_slug, h1, what, cs))
    links = lambda kind: "".join(f'<li><a href="/en/certificates/{e}">{esc(h)}</a> ({len(cs)})</li>' for i, e, h, w, cs in pages if kind(i))
    sections = [("Types", lambda i: i in FAM_EN), ("Lists", lambda i: i in SPECIAL_EN), ("Issuers", lambda i: i.startswith("emittente-")),
                ("Sectors", lambda i: i.startswith("settore-")), ("Underlyings", lambda i: i.startswith("su-") and i not in SPECIAL_EN)]
    nav = "".join(f'<h2>{t}</h2><ul class="tags">{links(k)}</ul>' for t, k in sections)
    for it_slug, en_slug, h1, what, cs in pages:
        url, it_url = f"{SITE}/en/certificates/{en_slug}", f"{SITE}/certificati/{it_slug}"
        qs = faq_en(cs, what)
        desc = re.sub("<[^>]+>", "", stats_en(cs, what))
        desc = (desc if len(desc) <= 130 else desc[:129].rsplit(" ", 1)[0].rstrip(",;") + "…") + " Free, no registration."
        ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "url": url, "inLanguage": "en", "description": desc,
               "dateModified": today.isoformat(), "isPartOf": {"@type": "WebSite", "name": "Radar Certificati", "url": SITE + "/"},
               "mainEntity": {"@type": "ItemList", "numberOfItems": len(cs), "itemListElement": [
                   {"@type": "ListItem", "position": i + 1, "url": f"{SITE}/certificato/{c['isin']}", "name": c["isin"]} for i, c in enumerate(cs[:60])]}},
              {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "en", "mainEntity": [
                  {"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in qs]},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/en/"},
                  {"@type": "ListItem", "position": 2, "name": "Collections", "item": SITE + "/en/certificates/"},
                  {"@type": "ListItem", "position": 3, "name": h1, "item": url}]}]
        body = (f'<p class="crumbs"><a href="/en/">Radar Certificati</a> › <a href="/en/certificates/">Collections</a> › {esc(h1)}</p>'
                f'<h1>{esc(h1)}</h1><p class="sub">Updated {date} · market data twice a day · free, no registration · <a href="/certificati/{it_slug}" hreflang="it" lang="it">versione italiana</a></p>'
                f'<p class="lead">{stats_en(cs, what)}</p>'
                '<p class="note">Automatic ordering by annual coupon: not a recommendation. <a href="#disclaimer">Disclaimer</a></p>'
                '<div class="btns"><a class="btn primary" href="/">Filter and compare in the screener (Italian)</a></div>'
                f'<h2>Certificates {esc(what)} by annual coupon</h2>' + table_en(cs)
                + "<h2>Frequently asked questions</h2>" + "".join(f"<details open><summary>{esc(a)}</summary><p>{esc(b)}</p></details>" for a, b in qs)
                + "<h2>Other collections</h2>" + nav)
        title = f"{h1}: {len(cs)} compared" + (" | Radar Certificati" if len(h1) < 38 else "")
        (out / "certificates" / f"{en_slug}.html").write_text(page_en(title, desc, url, it_url, body, ld))
        urls.append(url)
    # collections index
    url = f"{SITE}/en/certificates/"
    body = ('<p class="crumbs"><a href="/en/">Radar Certificati</a> › Collections</p><h1>Investment certificates listed in Italy: all collections</h1>'
            f'<p class="lead">{len(pages)} collections of certificates listed on SeDeX and Cert-X, by type, issuer, sector and underlying. Updated {date}.</p>' + nav)
    (out / "certificates" / "index.html").write_text(page_en("Certificates listed in Italy: collections by type, issuer, underlying", 
        "All collections of investment certificates listed in Italy (SeDeX, Cert-X): Cash Collect, Phoenix, Express, capital protected, by issuer and underlying.",
        url, f"{SITE}/certificati/", body))
    urls.append(url)
    # landing
    n = sum(1 for _ in hubc.get("__all__", []))
    url = f"{SITE}/en/"
    ld = [{"@context": "https://schema.org", "@type": "WebApplication", "name": "Radar Certificati", "url": SITE + "/", "inLanguage": ["it", "en"],
           "applicationCategory": "FinanceApplication", "operatingSystem": "Web", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
           "description": "Free screener of the investment certificates listed in Italy (SeDeX, Cert-X)."},
          {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "en", "mainEntity": [
              {"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in GUIDE_EN]}]
    body = (f'<h1>Investment certificates listed in Italy: free screener</h1>'
            f'<p class="lead">Radar Certificati follows <b>{n:,}</b> certificates (structured products) listed on SeDeX of Borsa Italiana and Cert-X/EuroTLX of Euronext: '
            'Cash Collect, Phoenix, Express and Autocallable, capital protected, Bonus Cap and more, from more than 30 issuers. For each one: annual coupon, '
            'payment frequency, memory effect, capital barrier, distance of the worst underlying from the barrier, maturity, bid/ask and an estimated '
            'probability that the barrier holds. Free, independent, no registration.</p>'
            '<div class="btns"><a class="btn primary" href="/">Open the screener (Italian)</a><a class="btn" href="/en/certificates/">Browse collections</a></div>'
            '<h2>Guide to certificates</h2>' + "".join(f"<details open><summary>{esc(a)}</summary><p>{esc(b)}</p></details>" for a, b in GUIDE_EN)
            + nav)
    (out / "index.html").write_text(page_en("Certificates listed in Italy: free screener | Radar Certificati",
        f"Free screener of {n:,} investment certificates listed in Italy (SeDeX, Cert-X): coupons, barriers, maturities, distance from barrier. No registration.",
        url, SITE + "/", body, ld))
    urls.append(url)
    return urls
