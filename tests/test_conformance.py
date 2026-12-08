import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import conformance  # noqa: E402
from build_profile import build  # noqa: E402


@unittest.skipUnless(conformance.app_available(), "NeuroDaily app not importable")
class ConformanceTests(unittest.TestCase):
    def test_committed_examples_match_app(self):
        for rel in ("examples/nolan-williams/profile.json",
                    "examples/neurodaily-profile.example.json"):
            self.assertEqual(conformance.check(str(ROOT / rel)), [], rel)

    def test_fresh_psychiatry_build_matches_app(self):
        evidence = json.loads((ROOT / "examples" / "nolan-williams" / "evidence.json").read_text())
        profile = build(evidence, "Nolan Williams", "nolan-williams",
                        domain="psychiatry", scholars=["Nolan Williams"],
                        author_mode="track")
        self.assertEqual(conformance.check_document(profile), [])

    def test_fresh_custom_domain_build_matches_app(self):
        import copy
        import catalog
        data = copy.deepcopy(catalog.load())
        data["domains"]["materials"] = {
            "needles": ["polymer"],
            "sources": {"journal": {"enabled": True, "max_results": 50, "lookback_days": 2}},
            "journals": [{"name": "Advanced Materials", "url": "", "rss": "",
                          "category": "materials"}],
        }
        evidence = json.loads((ROOT / "examples" / "scholar-evidence.example.json").read_text())
        profile = build(evidence, "Materials Scholar", domain="materials", catalog_data=data)
        self.assertEqual(conformance.check_document(profile), [])


if __name__ == "__main__":
    unittest.main()
