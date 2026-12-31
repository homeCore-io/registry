#!/usr/bin/env python3
"""Give a plugin in the registry index its icon.

    python scripts/update-icon.py <index.json> <public_dir> <id> <version> <light|dark> <file>

Run after update-index.py has listed `version`. The file is checked
(icon_check.py, the rules homeCore itself applies), copied to
`<public_dir>/icons/<id>.<ext>` (`<id>-dark.<ext>` for dark themes) and named
in the index at the plugin's level:

    "icon": {"path": "icons/plugin.wled.svg", "sha256": "…", "size": 1234,
             "type": "image/svg+xml", "version": "0.2.13"}

homeCore fetches `path` beside the index and holds the file to `sha256` and
`size`; the index is signed, so they are what it trusts. `version` is the
release the icon came from: an icon is replaced only by one from the same or a
newer version, so publishing an old version again never brings an old icon
back. `ext` and `type` come from the file's bytes, never its name.

An icon that is refused never fails a publish. The plugin is listed as it was
(with the icon of an older version, if it had one), this prints why as a
workflow warning, and exits 0. A dark icon is used only beside a usual one of
the same version; a usual icon from a newer version drops an older dark one.
Idempotent: the same file for the same version changes nothing.
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icon_check import CONTENT_TYPES, MAX_BYTES, IconRefused, check_icon  # noqa: E402
from versions import compare_versions  # noqa: E402


def skip(pid, version, theme, why):
    """Say why an icon was not used, where a person looking at the run sees it."""
    line = f"{pid} {version}: the {theme} icon was not used: {why}"
    print(f"::warning::{line}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"- {line}\n")
    sys.exit(0)


def main():
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    index_path, public_dir, pid, version, theme, file = sys.argv[1:7]
    if theme not in ("light", "dark"):
        sys.exit("theme is light or dark")
    # The id becomes a file name.
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", pid):
        sys.exit(f"`{pid}` is not a plugin id")
    key = "icon" if theme == "light" else "icon_dark"

    with open(index_path) as f:
        idx = json.load(f)
    plug = next((p for p in idx.get("plugins", []) if p["id"] == pid), None)
    if plug is None:
        sys.exit(f"{pid} is not in {index_path}: list the version first (update-index.py)")

    try:
        with open(file, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        skip(pid, version, theme, f"the file could not be read ({e})")
    try:
        kind = check_icon(data)
    except IconRefused as e:
        skip(pid, version, theme, str(e))

    have = plug.get(key)
    if have and compare_versions(version, have.get("version", "0")) < 0:
        print(f"{pid}: keeps the {theme} icon of {have.get('version')}, newer than {version}")
        return
    if theme == "dark":
        light = plug.get("icon")
        if not light or light.get("version") != version:
            skip(pid, version, theme, "a dark icon is used only beside a usual one of the same version")

    stem = pid if theme == "light" else f"{pid}-dark"
    icons_dir = os.path.join(public_dir, "icons")
    os.makedirs(icons_dir, exist_ok=True)
    for ext in CONTENT_TYPES:
        if ext != kind:
            try:
                os.remove(os.path.join(icons_dir, f"{stem}.{ext}"))
            except FileNotFoundError:
                pass
    with open(os.path.join(icons_dir, f"{stem}.{kind}"), "wb") as f:
        f.write(data)
    plug[key] = {
        "path": f"icons/{stem}.{kind}",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "type": CONTENT_TYPES[kind],
        "version": version,
    }
    # A usual icon from a newer version: the dark one drawn for an older
    # version no longer goes with it. This release's own follows, if it has one.
    dark = plug.get("icon_dark")
    if theme == "light" and dark and dark.get("version") != version:
        for ext in CONTENT_TYPES:
            try:
                os.remove(os.path.join(icons_dir, f"{pid}-dark.{ext}"))
            except FileNotFoundError:
                pass
        del plug["icon_dark"]

    with open(index_path, "w") as f:
        json.dump(idx, f, indent=2)
        f.write("\n")
    print(f"{pid} {version}: {theme} icon -> icons/{stem}.{kind} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
