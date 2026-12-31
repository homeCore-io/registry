"""Whether a file may be a plugin's icon.

The same rules homeCore applies when it installs a package or shows a Catalog
icon (core: crates/hc-api/src/plugin_icon.rs). The community store carries a
copy of this file. Change all three together.

An icon is SVG or PNG, told from its bytes, never its name.

PNG: square, 128 to 512 px a side, at most 200 KB.
SVG: at most 100 KB, well-formed XML with an <svg> root in the SVG namespace,
and nothing that runs or reaches out: no script, no foreignObject, no event
handlers, no links or pictures from anywhere but the file itself (#name, or an
embedded PNG or JPEG), no @import, no DOCTYPE or entities.

    kind = check_icon(data)      # "svg" or "png"; raises IconRefused(why)

Standard library only.
"""
import struct
import sys
import xml.etree.ElementTree as ET

PNG_MAX_BYTES = 200 * 1024
SVG_MAX_BYTES = 100 * 1024
PNG_MIN_SIDE = 128
PNG_MAX_SIDE = 512
MAX_BYTES = max(PNG_MAX_BYTES, SVG_MAX_BYTES)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SVG_NS = "http://www.w3.org/2000/svg"
CONTENT_TYPES = {"svg": "image/svg+xml", "png": "image/png"}

_REFUSED_TAGS = {
    "script", "foreignobject", "iframe", "object", "embed", "audio", "video",
    "handler", "listener",
}


class IconRefused(ValueError):
    """Why a file is not an icon, as a person reads it."""


def check_icon(data: bytes) -> str:
    """`svg` or `png` for a file that may be an icon; IconRefused otherwise."""
    if data.startswith(PNG_SIGNATURE):
        _check_png(data)
        return "png"
    _check_svg(data)
    return "svg"


def _kb(n: int) -> int:
    return -(-n // 1024)


def _check_png(data: bytes) -> None:
    if len(data) > PNG_MAX_BYTES:
        raise IconRefused(
            f"the PNG is {_kb(len(data))} KB; an icon is at most {PNG_MAX_BYTES // 1024} KB"
        )
    header = data[8:24]
    if len(header) < 16 or header[4:8] != b"IHDR":
        raise IconRefused("the PNG is damaged: it has no header")
    width, height = struct.unpack(">II", header[8:16])
    if width != height:
        raise IconRefused(f"the PNG is {width} by {height} px; an icon is square")
    if not PNG_MIN_SIDE <= width <= PNG_MAX_SIDE:
        raise IconRefused(
            f"the PNG is {width} px a side; an icon is {PNG_MIN_SIDE} to {PNG_MAX_SIDE} px"
        )


def _squeezed(value: str) -> str:
    """Lower case, with every space and control character removed."""
    return "".join(c for c in value if not c.isspace() and c.isprintable()).lower()


def _shortened(value: str) -> str:
    value = value.strip()
    return value[:40] + "…" if len(value) > 40 else value


def _local_ref(value: str) -> bool:
    """A link that stays inside the file: #name, or an embedded PNG or JPEG."""
    v = _squeezed(value)
    if v.startswith("#"):
        return True
    for kind in ("data:image/png", "data:image/jpeg"):
        if v.startswith(kind) and v[len(kind):len(kind) + 1] in (";", ","):
            return True
    return False


def _check_css(css: str, whole_style: bool) -> None:
    lower = css.lower()
    if whole_style:
        if "@import" in lower:
            raise IconRefused("the SVG's styles use @import; an icon carries its own styles")
        if "\\" in lower:
            raise IconRefused("the SVG's styles use a backslash escape; write them plainly")
    rest = lower
    while "url(" in rest:
        rest = rest[rest.index("url(") + 4:]
        target = rest.split(")", 1)[0].strip().strip("\"'")
        if not _local_ref(target):
            raise IconRefused(
                f"the SVG uses url({_shortened(target)}), which points outside the file"
            )


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _check_svg(data: bytes) -> None:
    if len(data) > SVG_MAX_BYTES:
        raise IconRefused(
            f"the SVG is {_kb(len(data))} KB; an icon is at most {SVG_MAX_BYTES // 1024} KB"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise IconRefused("it is neither a PNG nor an SVG (an SVG is UTF-8 text)") from None
    lower = text.lower()
    # Before any parser sees it: no entity is ever expanded.
    if "<!doctype" in lower or "<!entity" in lower:
        raise IconRefused("the SVG has a DOCTYPE or entities; an icon has neither")
    if "<?xml-stylesheet" in lower:
        raise IconRefused("the SVG links a stylesheet; an icon carries its own styles")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise IconRefused(f"it is neither a PNG nor an SVG that can be read ({e})") from None
    if root.tag != f"{{{SVG_NS}}}svg":
        raise IconRefused(
            f'the file is XML but not an SVG: its root must be <svg xmlns="{SVG_NS}">'
        )
    for node in root.iter():
        if not isinstance(node.tag, str):
            continue
        tag = _local(node.tag).lower()
        if tag in _REFUSED_TAGS:
            raise IconRefused(f"the SVG has a <{tag}> element; an icon is a drawing only")
        for raw_name, value in node.attrib.items():
            name = _local(raw_name).lower()
            if name.startswith("on"):
                raise IconRefused(
                    f"the SVG has an event handler ({name}) on <{tag}>; an icon is a drawing only"
                )
            if "javascript:" in _squeezed(value):
                raise IconRefused(f"the SVG has a javascript: link on <{tag}>")
            if name == "href" and not _local_ref(value):
                raise IconRefused(
                    f"<{tag}> in the SVG points outside the file ({_shortened(value)}); an icon "
                    "may use only its own parts (#name) and embedded PNG or JPEG pictures"
                )
            try:
                _check_css(value, name == "style")
            except IconRefused as e:
                raise IconRefused(f"{e} (on <{tag}>)") from None
        if tag == "style":
            try:
                _check_css("".join(node.itertext()), True)
            except IconRefused as e:
                raise IconRefused(f"{e} (in <style>)") from None


if __name__ == "__main__":
    # python icon_check.py <file>...   exit 1 and say why for the first bad one.
    for path in sys.argv[1:]:
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_BYTES + 1)
            print(f"{path}: {check_icon(data)}")
        except (OSError, IconRefused) as e:
            sys.exit(f"{path}: {e}")
