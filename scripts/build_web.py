#!/usr/bin/env python3
"""Build the static website for the recipe book.

Every LaTeX file in ``TeX_files/`` is converted to its own HTML page with
pandoc.  The index page lists the recipes in the order in which they are
included in ``main.tex`` (any extra files are appended alphabetically).

The generated site is written to ``docs/``.  It is deliberately treated as a
build artifact: the GitHub Actions workflow rebuilds it on every push.

Usage:
    python scripts/build_web.py
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = ROOT / "TeX_files"
WEB_DIR = ROOT / "web"
OUT_DIR = ROOT / "docs"
MAIN_TEX = ROOT / "main.tex"

SITE_NAME = "Colección de recetas"
REPO_URL = "https://github.com/jankayala/recetas"
PDF_NAME = "recetas.pdf"
DEFAULT_LANG = "es"

LANGUAGES = {
    "de": "Deutsch",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "it": "Italiano",
    "pt": "Português",
}

CHAPTER_RE = re.compile(r"\\chapter\*?(?:\[[^\]]*\])?\{([^{}]*)\}")
SPELLCHECK_RE = re.compile(r"%\s*!TeX\s+spellcheck\s*=\s*([A-Za-z]+)")
INCLUDE_RE = re.compile(r"\\(?:include|input)\{([^}]+)\}")

# Files that are referenced from recipes and should be copied next to the HTML.
ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".pdf"}


@dataclass
class Recipe:
    path: Path
    title: str
    lang: str

    @property
    def slug(self) -> str:
        return self.path.stem

    @property
    def output_name(self) -> str:
        return f"{self.slug}.html"


def find_pandoc() -> str:
    for candidate in (os.environ.get("PANDOC"), shutil.which("pandoc")):
        if candidate:
            return candidate
    sys.exit(
        "pandoc was not found.\n"
        "Install it from https://pandoc.org/installing.html and make sure it "
        "is on your PATH (or set the PANDOC environment variable)."
    )


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd)
    if result.returncode != 0:
        sys.exit(f"Command failed: {' '.join(cmd)}")


def load_recipe(path: Path) -> Recipe:
    text = path.read_text(encoding="utf-8")

    title_match = CHAPTER_RE.search(text)
    title = title_match.group(1).strip() if title_match else path.stem.replace("_", " ").title()

    lang_match = SPELLCHECK_RE.search(text)
    lang = lang_match.group(1)[:2].lower() if lang_match else DEFAULT_LANG

    return Recipe(path=path, title=title, lang=lang)


def included_recipes() -> list[Recipe]:
    """Return recipes in book order, then any files not included in main.tex."""
    ordered: list[str] = []

    if MAIN_TEX.exists():
        text = MAIN_TEX.read_text(encoding="utf-8")
        for raw in INCLUDE_RE.findall(text):
            name = Path(raw.strip().replace("\\", "/")).name
            if not name.endswith(".tex"):
                name += ".tex"
            if (TEX_DIR / name).exists() and name not in ordered:
                ordered.append(name)

    all_names = sorted(path.name for path in TEX_DIR.glob("*.tex"))
    ordered.extend(name for name in all_names if name not in ordered)

    return [load_recipe(TEX_DIR / name) for name in ordered]


def convert_recipe(pandoc: str, recipe: Recipe, pdf_available: bool) -> None:
    cmd = [
        pandoc,
        str(recipe.path),
        "--from",
        "latex",
        "--to",
        "html5",
        "--standalone",
        "--template",
        str(WEB_DIR / "template.html"),
        "--css",
        "style.css",
        "--mathjax",
        "--metadata",
        f"title={recipe.title}",
        "--metadata",
        f"lang={recipe.lang}",
        "--metadata",
        f"repo={REPO_URL}",
        "--output",
        str(OUT_DIR / recipe.output_name),
    ]
    if pdf_available:
        cmd += ["--metadata", f"pdf={PDF_NAME}"]

    run(cmd)


def build_index_body(recipes: list[Recipe], pdf_available: bool) -> str:
    cards = []
    for recipe in recipes:
        lang_name = LANGUAGES.get(recipe.lang, recipe.lang.upper())
        cards.append(
            '        <li class="recipe-card">\n'
            f'          <a href="{html.escape(recipe.output_name)}">\n'
            f'            <span class="recipe-lang">{html.escape(lang_name)}</span>\n'
            f'            <h2>{html.escape(recipe.title)}</h2>\n'
            '            <span class="recipe-more">Ver receta →</span>\n'
            "          </a>\n"
            "        </li>"
        )

    actions = []
    if pdf_available:
        actions.append(
            f'          <a class="button" href="{PDF_NAME}">Descargar el libro (PDF)</a>'
        )
    actions.append(
        f'          <a class="button secondary" href="{REPO_URL}">Ver el código</a>'
    )

    count = len(recipes)
    count_label = "receta" if count == 1 else "recetas"

    return (
        '      <section class="hero">\n'
        '        <p class="eyebrow">Recetario</p>\n'
        f"        <h1>{SITE_NAME}</h1>\n"
        '        <p class="tagline">Un recetario escrito en LaTeX que se publica '
        "como libro PDF y como sitio web.</p>\n"
        '        <p class="actions">\n'
        + "\n".join(actions)
        + "\n        </p>\n"
        "      </section>\n\n"
        f'      <p class="recipe-count">{count} {count_label}</p>\n'
        '      <ul class="recipe-grid">\n'
        + "\n".join(cards)
        + "\n      </ul>"
    )


def build_index(recipes: list[Recipe], pdf_available: bool) -> None:
    body = build_index_body(recipes, pdf_available)
    template = (WEB_DIR / "index-template.html").read_text(encoding="utf-8")

    pdf_link = f'<a href="{PDF_NAME}">Libro PDF</a>' if pdf_available else ""
    document = (
        template.replace("{{SITE_NAME}}", SITE_NAME)
        .replace("{{REPO_URL}}", REPO_URL)
        .replace("{{PDF_LINK}}", pdf_link)
        .replace("{{BODY}}", body)
    )

    (OUT_DIR / "index.html").write_text(document, encoding="utf-8")


def copy_assets() -> None:
    """Copy images/PDFs referenced by recipes, preserving subdirectories."""
    for path in TEX_DIR.rglob("*"):
        if path.is_file() and path.suffix.lower() in ASSET_SUFFIXES:
            destination = OUT_DIR / path.relative_to(TEX_DIR)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)


def main() -> None:
    pandoc = find_pandoc()

    if not TEX_DIR.exists():
        sys.exit(f"Recipe directory not found: {TEX_DIR}")

    recipes = included_recipes()
    if not recipes:
        sys.exit(f"No .tex recipes found in {TEX_DIR}")

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    shutil.copy2(WEB_DIR / "style.css", OUT_DIR / "style.css")
    (OUT_DIR / ".nojekyll").write_text("", encoding="utf-8")
    copy_assets()

    pdf_source = ROOT / "main.pdf"
    pdf_available = pdf_source.exists()
    if pdf_available:
        shutil.copy2(pdf_source, OUT_DIR / PDF_NAME)

    for recipe in recipes:
        convert_recipe(pandoc, recipe, pdf_available)

    build_index(recipes, pdf_available)

    pdf_note = f", plus {PDF_NAME}" if pdf_available else ""
    print(f"Built {len(recipes)} recipe page(s) into {OUT_DIR}{pdf_note}.")


if __name__ == "__main__":
    main()
