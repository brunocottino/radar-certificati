"""Resoconto settimanale automatico del mercato dei certificati: docs/settimana/<anno>-<settimana>.html + indice.

Ogni giro del robot riscrive la pagina della settimana in corso; quelle delle settimane passate restano (archivio che si allunga da solo).
Solo numeri e fatti (nuove emissioni, cedole e rimborsi in calendario, variazioni delle statistiche): nessuna parola da consiglio.
"""
import json
import re
from collections import Counter
from datetime import date, timedelta
from statistics import median

import seo
from seo import SITE, TODAY, esc, pct, page, day

OUT = seo.DOCS / "settimana"
HIST = seo.DOCS / "data" / "stats-history.json"
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def it(n):
    return f"{n:,}".replace(",", ".")


def dlong(d):
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def slug_of(d):
    y, w, _ = d.isocalendar()
    return f"{y}-{w:02d}"


def main(certs, first):
    OUT.mkdir(parents=True, exist_ok=True)
    y, w, _ = TODAY.isocalendar()
    mon = TODAY - timedelta(days=TODAY.weekday())
    sun = mon + timedelta(days=6)
    slug = slug_of(TODAY)
    live = [c for c in certs if not c.get("expired")]

    # nuove emissioni della settimana (comparse da lunedì)
    new = sorted([c for c in live if first.get(c["isin"], "") >= mon.isoformat()],
                 key=lambda c: (first.get(c["isin"], ""), c["isin"]), reverse=True)
    by_iss = Counter(c.get("issuer") or "n.d." for c in new)
    by_type = Counter(c.get("type") or "n.d." for c in new)
    cp = [c["couponPa"] for c in new if c.get("couponPa")]
    unds = Counter(u for c in new for u in (c.get("underlyings") or []))

    # calendario dei prossimi 7 giorni
    nx = (TODAY + timedelta(days=7)).isoformat()
    t0 = TODAY.isoformat()
    cpn = [c for c in live if t0 <= (c.get("nextCouponDate") or "") <= nx]
    call = [c for c in live if t0 <= (c.get("nextCallDate") or "") <= nx]
    mat = [c for c in live if t0 <= (c.get("maturity") or "") <= nx]

    # statistiche: oggi contro 7 giorni fa
    try:
        hist = json.loads(HIST.read_text())
    except (OSError, ValueError):
        hist = []
    now = hist[-1] if hist else {}
    prev = next((h for h in reversed(hist) if h["date"] <= (TODAY - timedelta(days=7)).isoformat()), None)

    def delta(k, unit="%", d=1):
        if not prev or now.get(k) is None or prev.get(k) is None:
            return ""
        x = now[k] - prev[k]
        return f" ({'+' if x >= 0 else '−'}{abs(x):.{d}f}{unit} in 7 giorni)".replace(".", ",")

    rows = "".join(
        f'<tr><td><a href="/certificato/{c["isin"]}">{c["isin"]}</a></td><td>{esc(c.get("issuer") or "")}</td><td>{esc(c.get("type") or "")}</td>'
        f'<td>{esc(", ".join((c.get("underlyings") or [])[:3]))}</td><td class="r">{pct(c["couponPa"]) if c.get("couponPa") else "–"}</td>'
        f'<td class="r">{pct(c["barrierPct"], 0) if c.get("barrierPct") else "–"}</td><td class="r">{day(c["maturity"]) if c.get("maturity") else "–"}</td></tr>'
        for c in new[:40])
    lead = (f"Dal {dlong(mon)} al {dlong(min(sun, TODAY))} sono comparsi sul mercato italiano {it(len(new))} nuovi certificati d'investimento"
            + (f", con una cedola annua mediana del {pct(median(cp), 1)}" if cp else "")
            + (f". L'emittente più attivo è {esc(by_iss.most_common(1)[0][0])} ({it(by_iss.most_common(1)[0][1])})" if new else "")
            + f". Nei prossimi 7 giorni {it(len(cpn))} certificati hanno una data di cedola, {it(len(call))} una data di possibile rimborso "
            f"anticipato e {it(len(mat))} arrivano a scadenza. Dati di Radar Certificati aggiornati al {TODAY.strftime('%d/%m/%Y')}.")
    kv = [("Certificati seguiti", f"{it(now.get('certificati', len(live)))}" + (delta("certificati", "", 0) if prev else "")),
          ("Cedola annua mediana", f"{pct(now.get('cedolaMediana') or 0, 1)}{delta('cedolaMediana', ' punti')}"),
          ("Sotto la barriera", f"{pct(now.get('sottoBarrieraPct') or 0, 1)}{delta('sottoBarrieraPct', ' punti')}"),
          ("Nuovi questa settimana", it(len(new)))]
    body = (f'<p class="crumbs"><a href="/">Radar Certificati</a> › <a href="/settimana/">La settimana dei certificati</a> › Settimana {w}/{y}</p>'
            f'<h1>Certificati: la settimana {w} del {y}</h1><p class="sub">Dal {dlong(mon)} al {dlong(sun)} · aggiornata ogni giorno di borsa</p>'
            f'<p class="lead">{lead}</p>'
            '<div class="card"><dl class="kv">' + "".join(f"<div><dt>{esc(k)}</dt><dd>{v}</dd></div>" for k, v in kv) + "</dl></div>")
    if new:
        body += ("<h2>Nuove emissioni per emittente</h2><p>" + ", ".join(f"{esc(k)} {it(v)}" for k, v in by_iss.most_common(10)) + ".</p>"
                 "<h2>Per tipologia</h2><p>" + ", ".join(f"{esc(k)} {it(v)}" for k, v in by_type.most_common(8)) + ".</p>"
                 + ("<h2>Sottostanti più usati nelle nuove emissioni</h2><p>" + ", ".join(f"{esc(k)} {it(v)}" for k, v in unds.most_common(10)) + ".</p>" if unds else "")
                 + f'<h2>I nuovi certificati della settimana</h2><div class="tw"><table><thead><tr><th>ISIN</th><th>Emittente</th><th>Tipologia</th>'
                 f'<th>Sottostanti</th><th class="r">Cedola</th><th class="r">Barriera</th><th class="r">Scadenza</th></tr></thead><tbody>{rows}</tbody></table></div>'
                 + (f'<p class="note">Mostrati i 40 più recenti su {it(len(new))}: <a href="/certificati/nuove-emissioni">tutte le nuove emissioni</a>.</p>' if len(new) > 40 else ""))
    body += ('<h2>Nei prossimi 7 giorni</h2><ul>'
             f'<li>{it(len(cpn))} certificati con data di cedola: <a href="/certificati/prossime-cedole">calendario cedole</a></li>'
             f'<li>{it(len(call))} con data di possibile rimborso anticipato: <a href="/certificati/prossimi-autocall">prossimi autocall</a></li>'
             f'<li>{it(len(mat))} in scadenza: <a href="/certificati/in-scadenza">certificati in scadenza</a></li></ul>'
             '<p class="note">Elenchi e numeri sono calcoli automatici su dati pubblici e possono contenere errori. '
             '<a href="/statistiche/">Statistiche complete</a> · <a href="/metodologia">Metodologia</a></p>')
    others = sorted([p.stem for p in OUT.glob("20*-*.html")] + [slug], reverse=True)
    others = list(dict.fromkeys(others))
    body += "<h2>Settimane precedenti</h2><ul class=\"tags\">" + "".join(
        f'<li><a href="/settimana/{s}">Settimana {int(s[5:])}/{s[:4]}</a></li>' for s in others if s != slug) + "</ul>"
    url = f"{SITE}/settimana/{slug}"
    title = f"Certificati, settimana {w}/{y}: {it(len(new))} nuove emissioni e scadenze"
    desc = re.sub(r"<[^>]+>", "", lead)
    ld = [{"@context": "https://schema.org", "@type": "Article", "headline": title[:110], "description": desc[:300], "url": url,
           "datePublished": mon.isoformat(), "dateModified": TODAY.isoformat(), "inLanguage": "it-IT",
           "author": {"@type": "Organization", "name": "Radar Certificati", "url": SITE + "/"},
           "publisher": {"@type": "Organization", "name": "Radar Certificati", "url": SITE + "/", "logo": {"@type": "ImageObject", "url": SITE + "/icon-512.png"}},
           "image": SITE + "/og.png?v=1", "mainEntityOfPage": url},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "Radar Certificati", "item": SITE + "/"},
              {"@type": "ListItem", "position": 2, "name": "La settimana dei certificati", "item": SITE + "/settimana/"},
              {"@type": "ListItem", "position": 3, "name": f"Settimana {w}/{y}", "item": url}]}]
    (OUT / f"{slug}.html").write_text(page(title, desc, url, body, ld))

    # indice dell'archivio
    ib = ('<p class="crumbs"><a href="/">Radar Certificati</a> › La settimana dei certificati</p><h1>La settimana dei certificati</h1>'
          '<p class="lead">Ogni settimana, in automatico: quanti certificati nuovi sono comparsi sul mercato italiano, chi li ha emessi, '
          'su quali sottostanti, e cosa c\'è in calendario (cedole, rimborsi anticipati, scadenze). '
          f'<a href="/settimana/{slug}">Settimana in corso</a>.</p><ul class="tags">'
          + "".join(f'<li><a href="/settimana/{s}">Settimana {int(s[5:])}/{s[:4]}</a></li>' for s in others) + "</ul>")
    (OUT / "index.html").write_text(page("La settimana dei certificati: nuove emissioni e calendario | Radar Certificati",
                                         "Resoconto settimanale automatico del mercato italiano dei certificati: nuove emissioni, emittenti, sottostanti, cedole, rimborsi e scadenze.",
                                         SITE + "/settimana/", ib))
    return [SITE + "/settimana/"] + [f"{SITE}/settimana/{s}" for s in others]
