import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VersionSyncTests(unittest.TestCase):
    def test_version_file_matches_skill_and_readme(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        match = re.search(r"^metadata:\n  version:[ \t]*(\S+)[ \t]*$", skill, re.MULTILINE)
        self.assertIsNotNone(match, "SKILL.md frontmatter has no version")
        self.assertEqual(match.group(1), version)

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(version, readme)


if __name__ == "__main__":
    unittest.main()
