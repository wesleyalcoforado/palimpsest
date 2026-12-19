import ast
import re
from pathlib import Path

import pytest

from palimpsest.ui import i18n, param_specs as ps, pair_dialog
from palimpsest.ui.i18n_pt import ERRORS, PT

UI = Path(i18n.__file__).parent


def _tr_literals():
    out = {}
    for f in UI.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                out.setdefault(node.args[0].value, f.name)
    return out


def test_every_tr_literal_has_a_portuguese_translation():
    missing = {s: f for s, f in _tr_literals().items() if s not in PT}
    assert not missing, missing


def test_data_driven_labels_are_translated_too():
    wanted = set(ps.KIND_LABELS.values()) | {g for g, _ in ps.GROUPS} | {l for l, _ in pair_dialog.SIDES}
    from palimpsest.ui.licenses_dialog import USES
    wanted |= set(USES.values())
    wanted |= {spec.label for specs in ps.SPECS.values() for spec in specs}
    assert not [w for w in wanted if w not in PT], [w for w in wanted if w not in PT]


def test_translations_keep_their_placeholders():
    for en, pt in PT.items():
        assert sorted(re.findall(r"\{[a-z_]+(?::[^}]*)?\}", en)) == sorted(re.findall(r"\{[a-z_]+(?::[^}]*)?\}", pt)), en


def test_no_entry_is_left_untranslated_by_accident():
    same = [k for k, v in PT.items() if k == v and k not in {"Sauvola", "Otsu", "PDF", "100%", "Original", "Palimpsest", "auto", "DocEnTr (neural)", "Neural", "OK"}]
    assert not same, same


@pytest.mark.parametrize("english", [
    "no images in /a/b", "x.pdf has no pages", "cannot read x.pdf: boom", "cannot render p1: boom",
    "unsupported source: /a", "9000x9000 exceeds 300000000 pixels",
    "weights for 2018 are not downloaded; download or import them first",
    "p1.png: apply the neural filter before exporting",
    "workspace /w overlaps the folder of the originals (/o); choose another folder",
    "the neural pack for this system is not available for download yet",
    "the neural pack is not downloaded; open the neural weights dialog to download it",
    "neural pack: unsafe path in the archive", "neural pack: sha256 does not match",
    "cannot fetch the download list; check your connection or import the file",
    "best-model_8_2018base_256_8.pt is not available for download yet; import the file instead",
    "licence must be acknowledged before downloading weights",
    "/x.pt is not the expected best-model.pt", "best-model.pt: sha256 does not match",
    "neural worker exited unexpectedly", "neural worker exited with code 3",
    "ImportError: No module named 'torch'. The neural pack is missing or incomplete (looked in /p)",
])
def test_core_messages_have_a_portuguese_form_with_their_details(english):
    i18n.set_language("pt")
    try:
        out = i18n.tr_error(english)
    finally:
        i18n.set_language("en")
    assert out != english
    for token in re.findall(r"/[\w./-]+|\d{3,}|p1\.png|x\.pdf|best-model\.pt|2018", english):
        assert token in out, (token, out)
