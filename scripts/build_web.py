#!/usr/bin/env python3
"""Build the static website for the recipe book.

Every LaTeX file in ``recipes/`` is converted to its own HTML page with
pandoc.  The index page lists the recipes in the order in which they are
included in ``main.tex``.

Recipes are validated before anything is written:

* every recipe file must be included in ``main.tex``;
* every ``\\include`` in ``main.tex`` must point to an existing file;
* every recipe must contain exactly one ``\\chapter{...}``;
* recipe titles must be unique.

Optional metadata can be supplied in LaTeX comments::

    % web-lang: en
    % web-description: A short text for the index card and meta description.
    % web-tags: pasta, italian, beef
    % web-title: Override the chapter title (optional)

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
import xml.sax.saxutils
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = ROOT / "recipes"
WEB_DIR = ROOT / "web"
OUT_DIR = ROOT / "docs"
MAIN_TEX = ROOT / "main.tex"
LAYOUT = WEB_DIR / "layout.html"

SITE_NAME = "Colección de recetas"
SITE_DESCRIPTION = (
    "Un recetario escrito en LaTeX que se publica como libro PDF y como sitio web."
)
REPO_URL = "https://github.com/jankayala/recetas"
DEFAULT_SITE_URL = "https://jankayala.github.io/recetas"
SITE_URL = (os.environ.get("SITE_URL") or DEFAULT_SITE_URL).rstrip("/")
BASE_PATH = urlparse(SITE_URL).path or "/"
if not BASE_PATH.endswith("/"):
    BASE_PATH += "/"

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

CHAPTER_START_RE = re.compile(r"\\chapter\*?(?:\[[^\]]*\])?\{")
INCLUDE_RE = re.compile(r"\\(?:include|input)\{([^}]+)\}")
SPELLCHECK_RE = re.compile(r"%\s*!TeX\s+spellcheck\s*=\s*([A-Za-z]+)")
META_RE = re.compile(
    r"^\s*%\s*web-([a-z-]+)\s*:\s*(.*?)\s*$", re.IGNORECASE | re.MULTILINE
)
LANG_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*")

# Files referenced from recipes that should be copied next to the HTML pages.
ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".pdf"}


class BuildError(RuntimeError):
    """A problem that should stop the build with a readable message."""


@dataclass
class Recipe:
    path: Path
    title: str
    lang: str
    description: str = ""
    tags: tuple[str, ...] = ()

    @property
    def slug(self) -> str:
        return self.path.stem

    @property
    def output_name(self) -> str:
        return f"{self.slug}.html"

    @property
    def language_name(self) -> str:
        primary = self.lang.split("-")[0].lower()
        return LANGUAGES.get(primary, self.lang.upper())


def find_pandoc() -> str:
    for candidate in (os.environ.get("PANDOC"), shutil.which("pandoc")):
        if not candidate:
            continue
        if Path(candidate).is_file():
            return candidate
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise BuildError(
        "pandoc was not found.\n"
        "Install it from https://pandoc.org/installing.html and make sure it "
        "is on your PATH (or set the PANDOC environment variable)."
    )


def run_capture(cmd: list[str]) -> str:
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise BuildError(f"Could not run {cmd[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise BuildError(f"Command failed: {' '.join(cmd)}\n{detail}")
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    return result.stdout


def write_text(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def extract_chapter_titles(text: str) -> list[str]:
    """Extract chapter titles, allowing nested braces such as \\textbf{...}."""
    titles: list[str] = []

    for match in CHAPTER_START_RE.finditer(text):
        depth = 1
        index = match.end()
        while index < len(text) and depth:
            char = text[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            index += 1

        if depth:
            raise BuildError("unbalanced braces in a \\chapter{...} command")

        titles.append(text[match.end() : index - 1])

    return titles


def parse_metadata(text: str) -> dict[str, str]:
    return {
        match.group(1).lower(): match.group(2).strip()
        for match in META_RE.finditer(text)
    }


def load_recipe(path: Path) -> Recipe:
    text = path.read_text(encoding="utf-8")
    metadata = parse_metadata(text)

    titles = extract_chapter_titles(text)
    if len(titles) != 1:
        raise BuildError(
            f"{path.name}: expected exactly one \\chapter{{...}}, found {len(titles)}"
        )

    title = metadata.get("title") or titles[0].strip()
    if not title:
        raise BuildError(f"{path.name}: recipe title is empty")

    spellcheck = SPELLCHECK_RE.search(text)
    lang = (
        metadata.get("lang")
        or (spellcheck.group(1)[:2].lower() if spellcheck else DEFAULT_LANG)
    ).strip()
    if not LANG_RE.fullmatch(lang):
        raise BuildError(f"{path.name}: invalid web language '{lang}'")

    tags = tuple(
        tag.strip() for tag in metadata.get("tags", "").split(",") if tag.strip()
    )

    return Recipe(
        path=path,
        title=title,
        lang=lang,
        description=metadata.get("description", ""),
        tags=tags,
    )


def included_recipe_names() -> list[str]:
    """Return recipe names in main.tex order and validate the include list."""
    if not MAIN_TEX.exists():
        raise BuildError(f"book entry point not found: {MAIN_TEX}")

    text = MAIN_TEX.read_text(encoding="utf-8")
    ordered: list[str] = []

    for raw in INCLUDE_RE.findall(text):
        raw_path = raw.strip().replace("\\", "/")
        # main.tex also inputs preamble.tex; only files under recipes/ are recipes.
        if Path(raw_path).parts[0] != TEX_DIR.name:
            continue
        name = Path(raw_path).name
        if not name.endswith(".tex"):
            name += ".tex"
        if name not in ordered:
            ordered.append(name)

    all_names = sorted(path.name for path in TEX_DIR.glob("*.tex"))
    missing = [name for name in ordered if not (TEX_DIR / name).exists()]
    if missing:
        raise BuildError(
            "main.tex includes missing recipe file(s): " + ", ".join(missing)
        )

    orphans = [name for name in all_names if name not in ordered]
    if orphans:
        raise BuildError(
            "recipe file(s) not included in main.tex: "
            + ", ".join(orphans)
            + f"\nAdd \\include{{./{TEX_DIR.name}/<name>}} to main.tex."
        )

    if not ordered:
        raise BuildError(f"no recipes found in {TEX_DIR}")

    return ordered


def included_recipes() -> list[Recipe]:
    recipes = [load_recipe(TEX_DIR / name) for name in included_recipe_names()]

    seen: dict[str, str] = {}
    for recipe in recipes:
        key = recipe.title.casefold()
        if key in seen:
            raise BuildError(
                f"duplicate recipe title '{recipe.title}' in "
                f"{seen[key]} and {recipe.path.name}"
            )
        seen[key] = recipe.path.name

    return recipes


def render_page(
    layout: str,
    *,
    title: str,
    lang: str,
    description: str,
    body: str,
    root: str = "",
    main_class: str = "",
    footer: bool = True,
    pdf_available: bool = False,
) -> str:
    pdf_link = (
        f'<a href="{root}{PDF_NAME}">Libro PDF</a>' if pdf_available else ""
    )
    main_class_attr = f' class="{main_class}"' if main_class else ""

    if footer:
        footer_html = (
            '    <footer class="site-footer">\n'
            f'      <a href="{root}index.html">← Todas las recetas</a>\n'
            "    </footer>"
        )
    else:
        footer_html = ""

    replacements = {
        "{{LANG}}": lang,
        "{{TITLE}}": html.escape(title),
        "{{DESCRIPTION}}": html.escape(description, quote=True),
        "{{SITE_NAME}}": SITE_NAME,
        "{{REPO_URL}}": REPO_URL,
        "{{ROOT}}": root,
        "{{PDF_LINK}}": pdf_link,
        "{{MAIN_CLASS}}": main_class_attr,
        "{{FOOTER}}": footer_html,
    }
    for placeholder, value in replacements.items():
        layout = layout.replace(placeholder, value)

    # Replace the body last so placeholders inside recipe text are not expanded.
    return layout.replace("{{BODY}}", body)


def build_recipe_page(
    pandoc: str, recipe: Recipe, layout: str, pdf_available: bool
) -> None:
    body = run_capture(
        [
            pandoc,
            str(recipe.path),
            "--from",
            "latex",
            "--to",
            "html5",
            "--mathjax",
            "--wrap=none",
        ]
    )

    page = render_page(
        layout,
        title=f"{recipe.title} · {SITE_NAME}",
        lang=recipe.lang,
        description=recipe.description or f"{recipe.title} — receta.",
        body=body,
        pdf_available=pdf_available,
    )
    write_text(OUT_DIR / recipe.output_name, page)


def build_index_body(recipes: list[Recipe], pdf_available: bool) -> str:
    cards: list[str] = []

    for recipe in recipes:
        card = [
            '        <li class="recipe-card">',
            f'          <a href="{html.escape(recipe.output_name)}">',
            f'            <span class="recipe-lang">{html.escape(recipe.language_name)}</span>',
            f"            <h2>{html.escape(recipe.title)}</h2>",
        ]
        if recipe.description:
            card.append(
                f'            <p class="recipe-description">{html.escape(recipe.description)}</p>'
            )
        if recipe.tags:
            tags = "".join(f"<span>{html.escape(tag)}</span>" for tag in recipe.tags)
            card.append(f'            <span class="recipe-tags">{tags}</span>')
        card.extend(
            [
                '            <span class="recipe-more">Ver receta →</span>',
                "          </a>",
                "        </li>",
            ]
        )
        cards.append("\n".join(card))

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
        f'        <p class="tagline">{SITE_DESCRIPTION}</p>\n'
        '        <p class="actions">\n'
        + "\n".join(actions)
        + "\n        </p>\n"
        "      </section>\n\n"
        f'      <p class="recipe-count">{count} {count_label}</p>\n'
        '      <ul class="recipe-grid">\n'
        + "\n".join(cards)
        + "\n      </ul>"
    )


def build_index(recipes: list[Recipe], layout: str, pdf_available: bool) -> None:
    page = render_page(
        layout,
        title=f"{SITE_NAME} · Recetas",
        lang="es",
        description=SITE_DESCRIPTION,
        body=build_index_body(recipes, pdf_available),
        main_class="home",
        footer=False,
        pdf_available=pdf_available,
    )
    write_text(OUT_DIR / "index.html", page)


def build_404(layout: str, pdf_available: bool) -> None:
    body = (
        '      <section class="hero">\n'
        '        <p class="eyebrow">404</p>\n'
        "        <h1>Página no encontrada</h1>\n"
        '        <p class="tagline">La receta que buscas no existe o se ha movido.</p>\n'
        '        <p class="actions">\n'
        f'          <a class="button" href="{BASE_PATH}index.html">Volver al recetario</a>\n'
        "        </p>\n"
        "      </section>"
    )
    page = render_page(
        layout,
        title=f"Página no encontrada · {SITE_NAME}",
        lang="es",
        description="La página solicitada no existe.",
        body=body,
        root=BASE_PATH,
        main_class="home",
        footer=False,
        pdf_available=pdf_available,
    )
    write_text(OUT_DIR / "404.html", page)


def build_sitemap(recipes: list[Recipe]) -> None:
    urls = [f"{SITE_URL}/"] + [
        f"{SITE_URL}/{recipe.output_name}" for recipe in recipes
    ]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    lines.extend(
        f"  <url><loc>{xml.sax.saxutils.escape(url)}</loc></url>" for url in urls
    )
    lines.append("</urlset>")
    write_text(OUT_DIR / "sitemap.xml", "\n".join(lines) + "\n")


def copy_assets() -> None:
    """Copy images/PDFs referenced by recipes, preserving subdirectories."""
    for path in TEX_DIR.rglob("*"):
        if path.is_file() and path.suffix.lower() in ASSET_SUFFIXES:
            destination = OUT_DIR / path.relative_to(TEX_DIR)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)


def build_site() -> int:
    pandoc = find_pandoc()

    if not TEX_DIR.exists():
        raise BuildError(f"recipe directory not found: {TEX_DIR}")

    recipes = included_recipes()
    layout = LAYOUT.read_text(encoding="utf-8")

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    shutil.copy2(WEB_DIR / "style.css", OUT_DIR / "style.css")
    write_text(OUT_DIR / ".nojekyll", "")
    copy_assets()

    pdf_source = ROOT / "main.pdf"
    pdf_available = pdf_source.exists()
    if pdf_available:
        shutil.copy2(pdf_source, OUT_DIR / PDF_NAME)
    else:
        print(
            "warning: main.pdf not found; building the site without the PDF link",
            file=sys.stderr,
        )

    for recipe in recipes:
        build_recipe_page(pandoc, recipe, layout, pdf_available)

    build_index(recipes, layout, pdf_available)
    build_404(layout, pdf_available)
    build_sitemap(recipes)

    pdf_note = f", plus {PDF_NAME}" if pdf_available else ""
    print(f"Built {len(recipes)} recipe page(s) into {OUT_DIR}{pdf_note}.")
    return len(recipes)


def main() -> None:
    try:
        build_site()
    except BuildError as exc:
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
