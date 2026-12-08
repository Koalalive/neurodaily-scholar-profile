import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import catalog  # noqa: E402
from build_profile import build, merge_profile  # noqa: E402
from validate import validate_document  # noqa: E402


def evidence():
    return json.loads((ROOT / "examples" / "scholar-evidence.example.json").read_text())


def custom_catalog():
    data = copy.deepcopy(catalog.load())
    data["domains"]["materials"] = {
        "needles": ["polymer", "catalysis", "crystal"],
        "sources": {
            "journal": {"enabled": True, "max_results": 200, "lookback_days": 2},
            "pubmed": {"enabled": True, "max_results": 200, "lookback_days": 2},
        },
        "journals": [{"name": "Advanced Materials", "url": "", "rss": "", "category": "materials"}],
    }
    return data


class CatalogTests(unittest.TestCase):
    def test_default_catalog_loads_domains_and_hints(self):
        data = catalog.load()
        self.assertIn("psychiatry", data["domains"])
        self.assertTrue(data["general_journals"])
        self.assertTrue(catalog.field_hints(data))

    def test_custom_domain_builds_with_its_journals(self):
        profile = build(evidence(), "Materials Scholar", domain="materials",
                        catalog_data=custom_catalog())
        names = [row["name"] for row in profile["config"]["journals"]]
        self.assertIn("Advanced Materials", names)
        errors, _ = validate_document(profile)
        self.assertEqual(errors, [])

    def test_unknown_domain_is_rejected(self):
        with self.assertRaises(ValueError):
            build(evidence(), "Nobody", domain="does-not-exist",
                  catalog_data=custom_catalog())


class MergeProfileTests(unittest.TestCase):
    def _curated(self, new_profile):
        existing = copy.deepcopy(new_profile)
        cfg = existing["config"]
        cfg["profile"] = "keep-me"
        cfg["search"]["query"] = "CUSTOM QUERY"
        cfg["search"]["authors"] = ["Existing Author"]
        cfg["sources"] = {"arxiv": {"enabled": False, "max_results": 5, "lookback_days": 2}}
        cfg["windows"] = {"funding_hours": 999}
        cfg["journals"] = [{"name": "My Custom Journal", "url": "", "rss": "",
                            "category": "custom"}]
        cfg["policy_feeds"] = ["https://example.org/feed.xml"]
        return existing

    def test_merge_preserves_curated_fields(self):
        new_profile = build(evidence(), "Example Scholar")
        merged = merge_profile(new_profile, self._curated(new_profile),
                               extra_exclude=["pediatric"])
        cfg = merged["config"]
        self.assertEqual(cfg["profile"], "keep-me")
        self.assertIn("CUSTOM QUERY", cfg["search"]["query"])
        self.assertIn("pediatric", cfg["search"]["query"])
        self.assertIn("AND NOT (", cfg["search"]["query"])
        self.assertIn("Existing Author", cfg["search"]["authors"])
        self.assertFalse(cfg["sources"]["arxiv"]["enabled"])
        self.assertIn("pubmed", cfg["sources"])
        self.assertEqual(cfg["windows"]["funding_hours"], 999)
        self.assertEqual(cfg["windows"]["daily_trials_hours"], 36)
        self.assertEqual(cfg["journals"][0]["name"], "My Custom Journal")
        self.assertGreater(len(cfg["journals"]), 1)
        self.assertEqual(cfg["policy_feeds"][0], "https://example.org/feed.xml")
        errors, _ = validate_document(merged)
        self.assertEqual(errors, [])

    def test_merge_with_explicit_query_overrides_existing(self):
        new_profile = build(evidence(), "Example Scholar", query_override="NEW QUERY")
        merged = merge_profile(new_profile, self._curated(build(evidence(), "Example Scholar")),
                               keep_query=False)
        self.assertEqual(merged["config"]["search"]["query"], "NEW QUERY")

    def test_merge_accepts_plain_config(self):
        new_profile = build(evidence(), "Example Scholar")
        merged = merge_profile(new_profile, self._curated(new_profile)["config"])
        self.assertEqual(merged["config"]["profile"], "keep-me")


if __name__ == "__main__":
    unittest.main()
