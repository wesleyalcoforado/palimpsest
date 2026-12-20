# Palimpsest

A desktop app to compare image-cleanup filters on scanned or photographed pages. Open a folder
of images or a PDF, pick a page, stack filters (Sauvola, Otsu, adaptive threshold, illumination
correction, despeckle, the neural DocEnTr model, show-through removal between recto and verso),
compare before/after side by side or with a draggable divider, copy the recipe to other pages and
export images, one PDF or a ZIP. **Originals are never modified**: exports go to a folder you choose.

Open source (Apache-2.0), except the optional neural weights, which are non-commercial. Python + PySide6.

## Status

| Platform | State |
|---|---|
| macOS (Apple Silicon) | built and smoke-tested (see `docs/requirements.md`) |
| Windows | **unverified**: scripts exist (`packaging/build_windows.ps1`, `palimpsest.iss`) but were never run on Windows |
| Linux | runs from source, no packaging |

## Install a build

Builds are **unsigned** for now.

- **macOS**: unzip `Palimpsest-macos.zip`, move `Palimpsest.app` to Applications. The first launch is
  blocked ("cannot verify the developer"). Open *System Settings → Privacy & Security* and choose
  *Open Anyway*, or right-click the app → *Open*.
- **Windows**: SmartScreen shows "Windows protected your PC". Choose *More info → Run anyway*.

The app works without the neural filter, and torch is not part of it. If you want DocEnTr, open
*Help → Neural weights…*, read the licence, tick the acknowledgement and click download: the app fetches the
neural pack (torch and friends, ~640 MB on disk, ~176 MB download) and the weights (275 MB) for you, only then.
Both are checked against a sha256 before use. You can also import a weights file you already have, or unzip
`neural-pack-<platform>.zip` yourself into the pack folder (macOS: `~/Library/Application Support/Palimpsest/neural_pack`;
Windows: `%LOCALAPPDATA%\Palimpsest\neural_pack`).

## Weights licence and hosting

The DocEnTr weights are CC BY-NC 4.0 (Souibgui, Biswas et al., ICPR 2022,
<https://github.com/dali92002/DocEnTR>): non-commercial use only, with credit. The app credits the authors
in the weights dialog and in *About*. The project does not re-host the weights: the app downloads the file from the
link the DocEnTr authors publish themselves (Google Drive; H-DIBCO 2018, DocEnTr-Base, 8x8 patches). The app does not ask
the user for an address: it reads `weights.json` from this repository (branch `main`) to learn where to download from, so
the address can change without a new release. The weights' sha256 is pinned inside the app, so a wrong or tampered download
is rejected; the pack's sha256 comes from the same `weights.json` (the pack is built by the *Neural pack* workflow, which
prints the block to paste there). If the link ever stops working (Drive quotas), users can import the file by hand.

## Run from source

```bash
uv sync                      # Python 3.10
uv run python -m palimpsest  # optionally: ... path/to/folder-or-pdf
uv run pytest                # add -m slow for the real-checkpoint comparison (needs the checkpoints + torch)
uv sync --group neural       # torch etc., only if you want the neural filter from source
```

## Build

`packaging/build_macos.sh` (set `NEURAL_PACK=<dir>` to reuse a prepared pack folder) or
`packaging/build_windows.ps1`. Both produce the app, the neural pack zip and `SHA256SUMS.txt`.
`./Palimpsest --selftest` checks that the neural worker starts and finds the pack.

## Releases

CI (`.github/workflows/ci.yml`) runs the tests on macOS and Windows for every push to `main` and every pull request.
Pushing a tag `vX.Y.Z` (it must equal `version` in `pyproject.toml`) runs `.github/workflows/release.yml`: it tests,
builds both platforms and creates a **draft** release with the zips and a combined `SHA256SUMS.txt`; try the zips,
then publish it. A release contains only the app: the neural pack is built separately by
`.github/workflows/neural-pack.yml` (run by hand when torch changes) and published as its own release. The release workflow can also be run by hand (*Actions → Release → Run workflow*) to only build the artifacts.
The Windows build has never run on a real Windows machine, so expect the first run to need fixes.

## Microsoft Store package

`.github/workflows/msix.yml` (run by hand) builds `Palimpsest.msix` for Partner Center, which signs it. It takes
the three identity values Partner Center shows for the reserved app name (*Product identity*). Unlike the
GitHub zip, this package carries the neural pack inside it (the Store should not download executable code
after install), and it never checks GitHub for new versions: the Store updates it.

## Updates

On start-up (at most once every 24 h) the app asks GitHub for the latest **published** release and, if it is newer than the
running version, opens a small window with *Download* (opens the release page in your browser), *Not now* and *Skip this
version*. It never downloads or installs anything by itself, and nothing of yours is sent: it is an anonymous GET with only
the app name and version as User-Agent. *Help → Check for updates…* checks right away and always answers. To turn the
automatic check off: *Preferences → Notify about new versions on start-up*. Drafts do not count: the notice appears only
after you publish the release.

## Licences

Palimpsest's own code is distributed under the [Apache-2.0](LICENSE) licence: you may use, modify and redistribute it,
commercially too, as long as you keep the attribution (copyright notice, licence text, a note of your changes and the
[`NOTICE`](NOTICE) file). Two things are **not** Apache-2.0: the vendored DocEnTr model code and the DocEnTr weights are
CC BY-NC 4.0 (non-commercial, with credit; see below).

Palimpsest links PySide6 (Qt for Python) under the **LGPL**: it is bundled as dynamic libraries
and you may replace them. No GPL/AGPL components (PyQt6 and PyMuPDF are deliberately not used).
`src/palimpsest/core/neural/third_party/docentr/NOTICE.md` covers the vendored DocEnTr model code
(CC BY-NC 4.0).

## Interface

- **Language:** Portuguese (default) or English, from the language button in the library or *Preferences…*; the choice is saved.
- **Thumbnails:** drag the bar by its dotted handle to any side (left, right, top, bottom) or choose it in *Preferences…*; the arrow button collapses the bar in place, like the recipe panel.
- **Rotate / mirror:** `]` and `[` rotate 90°, `H` and `V` mirror; the transform is per page and never touches the original.
- **Open:** a single button (image, PDF or folder); you can also drop a file or folder on the window. *File → Open recent* keeps the last 5, and the Open dialogs start in the folder of the last item you opened.
- **Shortcuts:** `+` `-` zoom, `0` fit, `1` actual size, `Cmd/Ctrl+D` divider, `Cmd/Ctrl+L` side by side, `Cmd/Ctrl+R` recipe panel, `Cmd/Ctrl+M` thumbnails, `?` opens the full list (*Help*).
- Icons: [Unicons](https://github.com/Iconscout/unicons) (Apache-2.0), see `src/palimpsest/ui/assets/icons/LICENSE-unicons.txt`.
