"""The icon rules, case for case the ones core tests
(core/crates/hc-api/src/plugin_icon.rs). Run: python -m unittest discover -s tests"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from icon_check import PNG_MAX_BYTES, PNG_SIGNATURE, SVG_MAX_BYTES, IconRefused, check_icon  # noqa: E402

GOOD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
    'viewBox="0 0 64 64"><defs><linearGradient id="g"><stop offset="0" stop-color="#28a"/>'
    '</linearGradient><path id="p" d="M8 8h48v48H8z"/></defs><style>.a{fill:url(#g)}</style>'
    '<use xlink:href="#p" class="a"/><rect width="8" height="8" style="fill:url(\'#g\')"/></svg>'
).encode()


def png(width, height, size=400):
    head = PNG_SIGNATURE + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height)
    return head.ljust(size, b"\0")


def svg(inner):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink">{inner}</svg>'
    ).encode()


class IconCheck(unittest.TestCase):
    def refused(self, data):
        with self.assertRaises(IconRefused) as got:
            check_icon(data)
        return str(got.exception)

    def test_a_plain_svg_and_a_square_png_are_icons(self):
        self.assertEqual(check_icon(GOOD_SVG), "svg")
        self.assertEqual(check_icon(png(128, 128)), "png")
        self.assertEqual(check_icon(png(512, 512, PNG_MAX_BYTES)), "png")
        embedded = svg(
            '<image href="data:image/png;base64,AAAA"/>'
            '<image xlink:href="data:image/jpeg;base64,AAAA"/>'
        )
        self.assertEqual(check_icon(embedded), "svg")

    def test_what_is_neither_is_refused(self):
        self.assertIn("neither a PNG nor an SVG", self.refused(b"GIF89a...."))
        self.assertIn("neither a PNG nor an SVG", self.refused(b"\xff\xd8\xff\xe0\x00\x10"))
        self.assertIn("not an SVG", self.refused(b"<html><body/></html>"))
        self.assertIn("not an SVG", self.refused(b"<svg/>"))
        self.assertIn("neither", self.refused(b'<svg xmlns="http://www.w3.org/2000/svg">'))

    def test_a_png_is_square_of_a_size_and_small(self):
        self.assertIn("square", self.refused(png(256, 128)))
        self.assertIn("128 to 512", self.refused(png(64, 64)))
        self.assertIn("128 to 512", self.refused(png(1024, 1024)))
        self.assertIn("at most 200 KB", self.refused(png(256, 256, PNG_MAX_BYTES + 1)))
        self.assertIn("damaged", self.refused(PNG_SIGNATURE))

    def test_an_svg_is_small(self):
        self.assertIn("at most 100 KB", self.refused(svg("<!--" + "x" * SVG_MAX_BYTES + "-->")))

    def test_an_svg_that_runs_or_reaches_out_is_refused(self):
        cases = [
            ("<script>alert(1)</script>", "<script>"),
            ("<SCRIPT/>", "<script>"),
            ("<foreignObject><p/></foreignObject>", "<foreignobject>"),
            ('<rect onclick="x()"/>', "event handler (onclick)"),
            ('<rect onLoad="x()"/>', "event handler (onload)"),
            ('<a href="javascript:alert(1)"><rect/></a>', "javascript:"),
            ('<a href=" java&#10;script:alert(1)"><rect/></a>', "javascript:"),
            ('<a xlink:href="https://example.com/"><rect/></a>', "points outside the file"),
            ('<use href="other.svg#part"/>', "points outside the file"),
            ('<use xlink:href="//example.com/x.svg#part"/>', "points outside the file"),
            ('<image href="https://example.com/x.png"/>', "points outside the file"),
            ('<image href="data:image/svg+xml;base64,AAAA"/>', "points outside the file"),
            ('<image href="data:text/html,hi"/>', "points outside the file"),
            ("<style>@import url(a.css);</style>", "@import"),
            ("<style>.a{fill:url(http://example.com/a.svg#g)}</style>", "url(http://example.com"),
            ("<style><![CDATA[.a{background:URL( 'https://example.com/a.png' )}]]></style>", "url("),
            ("<style>.a{fill:u\\72l(http://example.com/)}</style>", "backslash"),
            ('<rect style="fill:url(https://example.com/a.svg#g)"/>', "url(https://example.com"),
            ('<rect fill="url(http://example.com/a.svg#g)"/>', "url(http://example.com"),
            ("<iframe/>", "<iframe>"),
        ]
        for inner, why in cases:
            with self.subTest(inner):
                self.assertIn(why, self.refused(svg(inner)))
        doctype = (
            b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
            b'"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
            b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        )
        self.assertIn("DOCTYPE", self.refused(doctype))
        entity = (
            b'<!DOCTYPE svg [<!ENTITY a "aaaa">]>'
            b'<svg xmlns="http://www.w3.org/2000/svg">&a;</svg>'
        )
        self.assertIn("DOCTYPE", self.refused(entity))
        sheet = b'<?xml-stylesheet href="a.css"?><svg xmlns="http://www.w3.org/2000/svg"/>'
        self.assertIn("stylesheet", self.refused(sheet))


if __name__ == "__main__":
    unittest.main()
