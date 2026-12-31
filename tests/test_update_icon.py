"""update-icon.py against a throwaway index. Run: python -m unittest discover -s tests"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from test_icon_check import GOOD_SVG, png, svg

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
DARK_SVG = svg('<circle cx="32" cy="32" r="20" fill="#fff"/>')


class UpdateIcon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.public = os.path.join(self.tmp.name, "public")
        os.makedirs(self.public)
        self.index = os.path.join(self.public, "index.json")
        for version in ("0.1.0", "0.1.1", "0.1.2"):
            self.run_script(
                "update-index.py", self.index, "plugin.demo", "Demo", version, "linux",
                "x86_64", f"https://example.invalid/demo-{version}.tar.zst", "ab" * 32,
            )

    def run_script(self, script, *args):
        got = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, script), *args],
            capture_output=True, text=True,
        )
        self.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout

    def icon(self, version, theme, data):
        path = os.path.join(self.tmp.name, "upload")
        with open(path, "wb") as f:
            f.write(data)
        return self.run_script(
            "update-icon.py", self.index, self.public, "plugin.demo", version, theme, path
        )

    def text(self):
        with open(self.index) as f:
            return f.read()

    def plugin(self):
        return json.loads(self.text())["plugins"][0]

    def test_an_icon_is_copied_and_listed_with_its_hash(self):
        self.icon("0.1.1", "light", GOOD_SVG)
        self.icon("0.1.1", "dark", png(256, 256))
        p = self.plugin()
        self.assertEqual(
            p["icon"],
            {
                "path": "icons/plugin.demo.svg",
                "sha256": hashlib.sha256(GOOD_SVG).hexdigest(),
                "size": len(GOOD_SVG),
                "type": "image/svg+xml",
                "version": "0.1.1",
            },
        )
        self.assertEqual(p["icon_dark"]["path"], "icons/plugin.demo-dark.png")
        self.assertEqual(p["icon_dark"]["type"], "image/png")
        with open(os.path.join(self.public, "icons/plugin.demo.svg"), "rb") as f:
            self.assertEqual(f.read(), GOOD_SVG)
        # Again: nothing changes, so nothing is signed again.
        before = self.text()
        self.icon("0.1.1", "light", GOOD_SVG)
        self.icon("0.1.1", "dark", png(256, 256))
        self.assertEqual(self.text(), before)

    def test_a_refused_icon_leaves_the_listing_as_it_was(self):
        self.icon("0.1.0", "light", GOOD_SVG)
        out = self.icon("0.1.1", "light", svg("<script>alert(1)</script>"))
        self.assertIn("::warning::plugin.demo 0.1.1: the light icon was not used", out)
        self.assertIn("<script>", out)
        p = self.plugin()
        self.assertEqual(p["icon"]["version"], "0.1.0")
        self.assertEqual(len(p["versions"]), 3)

    def test_an_older_version_never_brings_its_icon_back(self):
        self.icon("0.1.2", "light", GOOD_SVG)
        self.icon("0.1.0", "light", png(128, 128))
        self.assertEqual(self.plugin()["icon"]["path"], "icons/plugin.demo.svg")
        self.assertFalse(os.path.exists(os.path.join(self.public, "icons/plugin.demo.png")))

    def test_a_dark_icon_goes_with_a_usual_one_of_its_version(self):
        out = self.icon("0.1.0", "dark", DARK_SVG)
        self.assertIn("only beside a usual one", out)
        self.assertNotIn("icon_dark", self.plugin())
        self.icon("0.1.0", "light", GOOD_SVG)
        self.icon("0.1.0", "dark", DARK_SVG)
        self.assertIn("icon_dark", self.plugin())
        # A newer usual icon, as PNG this time, with no dark one of its own.
        self.icon("0.1.1", "light", png(128, 128))
        p = self.plugin()
        self.assertEqual(p["icon"]["path"], "icons/plugin.demo.png")
        self.assertNotIn("icon_dark", p)
        self.assertEqual(os.listdir(os.path.join(self.public, "icons")), ["plugin.demo.png"])


if __name__ == "__main__":
    unittest.main()
