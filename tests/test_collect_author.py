import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from collect_scholar import _orcid, _pubmed_author_term  # noqa: E402


class CollectAuthorTests(unittest.TestCase):
    def test_pubmed_author_first_last(self):
        self.assertEqual(_pubmed_author_term("Nolan Williams"), "Williams N")

    def test_pubmed_author_first_middle_last(self):
        self.assertEqual(_pubmed_author_term("Jane Q Public"), "Public JQ")

    def test_pubmed_author_comma_form(self):
        self.assertEqual(_pubmed_author_term("Williams, Nolan"), "Williams N")

    def test_pubmed_author_already_initials(self):
        self.assertEqual(_pubmed_author_term("Williams N"), "Williams N")

    def test_pubmed_author_single_token_or_nonlatin_passthrough(self):
        self.assertEqual(_pubmed_author_term("Williams"), "Williams")
        self.assertEqual(_pubmed_author_term("张伟"), "张伟")

    def test_orcid_normalizes_and_rejects(self):
        self.assertEqual(_orcid("0000-0002-1825-0097"), "0000-0002-1825-0097")
        self.assertEqual(_orcid("orcid.org/0000-0002-1825-009x"), "0000-0002-1825-009X")
        self.assertIsNone(_orcid("not-an-orcid"))


if __name__ == "__main__":
    unittest.main()
