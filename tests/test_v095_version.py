"""Release-history checks for Defrostr v0.9.5 (the current-version alignment moved to test_v096_version.py)."""
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class TestReleaseHistoryV095(unittest.TestCase):
    def test_release_docs_keep_the_v095_entries(self):
        changelog = (SRC_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(changelog.index("## [0.9.5]"), changelog.index("## [0.9.4]"))
        self.assertIn("Scrollable Top Bar", changelog)
        self.assertIn("String Tool Arguments", changelog)
        # the string-arguments entry belongs to 0.9.5, not to 0.9.4
        self.assertLess(changelog.index("String Tool Arguments"), changelog.index("## [0.9.4]"))
        self.assertTrue((SRC_DIR / "RELEASE_BODY_v0.9.5.md").exists())


if __name__ == "__main__":
    unittest.main()
