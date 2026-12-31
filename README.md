# homeCore plugin registry

The signed index of installable plugins. Appliances fetch `index.json` +
`index.json.sig`, verify a detached **ed25519** signature over the exact bytes
of `index.json`, then download each artifact and check its `sha256`. Serving is
100% static (GitHub Pages) — there is no server.

- **Index + signature + pubkey** live here under `public/` and are served at
  `https://homeCore-io.github.io/registry/` (GitHub Pages, source = `public/`).
- **Artifacts** (`plugin.<id>-<ver>.tar.zst`) are NOT in this repo — they are
  hosted as **GitHub Release assets** on each plugin repo, and the index entries
  point at those download URLs.

## Trust root

`public/pubkey.txt` is the base64 ed25519 **public** key. The matching **private**
key is a GitHub Actions secret **`REGISTRY_SECRET_KEY`** (base64 of the 32-byte
seed) and is never committed. The same public key is baked into every appliance's
`[registry].public_key`, so an appliance only installs plugins signed by this key.

## Publishing (P2: plugin releases call this)

A plugin release uploads its `tar.zst` as a GitHub Release asset, then fires a
`repository_dispatch(publish-plugin)` at this repo with
`{id, name, version, os, arch, url, sha256, size?, min_core?}`. The `publish`
workflow adds/replaces that `(id, version, os, arch)` entry in `index.json`,
signs it, commits, and starts the `pages` workflow, which deploys `public/`
from `main`. (A push made with the workflow's own token doesn't start it.) If
the index is right on `main` but not served, run **Actions → "Deploy registry
to Pages"**.

Manual publish: **Actions → "Publish plugin to registry" → Run workflow** with the
same fields.

## One-time setup (runbook)

1. `bash scripts/gen-key.sh` **locally** — prints the base64 private seed and
   public key. Never commit or paste the private seed.
2. Repo → Settings → Secrets → Actions → add **`REGISTRY_SECRET_KEY`** = the
   base64 private seed.
3. Put the base64 public key in `public/pubkey.txt` and in every appliance's
   `[registry].public_key`.
4. Repo → Settings → Pages → Source = **GitHub Actions** (the `pages` workflow
   deploys `public/`).
5. Confirm `https://homeCore-io.github.io/registry/index.json` resolves.

The signature is over the **raw bytes** of `index.json` — never reformat it
between signing and serving, or verification fails.

## Interpreters

`index.json` also lists the interpreters plugin runtimes run plugins on, built
by [homeCore-io/interpreters](https://github.com/homeCore-io/interpreters). A
Python plugin package's `abi` (`cp313-manylinux_2_28`) names the series it needs
(`cp313`); homeCore picks the newest patch of it listed here and the runtime
fetches it through homeCore.

```json
{ "schema": "1", "plugins": [ … ],
  "interpreters": [
    { "kind": "python", "version": "3.13.18", "abi": "cp313", "os": "linux",
      "arch": "x86_64", "url": "…", "sha256": "…", "size": 13000000,
      "key_id": "prod-1", "upstream": "20261110" } ] }
```

`eol: true` marks a minor Python no longer fixes. The newest three patches of
each series stay listed. An interpreters release fires
`repository_dispatch(publish-interpreter)` with
`{kind, version, abi, os, arch, url, sha256, size, upstream, eol}`; the
`publish-interpreter` workflow indexes, signs and commits it. Manual:
**Actions → "Publish interpreter to registry"**.

## Engines

An engine is a program a plugin starts beside itself on its runtime, too large
or too tied to one CPU to ship inside the plugin: Zigbee2MQTT for the Zigbee
plugin. `index.json` lists the builds in `engines`, in an interpreter's shape,
where `kind` is the engine and `abi` its series (its major version):

```json
{ "engines": [
    { "kind": "zigbee2mqtt", "version": "2.14.4", "abi": "2", "os": "linux",
      "arch": "x86_64", "url": "…", "sha256": "…", "size": 60000000,
      "key_id": "prod-1", "upstream": "2.14.4" } ] }
```

A plugin build names what it needs (`"engines": [{"kind": "zigbee2mqtt",
"series": "2"}]` on its artifact, from `homecore.engines` in its
`package.json`). homeCore pins the newest of the series when the plugin is
installed, and moves it only when an admin asks. The newest six versions of a
series stay listed, so an older one is there to go back to. A release fires
`repository_dispatch(publish-engine)` with the interpreter's fields; manual:
**Actions → "Publish interpreter to registry"** with `list: engines`.

A plugin that runs on a runtime and owns MQTT topics outside `homecore/` has
them on its entry (`"topics": ["zigbee2mqtt"]`, from `homecore.topics`).

## Plugin icons (`icons/`)

A plugin may ship an icon, and one for dark themes. Its release uploads them
as release assets and names them in the dispatch (`about.icon_url`,
`icon_sha256`, `icon_dark_url`, `icon_dark_sha256`). `publish.yml` fetches
each, holds it to that sha256, and `scripts/update-icon.py` checks it, copies
it to `public/icons/<id>.<ext>` (`<id>-dark.<ext>`) and names it on the
plugin's entry:

```json
"icon": { "path": "icons/plugin.wled.svg", "sha256": "…", "size": 1234,
          "type": "image/svg+xml", "version": "0.2.13" }
```

The icon is the one of the newest version that has a good one. homeCore
fetches `path` beside the index and holds the file to `sha256` and `size`,
which the index's signature covers; browsers never ask this site for it.

The rules are in `scripts/icon_check.py`, the same ones homeCore applies when
it installs a package (core's `plugin_icon.rs`; the community store carries a
copy): SVG or PNG by content; PNG square, 128 to 512 px, at most 200 KB; SVG
at most 100 KB with nothing that runs or reaches outside the file. An icon
that is refused never fails a publish: the version is listed, the icon is not
used, and the run says why in a warning.

Tests: `python -m unittest discover -s tests`.

## UI extensions (`extensions.json`)

The web app's UI extensions (drawings and cards its looks can choose, from the
`hc-extensions` repo) have an index of their own, `public/extensions.json` +
`extensions.json.sig`, signed with the same key over the exact bytes. homeCore
never reads it: the app fetches it, verifies it with the same public key,
downloads an extension, checks its `sha256`, and unpacks it into its own data
directory.

An extension is the same file on every machine, so each version has one
download and no os or arch:

```json
{ "schema": "1", "extensions": [
  { "id": "hc-thermostat", "name": "Animated thermostat", "description": "…",
    "category": "Thermostats",
    "versions": [ { "version": "0.1.0", "values": 1, "url": "…", "sha256": "…",
                    "key_id": "prod-1", "size": 210000, "min_app": "0.2.0" } ] } ] }
```

A version may carry `preview` (`{url, sha256}`), a picture or short video of
how it looks. The app fetches it, checks the checksum, and shows it in the
Catalog before anything is installed.

`values` is the version of the values the app gives its drawings; an app that
only knows an older one leaves that version out. The file is a `.tar.zst` or a
`.zip` holding the extension's directory contents (`extension.json` at its
root).

Publishing: an `hc-extensions` release fires `repository_dispatch(publish-extension)`
with `{id, name, version, url, sha256, size?, values?, description?, category?, min_app?}`;
the `publish-extension` workflow indexes, signs and commits it. Manual: **Actions →
"Publish UI extension to registry"**.

## Categories

Both indexes carry a `category` per entry, which the Catalog groups by. A plugin
release may send one (`category` in the dispatch payload, or the manual
input); blank keeps what the index has.
