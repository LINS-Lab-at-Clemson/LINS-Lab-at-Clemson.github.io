import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import publication_map as atlas
from scripts import sync_orcid_publications as sync

HUGO = shutil.which(os.environ.get("HUGO_BIN", "hugo"))


def build_sample_import(root):
    """Build the real list and map template from a mixed, offline ORCID import."""
    repo = Path(__file__).resolve().parents[1]
    folder = root / "content/publications"
    folder.mkdir(parents=True)
    shutil.copy(repo / "content/publications/_index.md", folder)
    works = [
        dict(title=title, type=kind, doi="10.1234/" + key, put_code=key, year="2026", journal="Water")
        for key, title, kind in [
            ("basin", "Irrigation in the Yakima River Basin", "journal-article"),
            ("city", "Flood risk in Clemson, South Carolina", "journal-article"),
            ("unknown", "Methods without a named site", "journal-article"),
            ("unverified", "Unverified source in Denver, Colorado", "journal-article"),
            ("editorial", "Annual water outlook in Yilan County", "journal-article"),
            ("archive", "Archived text in the Columbia River Basin", "journal-article"),
            ("thesis", "Degree thesis", "dissertation-thesis"),
            ("preprint", "New preprint", "preprint"),
        ]
    ]
    records = {
        w["doi"]: {"DOI": w["doi"], "title": [w["title"]], "type": "journal-article",
                   "ISSN": ["2073-4441"], "container-title": ["Water"], "abstract": "Full abstract."}
        for w in works if w["type"] == "journal-article"
    }
    records["10.1234/archive"]["type"] = "posted-content"
    records["10.1234/unverified"].update({"ISSN": ["1234-5678"], "container-title": ["Unknown journal"]})
    city = {"name": "Clemson, South Carolina", "latitude": 34.68, "longitude": -82.84}
    with patch.object(sync, "get_orcid_token", return_value="test"), \
            patch.object(sync, "fetch_orcid_works", return_value=works), \
            patch.object(sync, "fetch_orcid_work_detail", return_value={"type": "journal-article"}), \
            patch.object(sync, "fetch_crossref", side_effect=records.__getitem__), \
            patch.object(atlas, "pmc_article", side_effect=lambda doi: {
                "article_type": "editorial" if doi.endswith("/editorial") else "research-article"
            }), \
            patch.object(atlas, "publisher_article", return_value={}), \
            patch.object(atlas, "geocode", return_value=city), \
            patch.dict(sync.os.environ, PUBLICATION_REVIEW_FILE=str(root / "review.md")):
        created = sync.sync("test", folder, False)
    subprocess.run([HUGO, "--contentDir", str(root / "content"), "--destination", str(root / "public")],
                   cwd=repo, check=True, stdout=subprocess.DEVNULL)
    return created


class PublicationMapTests(unittest.TestCase):
    @unittest.skipUnless(HUGO, "Hugo is required for the site integration test")
    def test_import_builds_only_eligible_publications_and_their_map_data(self):
        from bs4 import BeautifulSoup

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(build_sample_import(root), 4)  # Three articles and one hidden draft
            html = (root / "public/publications/index.html").read_text()
            items = BeautifulSoup(html, "html.parser").select("[data-publication]")
            self.assertEqual(len(items), 3)
            self.assertEqual([item.h2.text for item in items], [
                "Irrigation in the Yakima River Basin", "Flood risk in Clemson, South Carolina",
                "Methods without a named site",
            ])
            pins = [item.select_one("[data-place]") for item in items]
            self.assertEqual(pins[0].text, "Yakima River Basin, Washington")
            self.assertEqual((pins[1]["data-lat"], pins[1]["data-lon"]), ("34.68", "-82.84"))
            self.assertIsNone(pins[2])
            self.assertIn("Check location", (root / "review.md").read_text())

    @patch.object(atlas, "read_url")
    def test_publisher_classification_overrides_journal_metadata(self, read):
        paper = {"title": "Annual water outlook", "doi": "10.1088/test", "abstract": ""}
        read.side_effect = [b'{"records":[]}', b"""<meta name="citation_doi" content="10.1088/test">
            <meta name="citation_article_type" content="Editorial">"""]
        self.assertEqual(atlas.enrich(paper, "test", Path("unused"), True), "editorial")
        self.assertNotIn("studies", paper)
        self.assertNotIn("figure", paper)

    @patch.object(atlas, "figure_file", return_value=None)
    @patch.object(atlas, "pmc_article")
    def test_site_map_caption_supplies_missing_study_location(self, article, _):
        article.return_value = {"figures": [("Fig. 1", "Study area: Yakima River Basin", "map.jpg")]}
        paper = {"title": "Water limits", "doi": "10.1234/test", "abstract": "An irrigation study."}
        atlas.enrich(paper, "test", Path("unused"), True)
        self.assertEqual(paper["studies"], ["yakima"])

    def test_specific_geographies_including_multi_site_papers(self):
        for title, expected in [
            ("Irrigation in the Sheridan–6 LEMA", ["sheridan"]),
            ("Irrigation in the SD-6 LEMA", ["sheridan"]),
            ("Comparing the Yakima River Basin and Tualatin River Basin", ["yakima", "tualatin"]),
            ("From Alamosa County to the city of Denver", ["alamosa", "denver"]),
            ("Data across the United States", ["us"]),
        ]:
            with self.subTest(title=title):
                self.assertEqual(atlas.match_areas(title)["studies"], expected)

    @patch.object(atlas, "read_url")
    def test_only_confirmed_geocoding(self, read):
        read.return_value = b'{"results":[{"name":"Clemson","admin1":"South Carolina","latitude":34.68,"longitude":-82.83}]}'
        found = atlas.match_areas("Case study in Clemson, South Carolina.")
        self.assertEqual(found["locations"][0]["longitude"], -82.83)
        self.assertFalse(atlas.match_areas("Case study in Clemson, Montana."))
        read.return_value = b'{"results":[{"name":"Paris","country":"France","latitude":48,"longitude":2},{"name":"Paris","country":"France","latitude":44,"longitude":-1}]}'
        self.assertFalse(atlas.match_areas("Case study in Paris, France."))

    def test_only_supported_hosts_and_attributable_figures(self):
        for url in ["http://localhost/logo.jpg", "https://example.net/f.png", "https://iopscience.iop.org@localhost/a"]:
            with self.assertRaises(ValueError):
                atlas.read_url(url)
        choices = [
            ("Fig. 1", "Overview of modeling workflow", "a"),
            ("Fig. 2", "Study area, adapted from prior work", "b"),
            ("Fig. 3", "Map of the study region", "c"),
        ]
        self.assertEqual(atlas.choose_figure(choices)[1], "Fig. 3")
        self.assertIsNone(atlas.choose_figure(choices[1:2]))

    @patch.object(atlas, "read_url")
    def test_pmc_metadata_requires_matching_doi_and_article_license(self, read):
        record = b'{"records":[{"versions":[{"current":true,"pmcid":"PMC123.1"}]}]}'
        xml = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
          <article-id pub-id-type="doi">10.1234/test</article-id>
          <permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
          <abstract><p>Research abstract.</p></abstract></article-meta></front>
          <body><sec><title>Study area</title><p>The Yakima River Basin.</p></sec>
          <fig><label>Fig. 1</label><caption><p>Study area</p></caption>
          <graphic xlink:href="fig1.jpg"/></fig></body></article>"""
        read.side_effect = [record, xml, record, xml, record, xml.replace(b"/by/", b"/by-nd/")]
        article = atlas.pmc_article("10.1234/test")
        self.assertIn("Yakima", article["sections"][0])
        self.assertEqual(article["figures"][0][2], atlas.PMC + "/PMC123.1/fig1.jpg")
        self.assertFalse(atlas.pmc_article("10.1234/different"))
        self.assertFalse(atlas.pmc_article("10.1234/test")["figures"])

    @patch.object(atlas, "read_url")
    def test_article_extraction_rejects_unrelated_page_links(self, read):
        read.return_value = b"""<meta name="citation_doi" content="10.1088/test">
          <div class="wd-jnl-art-abstract">The full abstract.</div>
          <figure><img src="https://content.cld.iop.org/paper/fig2.jpg"><figcaption>Figure 2. Study area</figcaption></figure>
          <a href="https://creativecommons.org/licenses/by/4.0/">Other reference</a>"""
        self.assertFalse(atlas.publisher_article("10.1088/test")["figures"])
        read.return_value += b'<a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a>'
        article = atlas.publisher_article("10.1088/test")
        self.assertEqual(article["abstract"], "The full abstract.")
        self.assertEqual(article["figures"][0][0], "Figure 2")

    @patch.object(atlas, "read_url", side_effect=TimeoutError)
    def test_failed_services_still_keep_publication(self, _):
        paper = {"title": "Unspecified study", "abstract": "Preserve this.", "doi": "10.1088/test"}
        atlas.enrich(paper, "test", Path("unused"), True)
        self.assertEqual(paper["abstract"], "Preserve this.")
        self.assertNotIn("studies", paper)
        self.assertNotIn("figure", paper)

    @patch.object(atlas, "read_url")
    def test_reject_truncated_or_unexpected_figure(self, read):
        for data in [b"\xff\xd8\xffincomplete", b"\x89PNG\r\n\x1a\n", b"<html>Not an image</html>"]:
            read.return_value = data
            with self.assertRaises(ValueError):
                atlas.figure_file("https://content.cld.iop.org/image.png")

    def test_new_work_dry_run_actual_import_and_repeat(self):
        work = dict(title="Groundwater in the Sheridan-6 LEMA", doi="10.1088/test", type="journal-article",
                    put_code="001", year="2026", journal="Test Journal")
        record = {"title": [work["title"]], "DOI": work["doi"], "type": "journal-article",
                  "container-title": ["Environmental Research Communications"], "ISSN": ["2515-7620"],
                  "abstract": "Full abstract."}
        result = dict(figures=[("Fig. 1", "Study area", "https://content.cld.iop.org/image.png")])
        with tempfile.TemporaryDirectory() as root, \
                patch.object(sync, "get_orcid_token", return_value="test"), \
                patch.object(sync, "fetch_orcid_works", return_value=[work]), \
                patch.object(sync, "fetch_orcid_work_detail", return_value={}), \
                patch.object(sync, "fetch_crossref", return_value=record), \
                patch.dict(sync.os.environ, PUBLICATION_REVIEW_FILE=root + "/review.md"), \
                patch.object(atlas, "pmc_article", return_value=result), \
                patch.object(atlas, "figure_file", return_value=("png", b"test")):
            publications = Path(root) / "content/publications"
            publications.mkdir(parents=True)
            self.assertEqual(sync.sync("test", publications, True), 1)
            self.assertFalse(list(publications.iterdir()))
            self.assertFalse((Path(root) / "assets").exists())
            report = Path(root) / "review.md"
            self.assertFalse(report.exists())
            self.assertEqual(sync.sync("test", publications, False), 1)
            entry = next(publications.glob("*.md"))
            content = tomllib.loads(entry.read_text().split("+++")[1])
            self.assertEqual(content["abstract"], "Full abstract.")
            self.assertTrue(content["peer_reviewed_journal"])
            self.assertIn("Sheridan-6 LEMA", report.read_text())
            self.assertEqual(content["studies"], ["sheridan"])
            self.assertEqual((Path(root) / "assets/publications" / content["figure"]).read_bytes(), b"test")
            self.assertEqual(sync.sync("test", publications, False), 0)
            self.assertEqual(report.read_text().count("### "), 1)
            self.assertEqual(len(list(publications.iterdir())), 1)

