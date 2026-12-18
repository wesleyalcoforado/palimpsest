# UI refresh — design (approved by the user, 2026-12-19)

Mockups: option "A · Darkroom" refined (`.superpowers/brainstorm/*/content/ui-options-a3.html`).

## Goals
- Darker, deeper UI: icons on actions (Unicons `uil`, Apache-2.0, same set as Marginalia), cards with shadow,
  clear primary buttons, status bar.
- Portuguese (pt-BR) by default, English optional; switch from a toolbar button; saved; window rebuilt live.
- Page thumbnails strip: vertical (left) or horizontal (bottom) at the user's choice, or hidden. Saved.
- Recipe panel collapsible to a 52 px strip. Saved.
- "Original"/"Resultado" captions must never hide the document: 100% outside the image, 50% over it,
  fading to 0% as the pointer approaches the caption.
- Rotate 90° cw/ccw and mirror horizontal/vertical (`flip-h-alt`, `flip-v-alt`), per page, applied to preview and export.

## Decisions (mine, accepted)
- Orientation is page geometry like the crop (not a recipe step): `Page.orient = (quarter_turns_cw, mirrored)`.
  Page id carries it, so every cache stays correct. Changing it drops that page's crop and pairings (their frame changes).
  "Apply recipe" copies filters only, never orientation.
- i18n is a small Python catalog (`ui/i18n.py`), not Qt .ts files: no extra toolchain, trivially testable.
  Core messages are translated in the UI by pattern. Tests run in English.
- Preferences in `QSettings` (INI file): language, strip layout, panel collapsed.
- One dark theme (Darkroom); no light theme in this pass.

## Out of scope
Light theme, per-page "apply orientation to all", translating the third-party licence texts beyond the app's own dialogs.
