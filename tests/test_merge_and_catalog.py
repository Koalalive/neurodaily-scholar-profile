import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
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

    def test_reviewed_non_biomedical_draft_exports_user_choices(self):
        record = {
            "scholar": {"name": "Example Urbanist"},
            "works": [{"title": "Housing affordability and land-use planning"}],
        }
        draft = {
            "domain": "general",
            "interests": ["zoning", "housing affordability"],
            "exclude": ["clinical"],
            "sources": {
                "pubmed": {"enabled": False},
                "openalex": {"enabled": True, "max_results": 0},
                "city_data": {
                    "type": "json_api", "url": "https://example.org/data", "kind": "policy",
                    "items_path": "data.items", "map": {"title": "name", "date": "published"},
                },
            },
            "journals": ["Journal of Urban Affairs"],
            "scholars": [],
            "rules": {"policy": "housing"},
            "windows": {"daily_paper_hours": 72},
        }
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            evidence_path, draft_path = tmp / "evidence.json", tmp / "draft.json"
            old_path, out_path = tmp / "old.json", tmp / "profile.json"
            evidence_path.write_text(json.dumps(record), encoding="utf-8")
            draft_path.write_text(json.dumps(draft), encoding="utf-8")
            old_path.write_text(json.dumps(self._curated(build(record))), encoding="utf-8")
            cmd = [sys.executable, str(ROOT / "scripts/build_profile.py"),
                   str(evidence_path), "--draft", str(draft_path), "--merge", str(old_path),
                   "--out", str(out_path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            cfg = json.loads(out_path.read_text(encoding="utf-8"))["config"]
            self.assertEqual(cfg["profile"], "keep-me")
            self.assertEqual(cfg["global_keywords"], draft["interests"])
            self.assertEqual(cfg["search"]["query"], '(zoning OR "housing affordability") AND NOT (clinical)')
            self.assertEqual(cfg["search"]["authors"], [])
            self.assertEqual(cfg["search"]["journals"], draft["journals"])
            self.assertEqual(cfg["search"]["rules"], draft["rules"])
            self.assertFalse(cfg["sources"]["pubmed"]["enabled"])
            self.assertEqual(cfg["sources"]["openalex"]["max_results"], 0)
            self.assertEqual(cfg["sources"]["city_data"]["items_path"], "data.items")
            self.assertEqual(cfg["windows"]["daily_paper_hours"], 72)

            original = out_path.read_bytes()
            draft["sources"]["pubmed"]["enabled"] = "false"
            draft_path.write_text(json.dumps(draft), encoding="utf-8")
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("sources.pubmed.enabled", result.stderr)
            self.assertEqual(out_path.read_bytes(), original)

    def test_merge_accepts_plain_config(self):
        new_profile = build(evidence(), "Example Scholar")
        merged = merge_profile(new_profile, self._curated(new_profile)["config"])
        self.assertEqual(merged["config"]["profile"], "keep-me")


if __name__ == "__main__":
    unittest.main()
