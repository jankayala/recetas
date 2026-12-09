# Colección de recetas

A small recipe book written in LaTeX. Each recipe is a normal `.tex` file in
`TeX_files/` and is used twice:

- `main.tex` compiles every recipe into a printable PDF book (`main.pdf`).
- `scripts/build_web.py` converts every recipe into its own HTML page and
  builds a static site in `docs/`.

A GitHub Actions workflow does both on every push to `main` and publishes the
site (with the PDF) to GitHub Pages.

## Layout

```text
main.tex                     # PDF book entry point
TeX_files/                   # one .tex file per recipe
  aprikosenaugen.tex
  salsa_macha.tex
web/
  template.html              # pandoc template for recipe pages
  index-template.html        # shell for the recipe index
  style.css                  # site styling
scripts/
  build_web.py               # LaTeX -> static website
.github/workflows/
  pages.yml                  # build PDF + site, deploy to GitHub Pages
```

`docs/` and the LaTeX auxiliary files are generated and git-ignored.

## Adding a recipe

1. Create a file in `TeX_files/`, for example `TeX_files/tortilla.tex`:

   ```latex
   % !TeX spellcheck = es_ES   % optional; sets <html lang="...">
   \chapter{Tortilla de patatas}

   \section*{Ingredientes}

   \begin{itemize}
     \item 4 patatas
     \item 6 huevos
     \item Aceite de oliva
     \item Sal
   \end{itemize}

   \section*{Procedimiento}

   Pelar y cortar las patatas. ...
   ```

2. Include it in `main.tex`, in the order in which it should appear:

   ```latex
   \include{./TeX_files/tortilla}
   ```

   The website index uses the same order.

3. Preview locally (see below), then commit and push.

Use standard LaTeX constructs (`\chapter`, `\section*`, `itemize`, `enumerate`,
`tabular`, math in `$...$`). The web build uses pandoc, so custom macros in the
recipe body will not survive the conversion.

## Building locally

Requirements: a LaTeX distribution (MiKTeX or TeX Live), Python 3, and
[pandoc](https://pandoc.org/installing.html).

Build the PDF:

```powershell
latexmk -pdf main.tex
```

Build the website:

```powershell
python scripts/build_web.py   # python3 on macOS/Linux
```

Then open `docs/index.html` in a browser. The script copies `main.pdf` to
`docs/recetas.pdf`, so build the PDF first if you want the download link to
appear.

Install pandoc with `winget install --id JohnMacFarlane.Pandoc` on Windows,
`brew install pandoc` on macOS, or `sudo apt install pandoc` on Debian/Ubuntu.

## Publishing to GitHub Pages

1. Push the repository to GitHub.
2. Open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Push to `main` (or run the workflow manually from the **Actions** tab).

The site is published at `https://<user>.github.io/<repo>/`. The workflow
uploads `docs/` as a Pages artifact, so the generated HTML is never committed.

> **`Resource not accessible by integration`?** The workflow cannot create
> the Pages site for you because `GITHUB_TOKEN` does not have admin
> permissions. Enable Pages once in **Settings → Pages** (step 2 above), then
> re-run the workflow. The workflow intentionally does not use
> `enablement: true` for this reason.
