#!/usr/bin/env python3
"""Build the PDF book and/or the static website.

Examples:
    python scripts/build.py             # PDF + website
    python scripts/build.py --web-only  # website only (uses an existing main.pdf)
    python scripts/build.py --serve     # build everything, then serve docs/
"""

from __future__ import annotations

import argparse
import functools
import http.server
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "main.pdf"
DOCS = ROOT / "docs"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_web import BuildError, build_site  # noqa: E402


def build_pdf() -> None:
    latexmk = shutil.which("latexmk")
    if not latexmk:
        raise BuildError("latexmk was not found. Install MiKTeX or TeX Live.")

    started = time.time()
    print("Building main.pdf ...")

    result = subprocess.run(
        [
            latexmk,
            "-pdf",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            "main.tex",
        ],
        cwd=ROOT,
    )
    pdf_is_fresh = PDF.exists() and PDF.stat().st_mtime >= started - 1
    if result.returncode != 0:
        if pdf_is_fresh:
            print(
                "warning: latexmk returned a non-zero status, but main.pdf was "
                "rebuilt. This often happens because of a MiKTeX update notice; "
                "continuing.",
                file=sys.stderr,
            )
        else:
            raise BuildError("LaTeX compilation failed; see the output above.")

    if not PDF.exists():
        raise BuildError("LaTeX finished but main.pdf was not created.")

    print(f"PDF ready: {PDF}")


def serve(port: int) -> None:
    if not DOCS.exists():
        raise BuildError("docs/ does not exist; build the website first.")

    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(DOCS)
    )
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"Serving {DOCS} at http://127.0.0.1:{port}/ (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the recipe book PDF and website."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--pdf-only", action="store_true", help="build only the PDF book"
    )
    mode.add_argument(
        "--web-only", action="store_true", help="build only the website"
    )
    parser.add_argument(
        "--serve", action="store_true", help="serve docs/ after building"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="port for --serve (default: 8000)"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        if args.pdf_only and args.serve:
            raise BuildError("--serve requires the website; drop --pdf-only.")

        if not args.web_only:
            build_pdf()
        if not args.pdf_only:
            build_site()
        if args.serve:
            serve(args.port)
    except BuildError as exc:
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
