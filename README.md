# Colección de recetas

A recipe book written in LaTeX. Each recipe is a normal `.tex` file in
`TeX_files/`, and the same source produces:

- a printable PDF book (`main.pdf`)
- a static website published to GitHub Pages

The PDF and website are build artifacts and are not committed. The GitHub
Actions workflow builds both on every push and pull request to validate them,
and publishes the site (including the PDF) when `main` is updated.

## Layout

```text
main.tex                     # book structure and included recipes
preamble.tex                 # packages, title, author
TeX_files/                   # one .tex file per recipe
web/
  layout.html                # shared page shell for every HTML page
  style.css                  # site styling
scripts/
  build.py                   # one command for PDF and/or website
  build_web.py               # LaTeX -> static website
.github/workflows/
  pages.yml                  # build on PRs, publish from main
```

`main.pdf`, `docs/`, and the LaTeX auxiliary files are generated and ignored.

## Building locally

Requirements: a LaTeX distribution (MiKTeX or TeX Live), Python 3.9+, and
[pandoc](https://pandoc.org/installing.html).

```powershell
python scripts/build.py             # build PDF and website
python scripts/build.py --web-only  # website only, reusing an existing main.pdf
python scripts/build.py --pdf-only  # PDF only
python scripts/build.py --serve     # build, then preview at http://127.0.0.1:8000
```

The website is written to `docs/`; open `docs/index.html` or use `--serve`.
Build the PDF before the website if you want the “Libro PDF” link to appear.

Install pandoc with `winget install --id JohnMacFarlane.Pandoc` on Windows,
`brew install pandoc` on macOS, or `sudo apt install pandoc` on Debian/Ubuntu.

## Adding a recipe

1. Create `TeX_files/my_recipe.tex`:

   ```latex
   % !TeX spellcheck = es_ES
   % web-lang: es
   % web-description: A short text for the index card and page metadata.
   % web-tags: salsa, picante, mexicana
   \chapter{Mi receta}

   \section*{Ingredientes}

   \begin{itemize}
     \item ...
   \end{itemize}

   \section*{Procedimiento}

   ...
   ```

2. Add it to `main.tex` in the desired order:

   ```latex
   \include{./TeX_files/my_recipe}
   ```

3. Run `python scripts/build.py`, then commit and push.

### Metadata

The recipe title normally comes from `\chapter{...}`. These optional comments
control the website:

| Comment | Purpose |
| --- | --- |
| `% web-lang: es` | HTML language; falls back to the `% !TeX spellcheck` value |
| `% web-title: ...` | Override the chapter title in the website only |
| `% web-description: ...` | Index-card text and `<meta name="description">` |
| `% web-tags: a, b, c` | Comma-separated tags shown on the index card |

Keep recipe bodies to standard LaTeX (`\chapter`, `\section*`, `itemize`,
`enumerate`, `tabular`, math in `$...$`). The web build uses pandoc, so custom
macros in a recipe body will not survive conversion.

### Validation

The web build refuses to run if:

- a file in `TeX_files/` is not included in `main.tex`
- an `\include` in `main.tex` points to a missing file
- a recipe does not contain exactly one `\chapter{...}`
- two recipes have the same title

This keeps the PDF and the website in sync. Language switches such as
`\selectlanguage{english}` are ignored by pandoc, so they only affect the PDF.

## Website output

`scripts/build_web.py` generates:

- `index.html` with recipe cards, descriptions, and tags
- one HTML page per recipe
- `404.html` and `sitemap.xml`
- `recetas.pdf`, copied from `main.pdf`

Set `SITE_URL` to override the default `https://jankayala.github.io/recetas`
used by the sitemap and the root-relative links on the 404 page. CI fills it
from `actions/configure-pages`.

## Publishing to GitHub Pages

1. Push the repository to GitHub.
2. Open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Push to `main` (or run the workflow manually from the **Actions** tab).

Pull requests run the same PDF and website build but do not deploy.

The site is published at `https://<user>.github.io/<repo>/`. The workflow
uploads `docs/` as a Pages artifact, so generated HTML is never committed.

> **`Resource not accessible by integration`?** The workflow cannot create
> the Pages site for you because `GITHUB_TOKEN` does not have admin
> permissions. Enable Pages once in **Settings → Pages**, then re-run the
> workflow.
