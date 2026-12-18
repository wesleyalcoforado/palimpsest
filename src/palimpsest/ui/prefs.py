"""User preferences (language, strip layout, collapsed recipe) in a small INI file."""
from pathlib import Path

from PySide6.QtCore import QSettings
from platformdirs import user_config_dir

_settings: "QSettings | None" = None


def use_file(path: Path) -> None:
    global _settings
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    _settings = QSettings(str(path), QSettings.IniFormat)


def _s() -> QSettings:
    if _settings is None:
        use_file(Path(user_config_dir("Palimpsest", appauthor=False)) / "preferences.ini")
    return _settings


def get(key: str, default: str = "") -> str:
    return str(_s().value(key, default))


def get_bool(key: str, default: bool = False) -> bool:
    v = _s().value(key, default)
    return v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")


def set(key: str, value) -> None:       # noqa: A001
    _s().setValue(key, value)
    _s().sync()
