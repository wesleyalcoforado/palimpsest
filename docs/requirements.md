# Requirements and manual checklist

## Numbers (macOS, Apple Silicon, measured in Spike B and on the Task 14 build)

| Item | Value |
|---|---|
| App bundle (no torch) | 274 MB on disk, 113 MB zipped |
| Neural pack | ~641 MB on disk, 176 MB zipped |
| Neural weights | 275 MB (DocEnTr, H-DIBCO 2018) |
| Cold start to a window | ~1.8 s |
| Neural, 4320×3240 page | MPS 10 s, worker ≈ 1.0 GB RAM; CPU 28 s, worker ≈ 2.0 GB RAM |

**Suggested minimum** (to confirm on other machines): 8 GB RAM, ~1.2 GB free disk for app + neural pack,
+275 MB for the weights. Algorithmic filters need no GPU and no neural pack. **Windows and Intel Macs are
unmeasured.**

## Manual checklist (run on each platform before publishing)

Use a copy of a folder of real images and record a checksum of every original first
(`shasum -a 256 *` / `Get-FileHash`).

- [ ] Open a folder; thumbnails appear, UI stays responsive
- [ ] Open a PDF
- [ ] Add Sauvola/illumination/despeckle: preview follows the sliders without lag
- [ ] Compare: side by side and divider, zoom/pan stay in sync
- [ ] Neural: Apply shows progress, Cancel stops it and the UI never freezes; threshold slider does not re-run it
- [ ] Neural pack missing: clear message, app keeps working
- [ ] Weights dialog: download button disabled until acknowledged; import works
- [ ] Pair a page with its verso (single sheet and spread); doubtful alignment shows the warning
- [ ] Apply recipe to selection and to all; unpaired pages are listed as skipped
- [ ] Export images, one PDF, one ZIP into a separate folder; choosing the originals' folder is refused
- [ ] Re-checksum the originals: **unchanged**
- [ ] `--selftest` prints `neural ok`

### Results

| Platform | Date | Result |
|---|---|---|
| macOS arm64 | 2026-12-18 | build OK; frozen `--selftest` OK with the pack and fails clearly without it; GUI launches offscreen and stays up. The interactive checklist above was **not** run by hand. |
| Windows | – | **unverified** |
