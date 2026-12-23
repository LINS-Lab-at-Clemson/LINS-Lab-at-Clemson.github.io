import importlib.util
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "scripts" / "sync_orcid_publications.py"
SPEC = importlib.util.spec_from_file_location("sync_orcid_publications", SCRIPT)
sync = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(sync)


class PublicationSyncTests(unittest.TestCase):
    def test_only_journal_articles_are_selected_from_orcid(self):
        others = [{"type": kind, "display-index": 20} for kind in (
            "preprint", "dissertation-thesis", "conference-paper", "dataset",
            "working-paper", "book-chapter", "other", "report", "archive", None,
        )]
        article = {"type": "journal-article", "display-index": 1}
        self.assertFalse(sync.select_work_summary({"work-summary": others}))
        self.assertEqual(sync.select_work_summary({"work-summary": others + [article]}), article)

    def test_select_journal_version_own_doi_instead_of_related_preprint(self):
        def identifier(doi, relation):
            return {"external-id-type": "doi", "external-id-value": doi, "external-id-relationship": relation}

        journal = {"type": "journal-article", "external-ids": {"external-id": [
            identifier("10.1234/preprint", "version-of"), identifier("10.1234/paper", "self")
        ]}}
        group = {"work-summary": [{"type": "journal-article", "display-index": 3}, journal]}
        self.assertEqual(sync.external_id_value(sync.select_work_summary(group), "doi"), "10.1234/paper")

    def test_require_a_matching_journal_doi_and_issn(self):
        doi = "10.1088/test"
        paper = {"DOI": doi, "type": "journal-article", "ISSN": ["2515-7620"],
                 "container-title": ["Environmental Research Communications"], "title": ["Study"]}
        self.assertEqual(sync.journal_issns(doi, paper), {"2515-7620"})
        published = paper | {"relation": {"has-preprint": [{"id": "10.1234/preprint"}]}}
        self.assertEqual(sync.journal_issns(doi, published), {"2515-7620"})
        for change in [
            {"DOI": "10.1234/other"}, {"type": "posted-content"}, {"type": "dissertation"},
            {"type": "proceedings-article"}, {"type": "dataset"}, {"ISSN": []},
            {"container-title": ["ESS Open Archive"]}, {"title": ["Editorial: A note"]},
            {"title": ["Correction to: Study"]},
            {"title": ["Guest editorial: Water"]}, {"title": ["Publisher Correction: Study"]},
            {"subtype": "preprint"}, {"relation": {"is-preprint-of": [{"id": "10.1234/paper"}]}},
            {"update-to": [{"type": "correction"}]},
        ]:
            with self.subTest(change=change):
                self.assertFalse(sync.journal_issns(doi, paper | change))
        self.assertFalse(sync.journal_issns(doi, {}))

    def test_preprint_does_not_suppress_journal_version_and_unknown_journal_stays_draft(self):
        work = dict(doi="10.1234/paper", put_code="123", type="journal-article",
                    title="Water", year="2026", journal="New Journal")
        record = {"DOI": work["doi"], "type": work["type"], "ISSN": ["1234-5678"],
                  "container-title": [work["journal"]], "title": [work["title"]]}
        with tempfile.TemporaryDirectory() as root, \
                patch.object(sync, "get_orcid_token", return_value="test"), \
                patch.object(sync, "fetch_orcid_works", return_value=[work]), \
                patch.object(sync, "fetch_orcid_work_detail", return_value={}), \
                patch.object(sync, "fetch_crossref", return_value=record), \
                patch.object(sync.publication_map, "enrich", return_value=None), \
                patch.dict(sync.os.environ, PUBLICATION_REVIEW_FILE=root + "/review.md"):
            papers = Path(root) / "content/publications"
            papers.mkdir(parents=True)
            (papers / "preprint.md").write_text(
                '+++\ntitle = "Water"\ndoi = "10.1234/preprint"\norcid_put_code = "123"\n'
                'peer_reviewed_journal = false\ndraft = true\n+++\n')
            self.assertEqual(sync.sync("test", papers, False), 1)
            entry = tomllib.loads((papers / "2026-water.md").read_text().split("+++")[1])
            self.assertFalse(entry["peer_reviewed_journal"])
            self.assertTrue(entry["draft"])
            report = (Path(root) / "review.md").read_text()
            for label in ("DRAFT", "1234-5678", "Check location", "Add an approved figure", "missing"):
                self.assertIn(label, report)
            self.assertEqual(sync.sync("test", papers, False), 0)

    def test_normalize_doi(self):
        self.assertEqual(
            sync.normalize_doi("https://doi.org/10.1000/Example.1 "),
            "10.1000/example.1",
        )

    def test_clean_jats_abstract(self):
        self.assertEqual(
            sync.clean_text("<jats:p>An &amp; B <jats:italic>study</jats:italic>.</jats:p>"),
            "An & B study.",
        )

    def test_existing_doi_is_detected_case_insensitively(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.md"
            path.write_text(
                '+++\ntitle = "Example"\ndoi = "10.1000/ABC"\n+++\n',
                encoding="utf-8",
            )
            dois, _, titles = sync.scan_existing(Path(directory))
            self.assertIn("10.1000/abc", dois)
            self.assertIn("example", titles)

    def test_render_keeps_abstract(self):
        metadata = {
            "title": "Example",
            "year": 2026,
            "authors": "A. Author",
            "venue": "Journal, 1, 2",
            "doi": "10.1000/example",
            "abstract": "The complete abstract.",
            "orcid_put_code": "123",
        }
        output = sync.render_publication(metadata, 10)
        self.assertIn('abstract = "The complete abstract."', output)
        self.assertIn('orcid_put_code = "123"', output)

    def test_crossref_metadata_is_converted_to_front_matter_fields(self):
        work = {
            "title": "ORCID title",
            "year": "2025",
            "journal": "ORCID Journal",
            "doi": "10.1000/example",
            "put_code": "123",
        }
        crossref = {
            "title": ["Crossref title"],
            "published-online": {"date-parts": [[2026, 1, 2]]},
            "container-title": ["Water Journal"],
            "volume": "12",
            "issue": "3",
            "page": "40-51",
            "author": [
                {"given": "Ada", "family": "Lovelace"},
                {"given": "Grace", "family": "Hopper"},
            ],
            "abstract": "<jats:p>A useful abstract.</jats:p>",
        }
        metadata = sync.publication_metadata(work, {}, crossref)
        self.assertEqual(metadata["year"], 2026)
        self.assertEqual(metadata["authors"], "Ada Lovelace, and Grace Hopper")
        self.assertEqual(metadata["venue"], "Water Journal, 12(3), 40-51")
        self.assertEqual(metadata["abstract"], "A useful abstract.")


if __name__ == "__main__":
    unittest.main()
