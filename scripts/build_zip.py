"""Сборка установочного ZIP-архива плагина QGIS."""

from configparser import ConfigParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PLUGIN_DIR = Path(__file__).resolve().parents[1]
BUILD_DIR = PLUGIN_DIR / "dist"

INCLUDE = [
    "__init__.py",
    "clip_reproject.py",
    "clip_reproject_dialog.py",
    "clip_reproject_dialog_base.ui",
    "processor.py",
    "metadata.txt",
    "icon.png",
]

OPTIONAL = ["LICENSE", "README.md"]


def read_version() -> str:
    """Получить версию плагина из metadata.txt."""
    config = ConfigParser(interpolation=None)
    config.read(PLUGIN_DIR / "metadata.txt", encoding="utf-8")
    return config.get("general", "version")


def build():
    """Создать ZIP-архив для установки в QGIS."""
    BUILD_DIR.mkdir(exist_ok=True)
    version = read_version()
    zip_name = BUILD_DIR / f"clip_reproject-{version}.zip"

    for item in INCLUDE:
        if not (PLUGIN_DIR / item).is_file():
            raise FileNotFoundError(f"Отсутствует обязательный файл: {item}")

    with ZipFile(zip_name, "w", ZIP_DEFLATED) as archive:
        for item in INCLUDE + OPTIONAL:
            source = PLUGIN_DIR / item

            if source.is_file():
                archive.write(source, arcname=f"clip_reproject/{item}")

    print(f"ZIP собран: {zip_name.name} ({zip_name.stat().st_size / 1024:.1f} КБ)")


if __name__ == "__main__":
    build()
