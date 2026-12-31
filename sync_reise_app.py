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
    content_changed = merged != old or new_countries != countries
    print(f"RESULT: {len(merged)} entries; {additions} new, {changes} edited; {successful}/{len(ids)} source pages valid; catalogues changed: {new_countries != countries}")
    if content_changed and not dry_run:
        updated = replace_const(replace_const(src, "hotels", merged), "countries", new_countries)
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
