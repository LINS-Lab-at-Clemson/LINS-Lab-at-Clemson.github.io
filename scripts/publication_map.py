"""Propose study areas and a credited open figure for a new ORCID record.

Only use article evidence, never affiliations. Network lookups are optional:
an article with incomplete metadata must still reach the review PR.
"""
from __future__ import annotations

import http.client
import json
import re
import sys
import tomllib
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

AREAS = tomllib.loads((Path(__file__).parents[1] / "data/study_areas.toml").read_text())
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
PMC = "https://pmc-oa-opendata.s3.amazonaws.com"
PMC_ID = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
AGENT = "LINS-Lab-study-map/1.0 (mailto:chungyl@clemson.edu)"
NON_ARTICLES = {
    "abstract", "announcement", "book-review", "conference-abstract", "correction",
    "dissertation", "editorial", "erratum", "meeting-report", "news", "obituary",
    "partial-retraction", "preprint", "retraction", "thesis",
}
# Never request arbitrary links embedded in a DOI, article, or ORCID record.
PUBLISHERS = {
    "10.1088": "https://iopscience.iop.org/article/",
    "10.1029": "https://agupubs.onlinelibrary.wiley.com/doi/full/",
    "10.1038": "https://www.nature.com/articles/",
}
HOSTS = {
    "pmc.ncbi.nlm.nih.gov", "pmc-oa-opendata.s3.amazonaws.com", "geocoding-api.open-meteo.com",
    "iopscience.iop.org", "content.cld.iop.org", "agupubs.onlinelibrary.wiley.com",
    "onlinelibrary.wiley.com", "www.nature.com", "media.springernature.com",
}


def allowed(url):
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and parts.netloc in HOSTS and not re.search(r"[\s\\]", url)


class ArticleRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Unrecognized article host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_url(url, limit=4_000_000):
    if not allowed(url):
        raise ValueError("Unrecognized article host")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.build_opener(ArticleRedirect).open(req, timeout=12) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response exceeds size limit")
        return data


def optional(fn, *args):
    try:
        return fn(*args)
    except (OSError, http.client.HTTPException, ValueError, ET.ParseError, LookupError, TypeError,
            AttributeError, ImportError) as exc:
        print(f"Map enrichment skipped {fn.__name__}: {exc}", file=sys.stderr)
        return None


def text(element):
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def pmc_article(doi):
    query = urllib.parse.urlencode(dict(ids=doi, format="json", versions="yes",
                                        tool="linslab", email="chungyl@clemson.edu"))
    records = json.loads(read_url(PMC_ID + "?" + query, 100_000)).get("records", [])
    version = next((v["pmcid"] for r in records for v in r.get("versions", []) if v.get("current")), "")
    if not re.fullmatch(r"PMC\d+\.\d+", version):
        return {}
    base = f"{PMC}/{version}/"
    xml = read_url(base + version + ".xml")
    if b"<!ENTITY" in xml:
        return {}
    root = ET.fromstring(xml)
    meta = root.find("./front/article-meta")
    if meta is None or text(meta.find("article-id[@pub-id-type='doi']")).lower() != doi:
        return {}
    result = {"abstract": text(meta.find("abstract")), "sections": [], "figures": []}
    result["article_type"] = root.get("article-type", "").strip().lower()
    for section in root.findall("./body//sec"):
        if re.search(r"study (?:site|area|region)|case stud", text(section.find("title")), re.I):
            result["sections"].append(text(section.find("p"))[:1400])
    license_node = meta.find("./permissions/license")
    if license_node is None or CC_BY not in ET.tostring(license_node, encoding="unicode"):
        return result
    for fig in root.findall(".//fig"):
        graphic = fig.find(".//graphic")
        if graphic is None or fig.find("permissions") is not None:
            continue
        filename = graphic.get("{http://www.w3.org/1999/xlink}href", "")
        if re.fullmatch(r"[\w.-]+\.(?:png|jpe?g)", filename, re.I):
            result["figures"].append((text(fig.find("label")), text(fig.find("caption")), base + filename))
    return result


def publisher_article(doi):
    prefix, _, suffix = doi.partition("/")
    if prefix not in PUBLISHERS:
        return {}
    from bs4 import BeautifulSoup

    path = suffix if prefix == "10.1038" else doi
    url = PUBLISHERS[prefix] + urllib.parse.quote(path, safe="/")
    soup = BeautifulSoup(read_url(url), "html.parser")
    meta = soup.select_one('meta[name="citation_doi"]')
    if not meta or meta.get("content", "").strip().lower() != doi:
        return {}
    abstract = soup.select_one(".wd-jnl-art-abstract, #Abs1-content, .article-section__abstract")
    result = {"abstract": abstract.get_text(" ", strip=True) if abstract else "", "sections": [], "figures": []}
    article_type = soup.select_one('meta[name="citation_article_type"]')
    if article_type:
        result["article_type"] = article_type.get("content", "").strip().lower().replace(" ", "-")
    for head in soup.select("h2,h3,h4"):
        if re.search(r"study (?:site|area|region)|case stud", head.get_text(" ", strip=True), re.I):
            para = head.find_next("p")
            if para:
                result["sections"].append(para.get_text(" ", strip=True)[:1400])
    # Require an article-level license, not a link from a reference or a footer.
    license_links = soup.select('a[rel="license"], .copyright a, .article-copyright a, #rightslink a, #rightslink-content a, #rightsLink a')
    for link in soup.select('a[href*="creativecommons.org/licenses/by/4.0/"]'):
        if "Original content from this work" in link.parent.get_text():
            license_links.append(link)
    if not any(a.get("href", "").replace("http:", "https:") == CC_BY for a in license_links):
        return result
    for fig in soup.select("figure"):
        img = fig.select_one("img")
        caption = fig.select_one("figcaption")
        if not img or not caption:
            continue
        src = fig.get("data-toolbar-img") or img.get("data-src") or img.get("src", "")
        src = urllib.parse.urljoin(url, src)
        if allowed(src) and re.search(r"\.(?:png|jpe?g)$", src, re.I):
            title = caption.get_text(" ", strip=True).split("Download figure:")[0].strip()
            label = re.match(r"Fig(?:ure)?\.?\s*\d+", title, re.I)
            candidate = (label[0] if label else "Figure", title, src)
            if candidate not in result["figures"]:
                result["figures"].append(candidate)
    return result


def geocode(place, region):
    query = urllib.parse.urlencode({"name": f"{place}, {region}", "count": 10, "language": "en"})
    rows = json.loads(read_url(GEOCODE + "?" + query, 150_000)).get("results", [])
    matches = set()
    for row in rows:
        qualifiers = [str(row.get(k, "")).casefold() for k in ("country", "admin1", "country_code")]
        if row["name"].casefold() == place.casefold() and region.casefold() in qualifiers:
            matches.add((round(float(row["latitude"]), 4), round(float(row["longitude"]), 4)))
    if len(matches) != 1:
        return None
    lat, lon = matches.pop()
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return {"name": f"{place}, {region}", "latitude": lat, "longitude": lon}
    return None


def match_areas(evidence):
    # Match an explicit study location, not the authors' university or a
    # location mentioned in a reference. Preserve multiple named study areas.
    found = []
    normalized = re.sub(r"[-‐‑–—\s]+", " ", evidence).casefold()
    for key, area in AREAS.items():
        for name in [area["name"], *area["aliases"]]:
            alias = re.sub(r"[-‐‑–—\s]+", " ", name).casefold()
            if re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", normalized):
                found.append(key)
                break
    if "us" in found and len(found) > 1:
        found.remove("us")
    if found:
        return {"studies": found}

    # For unfamiliar sites require a named place AND a confirming region.
    # Do not silently substitute a city for a river basin or aquifer.
    part = r"[A-ZÀ-Þ][\w’'-]*(?: [A-ZÀ-Þ][\w’'-]*){0,3}"
    pattern = rf"(?i:\b(?:case study (?:in|of)|located in|study area (?:is|was)|in|near|at|across|from)) ({part}),\s*({part})"
    locations = []
    for place, region in list(dict.fromkeys(re.findall(pattern, evidence)))[:3]:
        if re.search(r"University|Institute|College|Laboratory|Department", place):
            continue
        point = optional(geocode, place, region)
        if point:
            locations.append(point)
    return {"locations": locations} if locations else {}


def choose_figure(figures):
    candidates = []
    for label, caption, url in figures:
        if not caption or re.search(r"reprinted|reproduced|adapted from|permission|copyright|©|credit:|licen[cs]e", caption, re.I):
            continue
        score = 0
        if re.search(r"study (area|region|site)|map of|study location|geographic|spatial distribution", caption, re.I):
            score += 6
        if re.search(r"graphical abstract|overview|conceptual|framework|workflow|schematic", caption, re.I):
            score += 3
        if re.search(r"validation|residuals|sensitivity analysis", caption, re.I):
            score -= 2
        candidates.append((score, label, caption, url))
    return max(candidates, key=lambda item: item[0], default=None)


def figure_file(url):
    data = read_url(url, 8_000_000)
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82"):
        return "png", data
    if data.startswith(b"\xff\xd8\xff") and data.rstrip().endswith(b"\xff\xd9"):
        return "jpg", data
    raise ValueError("Not a supported figure")


def enrich(metadata, stem, assets_dir, dry_run) -> str | None:
    """Populate map fields, or return an exclusion reason before saving a figure."""
    doi = metadata["doi"].lower()
    article = {}
    if re.fullmatch(r"10\.\d{4,9}/[-a-z0-9._;()/]+", doi) and ".." not in doi:
        article = optional(pmc_article, doi) or {}
        if not article.get("figures") and article.get("article_type") not in NON_ARTICLES:
            web = optional(publisher_article, doi) or {}
            if web:
                article = {**article, **{k: v for k, v in web.items() if v}}
    if article.get("article_type") in NON_ARTICLES:
        return article["article_type"]
    if not metadata["abstract"]:
        metadata["abstract"] = re.sub(r"^Abstract\s+", "", article.get("abstract", ""), flags=re.I).strip()
    evidence = "\n".join([metadata["title"], metadata["abstract"], *article.get("sections", [])])
    metadata.update(match_areas(evidence))
    if not metadata.get("studies") and not metadata.get("locations"):
        # Some papers name the case study only in the caption of the site map.
        captions = [caption for _, caption, _ in article.get("figures", [])
                    if re.search(r"\bstudy (?:area|site|region|location)|\bcase study\b", caption, re.I)]
        if captions:
            metadata.update(match_areas("\n".join(captions)))
    choice = choose_figure(article.get("figures", []))
    if choice:
        _, label, caption, url = choice
        asset = optional(figure_file, url)
        if asset:
            ext, data = asset
            name = f"{stem}.{ext}"
            target = assets_dir / name
            if target.exists() and target.read_bytes() != data:
                print(f"Review {stem}: figure filename already in use; leaving the existing image intact.")
                return
            if not dry_run and not target.exists():
                assets_dir.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as fh:
                    fh.write(data)
            metadata.update(
                figure=name, figure_source=f"https://doi.org/{doi}",
                figure_credit=label, figure_license=CC_BY,
                figure_caption=caption[:240].rsplit(" ", 1)[0] + "…" if len(caption) > 240 else caption,
            )
    if not metadata.get("locations") and not metadata.get("studies"):
        print(f"Review {stem}: no clear study area; listed under Other studies.")
    if not metadata.get("figure"):
        print(f"Review {stem}: no supported open figure; using a year card.")
