"""Texts that must travel with the neural weights: licence, credit, citation."""

CITATION = (
    "Souibgui, M. A., Biswas, S., Jemni, S. K., Kessentini, Y., Fornés, A., Lladós, J., Pal, U. "
    "DocEnTr: An end-to-end document image enhancement transformer. "
    "2022 26th International Conference on Pattern Recognition (ICPR), 2022.")

LICENCE_TEXT = (
    "The neural filter uses DocEnTr model weights, created by Mohamed Ali Souibgui and "
    "Sanket Biswas and co-authors (github.com/dali92002/DocEnTR).\n\n"
    "The weights are released under the Creative Commons Attribution-NonCommercial 4.0 "
    "International licence (CC BY-NC 4.0): you may use and share them for non-commercial "
    "purposes only, and you must give credit. Palimpsest's own code is Apache-2.0, but these weights are not. "
    "Do not use these weights, or results that depend on them, commercially.\n\n"
    "Licence: https://creativecommons.org/licenses/by-nc/4.0/\n\n"
    "If you publish results made with them, please cite:\n" + CITATION)

ABOUT_TEXT = (
    "Palimpsest — compare image-cleanup filters on scanned and photographed pages.\n\n"
    "Neural filter: DocEnTr (Souibgui, Biswas et al., ICPR 2022). Weights licensed "
    "CC BY-NC 4.0, non-commercial use only; downloaded separately after you acknowledge "
    "the licence.\n\n"
    "Built with PySide6 (Qt for Python), used under the LGPL: you may replace the Qt "
    "libraries shipped with this application. Also OpenCV, scikit-image, SciPy, NumPy, "
    "Pillow and pypdfium2. Icons: Unicons (Iconscout), Apache-2.0 licence.\n\n" + CITATION)


LICENCE_TEXT_PT = (
    "O filtro neural usa os pesos do modelo DocEnTr, criado por Mohamed Ali Souibgui, Sanket Biswas e "
    "coautores (github.com/dali92002/DocEnTR).\n\n"
    "Os pesos são distribuídos sob a licença Creative Commons Atribuição-NãoComercial 4.0 Internacional "
    "(CC BY-NC 4.0): você pode usá-los e compartilhá-los apenas para fins não comerciais, dando o crédito. "
    "O código do Palimpsest é Apache 2.0, mas estes pesos não são. Não use estes pesos, nem resultados que dependam deles, "
    "comercialmente.\n\n"
    "Licença: https://creativecommons.org/licenses/by-nc/4.0/deed.pt-br\n\n"
    "Se publicar resultados feitos com eles, cite:\n" + CITATION)

ABOUT_TEXT_PT = (
    "Palimpsest — compare filtros de limpeza de imagem em páginas escaneadas e fotografadas.\n\n"
    "Filtro neural: DocEnTr (Souibgui, Biswas et al., ICPR 2022). Pesos sob licença CC BY-NC 4.0, "
    "apenas uso não comercial; baixados à parte depois que você reconhece a licença.\n\n"
    "Feito com PySide6 (Qt for Python), usado sob a LGPL: você pode substituir as bibliotecas Qt que "
    "acompanham este aplicativo. Também OpenCV, scikit-image, SciPy, NumPy, Pillow e pypdfium2. "
    "Ícones: Unicons (Iconscout), licença Apache 2.0.\n\n" + CITATION)


# Third-party software shipped with or used by the app: (name, licence, address).
# What each one does is described (translated) in licenses_dialog.
COMPONENTS = (
    ("PySide6 (Qt for Python)", "LGPL-3.0", "https://doc.qt.io/qtforpython-6/"),
    ("OpenCV (opencv-python)", "Apache-2.0", "https://opencv.org/"),
    ("scikit-image", "BSD-3-Clause", "https://scikit-image.org/"),
    ("SciPy", "BSD-3-Clause", "https://scipy.org/"),
    ("NumPy", "BSD-3-Clause", "https://numpy.org/"),
    ("Pillow", "MIT-CMU", "https://python-pillow.org/"),
    ("pypdfium2 / PDFium", "Apache-2.0 / BSD-3-Clause", "https://github.com/pypdfium2-team/pypdfium2"),
    ("platformdirs", "MIT", "https://github.com/tox-dev/platformdirs"),
    ("Unicons (Iconscout)", "Apache-2.0", "https://github.com/Iconscout/unicons"),
    ("DocEnTr (model code and weights)", "CC BY-NC 4.0", "https://github.com/dali92002/DocEnTR"),
    ("PyTorch, einops, vit-pytorch (neural pack)", "BSD-3-Clause / MIT / MIT", "https://pytorch.org/"),
)


def licence_text() -> str:
    from .i18n import language
    return LICENCE_TEXT_PT if language() == "pt" else LICENCE_TEXT


def about_text() -> str:
    from .i18n import language
    return ABOUT_TEXT_PT if language() == "pt" else ABOUT_TEXT
