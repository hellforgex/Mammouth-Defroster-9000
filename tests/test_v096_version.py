"""Version alignment for Defrostr v0.9.6."""
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import gui  # noqa: E402


class TestVersionAlignmentV096(unittest.TestCase):
    def test_version_alignment(self):
        import server
        self.assertEqual(gui.APP_VERSION, "v0.9.9-beta")
        self.assertIn("Defrostr (v0.9.9-beta)", server.mcp.instructions or "")
        self.assertIn('version = "0.9.9-beta"', (SRC_DIR / "pyproject.toml").read_text(encoding="utf-8"))
        lock = (SRC_DIR / "uv.lock").read_text(encoding="utf-8")
        self.assertRegex(lock, r'name = "defrostr"\r?\nversion = "0\.9\.9-beta"')
        build_bat = (SRC_DIR / "build.bat").read_text(encoding="utf-8")
        self.assertIn("Defrostr-v0.9.9-beta-windows-x64.zip", build_bat)
        self.assertIn("Defrostr-v0.9.9-beta", build_bat)
        self.assertNotIn("0.9.5", build_bat)

    def test_release_docs_mention_the_version(self):
        changelog = (SRC_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(changelog.index("## [0.9.9-beta]"), changelog.index("## [0.9.8]"))
        self.assertLess(changelog.index("## [0.9.8]"), changelog.index("## [0.9.7]"))
        self.assertLess(changelog.index("## [0.9.6]"), changelog.index("## [0.9.5]"))
        self.assertIn("Token Diet", changelog)
        self.assertIn("Buffy", changelog)
        notes = (SRC_DIR / "RELEASE_NOTES.md").read_text(encoding="utf-8")
        self.assertIn("**Current Version:** **v0.9.9-beta**", notes)
        self.assertIn("What's New in v0.9.9-beta", notes)
        readme = (SRC_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("What's New in v0.9.8", readme)
        self.assertIn("What's New in v0.9.7", readme)
        self.assertIn("What's New in v0.9.6", readme)
        self.assertTrue((SRC_DIR / "RELEASE_BODY_v0.9.8.md").exists())
        self.assertTrue((SRC_DIR / "RELEASE_BODY_v0.9.6.md").exists())

    def test_new_config_defaults_are_documented(self):
        import config
        srv = config.DEFAULT_CONFIG["server"]
        self.assertEqual(srv["max_result_chars"], 20000)
        self.assertIs(srv["structured_content"], False)
        self.assertEqual(srv["tool_listing"], "compact")


if __name__ == "__main__":
    unittest.main()
