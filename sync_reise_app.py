#!/usr/bin/env python3
"""Synchronise the public Regenwaldreisen destination pages with the PWA.
Never deletes an existing accommodation; keeps IDs and manually curated fields.
The GitHub workflow calls this script in the repository root before deploying.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from lxml import html

BASE = "https://www.regenwaldreisen.ch"
CATALOGS = BASE + "/reiseplaner/reisekataloge"
SITE_HOSTS = {"www.regenwaldreisen.ch", "regenwaldreisen.ch"}
ROW = 'contains(concat(" ",normalize-space(@class)," ")," jw-columns ")'
TEXT = 'contains(concat(" ",normalize-space(@class)," ")," jw-element-imagetext-text ")'
COLUMN = 'contains(concat(" ",normalize-space(@class)," ")," jw-column ")'
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
MAX_HTML = 12 * 1024 * 1024
# The overview previously had an incorrect link. Do not undo the curated correction.
LINK_CORRECTIONS = {("costa-rica", "casa corales dreams", "casa-colores"):
                    BASE + "/reiseplaner/hotels-costa-rica/casa-corales-dreams"}


def text(node):
    return " ".join(node.text_content().split())


def name_key(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def slug(url):
    return urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1].lower()


def https_url(value, base=BASE):
    url = urljoin(base, value or "")
    p = urlsplit(url)
    if not value or p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("missing or non-HTTPS URL")
    return url


def accommodation_url(value, country, base):
    if country == "schweiz":
        # Some listed Swiss campsites still have only an HTTP public website.
        url = urljoin(base, value or "")
        p = urlsplit(url)
        if not value or p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password:
            raise ValueError("invalid external camping website URL")
    else:
        url = https_url(value, base)
    if country != "schweiz":
        p = urlsplit(url)
        parts = p.path.rstrip("/").split("/")
        if (p.hostname not in SITE_HOSTS or len(parts) < 3
                or parts[-2] not in {"hotels-" + country, "hotel-" + country}
                or not ID_RE.fullmatch(parts[-1].lower())
                or parts[-1].startswith(("entdecke-", "map-", "reisebueroanfrage", "katalog"))):
            raise ValueError("not a Regenwaldreisen accommodation presentation: " + url)
    return url


def load_html(url, fixture=None, filename=None):
    if fixture:
        return html.fromstring((fixture / filename).read_bytes(), base_url=url)
    if urlsplit(url).hostname not in SITE_HOSTS:
        raise ValueError("unexpected source host")
    for attempt in range(2):
        try:
            req = Request(url, headers={
                "User-Agent": "Regenwaldreisen-Reise-App-Synchronisation/1.0 (+https://www.regenwaldreisen.ch)",
                "Accept": "text/html,application/xhtml+xml",
            })
            with urlopen(req, timeout=45) as response:
                if urlsplit(response.geturl()).hostname not in SITE_HOSTS:
                    raise ValueError("source redirected to another host")
                data = response.read(MAX_HTML + 1)
                if not data or len(data) > MAX_HTML:
                    raise ValueError("empty or oversized source")
                return html.fromstring(data, base_url=response.geturl())
        except Exception:
            if attempt:
                raise
            time.sleep(2)


def read_const(source, name):
    match = re.search(r"^const " + re.escape(name) + r"=(.*);$", source, re.M)
    if not match:
        raise ValueError("missing JSON constant " + name)
    return json.loads(match.group(1))


def replace_const(source, name, value):
    line = "const " + name + "=" + json.dumps(value, ensure_ascii=False, separators=(",", ":")) + ";"
    result, count = re.subn(r"^const " + re.escape(name) + r"=.*;$", lambda _: line, source, count=1, flags=re.M)
    if count != 1:
        raise ValueError("missing JSON constant " + name)
    return result


def collect_cards(doc, country):
    cid = country["id"]
    label = "camping website" if cid == "schweiz" else "hotel information"
    results, warnings, total = [], [], 0
    for a in doc.xpath("//main//a[@href]"):
        if name_key(text(a)) != label:
            continue
        total += 1
        try:
            rows = a.xpath("ancestor::*[" + ROW + "][1]")
            if not rows:
                raise ValueError("missing accommodation row")
            row = rows[0]
            if cid == "schweiz":
                paras = row.xpath(".//p")
            else:
                boxes = row.xpath(".//*[" + TEXT + "]")
                if len(boxes) != 1:
                    raise ValueError("missing or ambiguous image-text block")
                paras = boxes[0].xpath(".//p")
            ps = [text(p) for p in paras if text(p)]
            if len(ps) < 2 or len(ps[0]) > 220 or not ps[1]:
                raise ValueError("missing name or description")
            name = ps[0]
            desc = " ".join(ps[1:])
            region_nodes = a.xpath("preceding::h2[1]")
            region = text(region_nodes[0]) if region_nodes else country["name"]
            if not region or region.lower().startswith(("hotels ", "camping in ")):
                region = country["name"]
            url = accommodation_url(a.get("href"), cid, doc.base_url or country["url"])
            url = LINK_CORRECTIONS.get((cid, name_key(name), slug(url)), url)
            imgs = row.xpath(".//img")
            photo = https_url(imgs[0].get("src"), doc.base_url or country["url"]) if imgs else None
            candidate = dict(country=cid, name=name, region=region,
                             type="Campingplatz" if cid == "schweiz" else "Unterkunft",
                             description=desc, url=url)
            if photo:
                candidate["photo"] = photo
            results.append(candidate)
        except (ValueError, IndexError, TypeError) as exc:
            warnings.append(f"{cid}: skipping card {total}: {exc}")
    return results, warnings, total


def merge_country(old, cards, cid):
    """Match unique name and slug, retaining all legacy identifiers and old rows."""
    updated = {h["id"]: h.copy() for h in old}
    existing_names, existing_slugs = defaultdict(list), defaultdict(list)
    for h in old:
        existing_names[name_key(h["name"])].append(h["id"])
        if cid != "schweiz":
            existing_slugs[slug(h["url"])].append(h["id"])
    seen_ids, seen_names, seen_slugs = set(), set(), set()
    matches, added, changed, warnings = [], 0, 0, []
    for card in cards:
        nk, sk = name_key(card["name"]), slug(card["url"])
        if nk in seen_names or (cid != "schweiz" and sk in seen_slugs):
            warnings.append(f"{cid}: duplicate source row skipped: {card['name']}")
            continue
        name_ids = existing_names[nk]
        slug_ids = existing_slugs[sk] if cid != "schweiz" else []
        found = set(name_ids + slug_ids)
        if len(found) > 1:
            warnings.append(f"{cid}: ambiguous existing record, no change: {card['name']}")
            continue
        seen_names.add(nk)
        seen_slugs.add(sk)
        if found:
            hid = next(iter(found))
            prev = updated[hid]
            if hid in seen_ids:
                warnings.append(f"{cid}: repeated ID skipped: {hid}")
                continue
            entry = {**prev, **card, "id": hid}
            if entry != prev:
                changed += 1
        else:
            key = hashlib.sha256(card["name"].encode("utf-8")).hexdigest()[:14] if cid == "schweiz" else sk
            hid = cid + "-" + key
            if hid in updated or not ID_RE.fullmatch(hid):
                warnings.append(f"{cid}: unsafe or conflicting ID skipped: {hid}")
                continue
            if not card.get("photo"):
                warnings.append(f"{cid}: new record without photo skipped: {card['name']}")
                continue
            entry = {"id": hid, **card}
            added += 1
        updated[hid] = entry
        seen_ids.add(hid)
        matches.append(hid)
    # Website order for found rows; retain the last known record for missing rows.
    missing = [h["id"] for h in old if h["id"] not in seen_ids]
    if missing:
        warnings.append(f"{cid}: {len(missing)} existing rows not seen; retained without deletion")
    rows = [updated[hid] for hid in matches + missing]
    return rows, added, changed, warnings


def sync_country(country, old, fixture):
    cid = country["id"]
    filename = "camping-schweiz.html" if cid == "schweiz" else cid + ".html"
    try:
        doc = load_html(country["url"], fixture, filename)
        cards, warnings, total = collect_cards(doc, country)
        # Block widespread partial results or changed page layouts.
        if not cards or len(cards) < max(1, (len(old) * 8 + 9) // 10):
            raise ValueError(f"only {len(cards)} valid rows for {len(old)} existing records")
        rows, added, changed, more = merge_country(old, cards, cid)
        if len(rows) < len(old):
            raise ValueError("would lose existing entries")
        return cid, rows, added, changed, warnings + more, True
    except Exception as exc:
        return cid, old, 0, 0, [f"{cid}: source unavailable or malformed; retained {len(old)} records: {exc}"], False


def catalog_updates(countries, fixture):
    doc = load_html(CATALOGS, fixture, "kataloge.html")
    ids = {c["id"] for c in countries}
    found = {}
    links = doc.xpath("//main//a[@href]")
    for ix, a in enumerate(links):
        url = urlsplit(urljoin(CATALOGS, a.get("href")))
        parts = url.path.strip("/").split("/")
        if url.scheme != "https" or url.hostname != "regenwaldreisen.github.io" or len(parts) < 2 or parts[0] != "reisekataloge" or parts[1] not in ids:
            continue
        cid = parts[1]
        cat = {"catalog": f"https://regenwaldreisen.github.io/reisekataloge/{cid}/"}
        cols = a.xpath("ancestor::*[" + COLUMN + "][1]")
        # A column can contain more than one catalogue. Stop at its next flipbook.
        for next_link in links[ix + 1:]:
            if not cols or cols[0] not in list(next_link.iterancestors()):
                break
            h = urlsplit(urljoin(CATALOGS, next_link.get("href")))
            if h.hostname == "regenwaldreisen.github.io" and h.path.startswith("/reisekataloge/"):
                break
            if h.scheme == "https" and h.hostname in SITE_HOSTS and re.fullmatch("/_downloads/[A-Za-z0-9._-]+", h.path):
                cat["pdf"] = h.geturl()
                break
        if cid not in found:
            found[cid] = cat
        elif cat != found[cid]:
            raise ValueError(f"conflicting catalogue links: {cid}")
    if not found:
        raise ValueError("no catalogue links found")
    return [{**c, **found.get(c["id"], {})} for c in countries]


# Nature areas: discover country links first, then follow only the public, same-country
# overview and detail URLs actually linked on the Regenwaldreisen website.
PARK_ROOTS = {"nationalparks", "nationalparks-und-naturreservate"}
PARK_INDEX = BASE + "/nationalparks"
PARK_MAX_PER_COUNTRY = 150


def park_path(value, base, cid=None):
    try:
        url = https_url(value, base)
        p = urlsplit(url)
        parts = p.path.strip("/").split("/")
        if p.hostname not in SITE_HOSTS or parts[0] not in PARK_ROOTS:
            return None
        if len(parts) < 2:
            return None
        # A link labelled "Spanien" currently points to Portugal in the global page.
        # Trust a matching country URL, never the link label alone.
        if cid and parts[1] not in {cid, cid+"-nationalparks-und-naturreservate",
                                    cid+"-nationalparks", cid+"-naturreservate", "nationalparks-in-"+cid+"-entdecken-regenwaldreisen"}:
            return None
        if len(parts) not in (2, 3) or any(not ID_RE.fullmatch(part) for part in parts):
            return None
        return p._replace(query="", fragment="").geturl().rstrip("/")
    except (ValueError, TypeError, IndexError):
        return None


def park_fetch(url, fixture, filename):
    # Browser-saved test HTML may be a UTF-8 fragment without a meta charset.
    if fixture:
        return html.fromstring((fixture / filename).read_text(encoding="utf-8"), base_url=url)
    return load_html(url)


def overview_candidates(doc, cid):
    out = []
    for a in doc.xpath("//main//a[@href]"):
        url = park_path(a.get("href"), doc.base_url or BASE, cid)
        if url and len(urlsplit(url).path.strip("/").split("/")) == 2 and url not in out:
            out.append(url)
    return out


def park_detail_links(doc, cid):
    out = {}
    names = set()
    for a in doc.xpath("//main//a[@href]"):
        url = park_path(a.get("href"), doc.base_url or BASE, cid)
        name = text(a)
        if not url or len(urlsplit(url).path.strip("/").split("/")) != 3:
            continue
        if not name or len(name) > 180:
            continue
        key = slug(url)
        if key in out or name_key(name) in names:
            continue
        out[key] = {"id": "park-"+cid+"-"+key, "country": cid, "name": name, "url": url,
                    "type": "Schutzgebiet"}
        names.add(name_key(name))
    if len(out) > PARK_MAX_PER_COUNTRY:
        raise ValueError("unexpected number of park links")
    return list(out.values())


def park_map(doc):
    for frame in doc.xpath("//main//iframe[@src]"):
        try:
            src = https_url(frame.get("src"), doc.base_url or BASE)
            p = urlsplit(src)
            if p.hostname in {"www.google.com", "maps.google.com", "google.com"} and p.path.startswith("/maps/") and "embed" in p.path:
                return src
        except ValueError:
            continue
    return None


def park_kind(title):
    key = name_key(title)
    if re.search(r"naturpark|nature park|parque natural|parc natural|parc naturel", key):
        return "Naturpark"
    if re.search(r"naturreservat|nature reserve|wildlife reserve|wildtierschutzgebiet|reserva |réserve |reserve forest", key):
        return "Naturreservat"
    if re.search(r"nationalpark|national park|parque nacional|parc national", key):
        return "Nationalpark"
    return "Schutzgebiet"


def parse_park_detail(doc, card):
    headings = doc.xpath("//main//h1 | //main//h2")
    if not headings:
        raise ValueError("missing detail heading")
    title = text(headings[0])
    if len(title) > 220 or not title or "entdecke " in name_key(title):
        raise ValueError("unexpected park heading")
    # Do not mistake another country overview for a park after a broken redirect.
    if not park_path(doc.base_url, BASE, card["country"]) or len(urlsplit(doc.base_url).path.strip("/").split("/")) != 3:
        raise ValueError("detail redirected outside the corresponding country")
    paragraphs = []
    for para in doc.xpath("//main//p"):
        value = text(para)
        if len(value) < 80 or name_key(value).startswith(("unsere hotelempfehlungen", "hotelempfehlungen", "mehr informationen", "weitere informationen")):
            continue
        paragraphs.append(value)
    description = "\n\n".join(paragraphs)
    if not description:
        raise ValueError("no original park description")
    if len(description) > 30000:
        raise ValueError("unexpectedly long park description")
    data = {**card, "name": title, "type": park_kind(title), "description": description,
            "url": park_path(doc.base_url, BASE, card["country"])}
    # Use only the image present on the original presentation. A country banner is
    # never passed off as a park photograph.
    for img in doc.xpath("//main//img[@src]"):
        try:
            photo = https_url(img.get("src"), doc.base_url)
            if urlsplit(photo).hostname.endswith(".jwwb.nl"):
                data["photo"] = photo
                break
        except ValueError:
            pass
    recommendations = []
    for a in doc.xpath("//main//a[@href]"):
        try:
            url = accommodation_url(a.get("href"), card["country"], doc.base_url)
            name = text(a)
            if name and url not in [h["url"] for h in recommendations]:
                recommendations.append({"name": name, "url": url})
        except ValueError:
            continue
    data["recommendations"] = recommendations
    return data


def sync_park_detail(card, old, fixture):
    try:
        filename = "detail-" + slug(card["url"]) + ".html"
        # Offline fixture aliases are derived from the inspected original URLs.
        if fixture and not (fixture / filename).exists():
            filename = {"carara-costa-rica": "detail-carara.html",
                        "naturpark-montesinho": "detail-montesinho.html"}.get(slug(card["url"]), filename)
        doc = park_fetch(card["url"], fixture, filename)
        detail = parse_park_detail(doc, card)
        return {**old, **detail}, True
    except Exception:
        # The country overview is a verified source even when its detail page is
        # temporarily unavailable. Preserve the last verified text and photograph.
        return {**card, **old, "id": card["id"], "country": card["country"]}, False


def sync_nature(countries, previous, previous_sources, fixture=None):
    grouped = defaultdict(list)
    for p in previous:
        if not ID_RE.fullmatch(p["id"]) or p["country"] not in {c["id"] for c in countries}:
            raise ValueError("invalid existing park ID")
        grouped[p["country"]].append(p)
    if len({p["id"] for p in previous}) != len(previous):
        raise ValueError("duplicate existing park IDs")
    try:
        central = park_fetch(PARK_INDEX, fixture, "parks-index.html")
    except Exception as exc:
        print("WARNING: central park overview unavailable:", exc)
        central = None

    def discover(country):
        cid = country["id"]
        sources, direct = [], []
        if country.get("discover"):
            try:
                doc = park_fetch(country["discover"], fixture, "discover-"+cid+".html")
                sources = overview_candidates(doc, cid)
                direct = park_detail_links(doc, cid)
            except Exception as exc:
                print(f"INFO: {cid}: Entdecke source not available: {exc}")
        # The central index is a fallback only; a verified Entdecke link wins.
        if central is not None:
            sources += [url for url in overview_candidates(central, cid) if url not in sources]
        prior = previous_sources.get(cid, {}).get("url")
        if prior and park_path(prior, BASE, cid) and prior not in sources:
            sources.append(prior)
        for url in sources:
            try:
                doc = park_fetch(url, fixture, "parks-"+cid+".html")
                heading = doc.xpath("//main//h1 | //main//h2")
                if not heading or name_key(country["name"].split(" (")[0]) not in name_key(text(heading[0])):
                    raise ValueError("wrong country heading")
                actual = park_path(doc.base_url, BASE, cid)
                if not actual or len(urlsplit(actual).path.strip("/").split("/")) != 2:
                    raise ValueError("wrong country overview URL")
                cards = park_detail_links(doc, cid)
                by_slug = {slug(card["url"]): card for card in direct + cards}
                if not by_slug and grouped[cid]:
                    raise ValueError("no detail links; retaining previous entries")
                if grouped[cid] and len(by_slug) < max(1, (len(grouped[cid])*6+9)//10):
                    raise ValueError("substantially fewer links; retaining previous entries")
                info = {"url": actual}
                if park_map(doc):
                    info["map"] = park_map(doc)
                return cid, list(by_slug.values()), info, True
            except Exception as exc:
                print(f"WARNING: {cid}: nature overview unavailable or malformed: {exc}")
        if direct:
            return cid, direct, previous_sources.get(cid, {}), True
        return cid, [], previous_sources.get(cid, {}), False

    with ThreadPoolExecutor(max_workers=3) as ex:
        discovered = list(ex.map(discover, countries))
    jobs = []
    result_by_country = {}
    sources = dict(previous_sources)
    for cid, cards, info, success in discovered:
        if info:
            sources[cid] = info
        old = grouped[cid]
        if not success:
            result_by_country[cid] = list(old)
            print(f"PARKS {cid}: no verified overview; retained {len(old)}")
            continue
        old_by_slug = {slug(p["url"]): p for p in old}
        old_by_name = {name_key(p["name"]): p for p in old}
        seen = set()
        result_by_country[cid] = []
        for card in cards:
            prior = old_by_slug.get(slug(card["url"])) or old_by_name.get(name_key(card["name"])) or {}
            if prior:
                card["id"] = prior["id"]
            if card["id"] in seen:
                continue
            seen.add(card["id"])
            jobs.append((cid, card, prior))
        # Preserve existing parks when an overview is temporarily incomplete.
        result_by_country[cid].extend(p for p in old if p["id"] not in seen)
        print(f"PARKS {cid}: {len(cards)} linked nature areas; {len(old)-len(seen & {p['id'] for p in old})} old records retained")
    def fetch_job(job):
        cid, card, prior = job
        data, ok = sync_park_detail(card, prior, fixture)
        return cid, data, ok
    # Low concurrency, no external sites, bounded by the number of linked park pages.
    with ThreadPoolExecutor(max_workers=4) as ex:
        details = list(ex.map(fetch_job, jobs))
    count_ok = 0
    for cid, data, ok in details:
        result_by_country[cid].append(data)
        count_ok += int(ok)
    merged = [p for c in countries for p in sorted(result_by_country.get(c["id"], []), key=lambda p: name_key(p["name"]))]
    old_ids = {p["id"] for p in previous}
    new_ids = {p["id"] for p in merged}
    if len(new_ids) != len(merged) or not old_ids <= new_ids:
        raise ValueError("duplicate/lost park IDs; refusing to overwrite")
    print(f"PARKS RESULT: {len(merged)} nature areas in {len({p['country'] for p in merged})} destinations; {count_ok}/{len(jobs)} detail pages updated; {len(new_ids-old_ids)} new; {len(merged)-sum(bool(p.get('description')) for p in merged)} without description")
    return merged, sources


# Camping: follow only the actual links in the owner's public camping planner.
# The main 24-country hotel catalogue remains separate; campsite IDs are stable
# and legacy Swiss campsite IDs are retained for existing routes and favourites.
CAMP_INDEX = BASE + "/campingplaner"
CAMP_META = {
    "belgien": ("Belgien", "🇧🇪", "be", "EUR", [50.50,4.47]),
    "deutschland": ("Deutschland", "🇩🇪", "de", "EUR", [51.16,10.45]),
    "daenemark": ("Dänemark", "🇩🇰", "dk", "DKK", [56.25,9.5]),
    "england": ("England", "🇬🇧", "gb", "GBP", [52.6,-1.5]),
    "frankreich": ("Frankreich", "🇫🇷", "fr", "EUR", [46.6,2.5]),
    "italien": ("Italien", "🇮🇹", "it", "EUR", [42.5,12.5]),
    "kroatien": ("Kroatien", "🇭🇷", "hr", "EUR", [45.1,15.4]),
    "luxemburg": ("Luxemburg", "🇱🇺", "lu", "EUR", [49.82,6.12]),
    "marokko": ("Marokko", "🇲🇦", "ma", "MAD", [31.5,-6.5]),
    "niederlande": ("Niederlande", "🇳🇱", "nl", "EUR", [52.2,5.3]),
    "norwegen": ("Norwegen", "🇳🇴", "no", "NOK", [61.0,9.0]),
    "oesterreich": ("Österreich", "🇦🇹", "at", "EUR", [47.5,14.2]),
    "portugal": ("Portugal", "🇵🇹", "pt", "EUR", [39.6,-8.1]),
    "schottland": ("Schottland", "🇬🇧", "gb", "GBP", [56.8,-4.1]),
    "schweden": ("Schweden", "🇸🇪", "se", "SEK", [59.5,15.0]),
    "schweiz": ("Schweiz", "🇨🇭", "ch", "CHF", [46.8,8.2]),
    "slowenien": ("Slowenien", "🇸🇮", "si", "EUR", [46.1,14.9]),
    "spanien": ("Spanien", "🇪🇸", "es", "EUR", [40.0,-3.7]),
}
CAMP_FEATURES = {
    "strom": r"\bstrom(?:anschl[üu]ss\w*|anschluss|versorgung)?\b|\belectric hook.?up\b",
    "sanitaer": r"\bsanit[äa]r\w*|\bduschen?\b|\btoiletten?\b",
    "wlan": r"\bwlan\b|\bwi[ -]?fi\b",
    "pool": r"\bschwimmbad\b|\bswimmingpool\b|\bpool\b",
    "restaurant": r"\brestaurant\w*|\bbistro\b",
    "spielplatz": r"\bspielpl[äa]tz\w*",
    "strand": r"\bstrand\w*|\bbadestrand\w*|\bsandstr[äa]nde?\b",
}
CAMP_KINDS = {
    "stellplatz": r"\bwohnmobilstellpl[äa]tz\w*|\bwohnmobil[ -]?stellplatz\b|\bnomady[ -]stellpl[äa]tz\w*|\bcamper[ -]stellplatz\b|\bwohnmobilplatz\b",
    "bauernhof": r"\bbauernhofcamping\b|camping\s+(?:auf|am|beim)\s+(?:einem?\s+|dem\s+)?bauernhof\b|\bweingut\b|\bweinbauern?\b",
    "glamping": r"\bglamping\b|\bsafarizelt\w*",
    "zelt": r"\bzeltpl[äa]tz\w*|\bzeltwiese\b|\bf[üu]r\s+zelte\b|\bzelten\b",
}
def camp_term_matches(value, patterns):
    value = name_key(value)
    found = []
    for key, pattern in patterns.items():
        for match in re.finditer(pattern, value, flags=re.I):
            before = value[max(0, match.start()-36):match.start()]
            after = value[match.end():match.end()+32]
            # Don't report a facility explicitly described as absent.
            if re.search(r"\b(?:kein\w*|ohne|nicht|no)\s+(?:\w+\s+){0,3}$", before) or re.match(r"\s+(?:nicht vorhanden|fehlt|nicht verf[üu]gbar)", after):
                continue
            found.append(key)
            break
    return found

def camp_own_url(value, base, mode, cid=None):
    try:
        u = https_url(value, base)
        p = urlsplit(u)
        if p.hostname not in SITE_HOSTS:
            return None
        parts = p.path.strip("/").split("/")
        if not parts or not (parts[0] == "campingplaner" or parts[:2] == ["reiseplaner-und-camping", "camping"]):
            return None
        if mode == "overview":
            tail = "campingplaetze-in-der-schweiz" if cid == "schweiz" else "campingplaetze-in-" + cid
        else:
            tail = "map-campingplaetze" if cid is None else "map-camping-" + cid
        if parts[-1] != tail:
            return None
        return p._replace(query="", fragment="").geturl().rstrip("/")
    except (ValueError, TypeError):
        return None

def camp_external(value, base):
    try:
        u = urljoin(base, value or "")
        p = urlsplit(u)
        if value and p.scheme in {"http","https"} and p.hostname and not p.username and not p.password and p.hostname not in SITE_HOSTS:
            return u
    except (ValueError, TypeError):
        pass
    return None

def camp_fetch(url, fixture, name):
    if fixture:
        return html.fromstring((fixture / name).read_text(encoding="utf-8"), base_url=url)
    return load_html(url)

def camping_index(doc):
    results = {}
    global_map = {}
    for a in doc.xpath("//main//a[@href]"):
        label = name_key(text(a))
        if label == "map campingplätze":
            u = camp_own_url(a.get("href"), doc.base_url or CAMP_INDEX, "map")
            if u:
                global_map["mapUrl"] = u
        elif label == "camping übersicht":
            for cid, (name, flag, code, currency, center) in CAMP_META.items():
                u = camp_own_url(a.get("href"), doc.base_url or CAMP_INDEX, "overview", cid)
                if not u:
                    continue
                rows = a.xpath("ancestor::*[" + ROW + "][1]")
                if not rows:
                    continue
                row = rows[0]
                title = row.xpath(".//p[1]")
                if not title or name_key(text(title[0])) != name_key(name):
                    print(f"WARNING: CAMP {cid}: source country title mismatch, link ignored")
                    continue
                item = dict(id=cid, name=name, flag=flag, code=code, currency=currency, center=center, url=u, subtitle="Camping & Natur")
                images = row.xpath(".//img[@src]")
                if images:
                    try:
                        item["photo"] = https_url(images[0].get("src"), doc.base_url or CAMP_INDEX)
                    except ValueError:
                        pass
                for ma in row.xpath(".//a[@href]"):
                    mu = camp_own_url(ma.get("href"), doc.base_url or CAMP_INDEX, "map", cid)
                    if mu:
                        item["mapUrl"] = mu
                        break
                if cid not in results:
                    results[cid] = item
                break
    if not results:
        raise ValueError("no recognised camping overview links")
    return results, global_map

def camp_cards(doc, country):
    cid = country["id"]
    results = []
    seen_rows = set()
    for row in doc.xpath("//main//*[" + ROW + "]"):
        boxes = row.xpath(".//*[" + TEXT + "]")
        imgs = row.xpath(".//img[@src]")
        if len(boxes) != 1 or not imgs:
            continue
        # Skip nested wrapper rows; each campsite has one unique text block.
        box = boxes[0]
        nearest = box.xpath("ancestor::*[" + ROW + "][1]")
        if nearest and nearest[0] is not row:
            continue
        ps = [text(p) for p in box.xpath(".//p") if text(p)]
        if not ps or len(ps[0]) > 220:
            continue
        name = ps[0]
        # The source consists of individual campsite rows, not navigation cards.
        if name_key(name) in {"camping übersicht", "camping in " + name_key(country["name"]), name_key(country["name"])}:
            continue
        rowid = row.get("data-jw-element-id") or row.get("id", "").removeprefix("jw-element-")
        if not re.fullmatch(r"\d{1,16}", rowid or ""):
            rowid = ""
        if rowid and rowid in seen_rows:
            continue
        seen_rows.add(rowid)
        try:
            photo = https_url(imgs[0].get("src"), doc.base_url or country["url"])
        except ValueError:
            continue
        desc = " ".join(ps[1:])
        loc = re.split(r"\s+[–—-]\s+", name, maxsplit=1)[0] if re.search(r"\s+[–—-]\s+", name) else ""
        heads = row.xpath("preceding::h2[1]")
        region = text(heads[0]) if heads else ""
        if not region or name_key(region).startswith(("camping in ", "campingplätze in ", "campingplaner")):
            region = loc or country["name"]
        website = None
        for a in row.xpath(".//a[@href]"):
            if name_key(text(a)) in {"camping website", "campingplatz website", "campingplatz-website", "website", "direktbuchung", "booking", "buchen"}:
                website = camp_external(a.get("href"), doc.base_url or country["url"])
                if website:
                    break
        entry = dict(country=cid, name=name, region=region, type="Campingplatz",
                     description=desc, sourceUrl=country["url"], url=website or country["url"],
                     website=website or "", photo=photo, sourceRow=rowid,
                     campKinds=camp_term_matches(name+" "+desc, CAMP_KINDS),
                     features=camp_term_matches(desc, CAMP_FEATURES))
        if loc:
            entry["location"] = loc
        results.append(entry)
    return results

def camp_merge(old, cards, cid):
    by_id = {r["id"]:r for r in old}
    names = defaultdict(list)
    rowids = defaultdict(list)
    for r in old:
        names[name_key(r["name"])].append(r["id"])
        if r.get("sourceRow"):
            rowids[r["sourceRow"]].append(r["id"])
    used = set()
    out = []
    names_seen = set()
    for r in cards:
        nk = name_key(r["name"])
        if nk in names_seen:
            print(f"WARNING: CAMP {cid}: repeated name skipped: {r['name']}")
            continue
        names_seen.add(nk)
        matches = set(names[nk] + rowids.get(r.get("sourceRow",""),[]))
        if len(matches) > 1:
            print(f"WARNING: CAMP {cid}: ambiguous identity retained: {r['name']}")
            continue
        if matches:
            hid = next(iter(matches))
        else:
            # Preserve the old Swiss ID format for first-time rows; other IDs
            # are disjoint from hotel and park IDs.
            hid = (cid+"-"+hashlib.sha256(r["name"].encode("utf-8")).hexdigest()[:14]
                   if cid=="schweiz" else "camp-"+cid+"-"+(r["sourceRow"] or hashlib.sha256(nk.encode()).hexdigest()[:14]))
        if hid in used or (hid in by_id and not matches) or not ID_RE.fullmatch(hid):
            print(f"WARNING: CAMP {cid}: conflicting ID skipped: {hid}")
            continue
        old_row = by_id.get(hid,{})
        out.append({**old_row,**r,"id":hid})
        used.add(hid)
    out.extend(r for r in old if r["id"] not in used)
    return out

def sync_camping(countries, old_hotels, previous, previous_countries, previous_map, fixture=None):
    grouped = defaultdict(list)
    used = set()
    for r in previous:
        grouped[r["country"]].append(r)
        used.add(r["id"])
    for r in old_hotels:
        if r.get("type")=="Campingplatz" and r["country"]=="schweiz" and r["id"] not in used:
            # Older campsite records remain usable even if a source is down.
            grouped["schweiz"].append({**r,"website":r.get("url",""),"sourceUrl":next(c["url"] for c in countries if c["id"]=="schweiz"),"campKinds":camp_term_matches(r["name"]+" "+r.get("description",""),CAMP_KINDS),"features":camp_term_matches(r.get("description",""),CAMP_FEATURES)})
    old_meta = {c["id"]:c for c in previous_countries}
    try:
        discovered, new_map = camping_index(camp_fetch(CAMP_INDEX, fixture, "camping-index.html"))
    except Exception as exc:
        print("WARNING: CAMP index unavailable; previous records retained:", exc)
        return [r for rows in grouped.values() for r in rows], previous_countries, previous_map
    all_meta = dict(old_meta)
    map_summary = {**previous_map,**new_map}
    def fetch_country(item):
        cid = item["id"]
        old = grouped[cid]
        merged_meta = {**old_meta.get(cid,{}),**item}
        try:
            doc = camp_fetch(item["url"], fixture, "camping-"+cid+".html")
            cards = camp_cards(doc, item)
            if not cards or (old and len(cards)<max(1,(len(old)*7+9)//10)):
                raise ValueError(f"only {len(cards)} valid rows for {len(old)} old records")
            rows = camp_merge(old,cards,cid)
            status = True
        except Exception as exc:
            print(f"WARNING: CAMP {cid}: source unavailable; retained {len(old)}: {exc}")
            rows,status = old,False
        if item.get("mapUrl"):
            try:
                md = camp_fetch(item["mapUrl"],fixture,"map-camping-"+cid+".html")
                embed = park_map(md)
                if embed:
                    merged_meta["mapEmbed"] = embed
                else:
                    print(f"WARNING: CAMP {cid}: no verified map embed; original link retained")
            except Exception as exc:
                print(f"WARNING: CAMP {cid}: map link retained: {exc}")
        return cid, rows, merged_meta, status
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(fetch_country,discovered.values()))
    valid = 0
    for cid,rows,meta,status in results:
        grouped[cid]=rows
        all_meta[cid]=meta
        valid+=int(status)
        print(f"CAMP {cid}: {len(rows)} entries, {sum(bool(r.get('website')) for r in rows)} external website links, source {'OK' if status else 'retained'}")
    if new_map.get("mapUrl"):
        try:
            md=camp_fetch(new_map["mapUrl"],fixture,"map-camping-all.html")
            embed=park_map(md)
            if embed: map_summary["mapEmbed"]=embed
        except Exception as exc:
            print("WARNING: CAMP overview map link retained:",exc)
    merged=[r for cid in sorted(grouped,key=lambda c: name_key(CAMP_META.get(c,(c,))[0])) for r in grouped[cid]]
    ids={r["id"] for r in merged}
    if len(ids)!=len(merged) or not used<=ids:
        raise ValueError("duplicate/missing camping IDs")
    meta=[all_meta[cid] for cid in sorted(all_meta,key=lambda c:name_key(all_meta[c]["name"]))]
    print(f"CAMP RESULT: {len(merged)} campsites in {len({r['country'] for r in merged})} destinations; {valid}/{len(discovered)} overview pages valid; {sum(bool(r.get('website')) for r in merged)} linked websites; {sum(bool(c.get('mapEmbed')) for c in meta)} embedded country maps")
    return merged,meta,map_summary

def camp_const(source,name,default):
    try: return read_const(source,name)
    except ValueError: return default

def camp_replace(source,name,value):
    if re.search(r"^const "+re.escape(name)+r"=.*;$",source,re.M):
        return replace_const(source,name,value)
    line="const "+name+"="+json.dumps(value,ensure_ascii=False,separators=(",",":"))+";\n"
    if source.startswith("'use strict';\n"): return "'use strict';\n"+line+source[len("'use strict';\n"):]
    return line+source


def sync(repo, fixture=None, dry_run=False):
    app = repo / "app.js"
    sw = repo / "sw.js"
    src = app.read_text(encoding="utf-8")
    countries, old = read_const(src, "countries"), read_const(src, "hotels")
    ids = [c["id"] for c in countries]
    original_ids = {h["id"] for h in old}
    if len(ids) != len(set(ids)) or len(ids) != 24 or len(original_ids) != len(old):
        raise ValueError("unexpected existing data, refusing to overwrite")
    grouped = defaultdict(list)
    for h in old:
        if h["country"] not in ids or not ID_RE.fullmatch(h["id"]):
            raise ValueError("invalid existing ID or country")
        grouped[h["country"]].append(h)
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(lambda c: sync_country(c, grouped[c["id"]], fixture), countries))
    merged = []
    additions = changes = successful = 0
    for cid, rows, added, changed, warnings, success in results:
        print(f"{cid}: {len(rows)} records; +{added}, ~{changed}")
        for w in warnings:
            print("WARNING:", w)
        merged.extend(rows)
        additions += added
        changes += changed
        successful += int(success)
    if not successful:
        raise ValueError("all destination sources failed; leaving previous version unchanged")
    new_ids = {h["id"] for h in merged}
    if len(new_ids) != len(merged) or not original_ids <= new_ids:
        raise ValueError("duplicate or missing existing ID; refusing to publish")
    if set(h["country"] for h in merged) != set(ids):
        raise ValueError("missing destination")
    try:
        new_countries = catalog_updates(countries, fixture)
    except Exception as exc:
        print("WARNING: catalogue page unavailable, retaining previous links:", exc)
        new_countries = countries
    previous_parks = read_const(src, "parks")
    previous_park_sources = read_const(src, "parkSources")
    try:
        new_parks, new_park_sources = sync_nature(countries, previous_parks, previous_park_sources, fixture)
    except Exception as exc:
        print("WARNING: nature sync failed; previous parks retained:", exc)
        new_parks, new_park_sources = previous_parks, previous_park_sources
    previous_camps=camp_const(src,"campings",[])
    previous_camp_countries=camp_const(src,"campingCountries",[])
    previous_camp_map=camp_const(src,"campingMap",{})
    try:
        new_camps,new_camp_countries,new_camp_map=sync_camping(countries,merged,previous_camps,previous_camp_countries,previous_camp_map,fixture)
    except Exception as exc:
        print("WARNING: camping sync failed; previous sites retained:",exc)
        new_camps,new_camp_countries,new_camp_map=previous_camps,previous_camp_countries,previous_camp_map
    image_old="const image=c=>'./'+c+'.webp';"
    image_new="const image=c=>countries.find(x=>x.id===c&&x.campingOnly)?.photo||(countries.find(x=>x.id===c&&x.campingOnly)?'./icon-512.png':'./'+c+'.webp');"
    content_changed = merged != old or new_countries != countries or new_parks != previous_parks or new_park_sources != previous_park_sources or new_camps!=previous_camps or new_camp_countries!=previous_camp_countries or new_camp_map!=previous_camp_map or image_old in src
    print(f"RESULT: {len(merged)} entries; {additions} new, {changes} edited; {successful}/{len(ids)} source pages valid; catalogues changed: {new_countries != countries}")
    if content_changed and not dry_run:
        updated = replace_const(replace_const(src, "hotels", merged), "countries", new_countries)
        updated = replace_const(replace_const(updated, "parks", new_parks), "parkSources", new_park_sources)
        updated=camp_replace(camp_replace(camp_replace(updated,"campings",new_camps),"campingCountries",new_camp_countries),"campingMap",new_camp_map)
        updated=updated.replace(image_old,image_new,1)
        today = datetime.now(ZoneInfo("Europe/Zurich")).strftime("%d.%m.%Y")
        updated = re.sub(r"Stand \d{2}\.\d{2}\.\d{4}", "Stand " + today, updated, count=1)
        cache_id = hashlib.sha256(updated.encode("utf-8")).hexdigest()[:12]
        sw_src = sw.read_text(encoding="utf-8")
        sw_src, n = re.subn(r"const CACHE='regenwaldreisen-[^']+';", "const CACHE='regenwaldreisen-sync-" + cache_id + "';", sw_src, count=1)
        if n != 1:
            raise ValueError("cannot update offline cache version")
        app.write_text(updated, encoding="utf-8")
        sw.write_text(sw_src, encoding="utf-8")
        print("Updated app.js and offline cache version")
    else:
        print("No files changed" if not content_changed else "Dry run; no files written")
    return merged, new_countries


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument("--fixture", type=Path, help="Use saved public website HTML for local testing")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    sync(args.repo, args.fixture, args.dry_run)


if __name__ == "__main__":
    main()
