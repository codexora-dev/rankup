from pathlib import Path
from shutil import copy2

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ASSETS = (
    "app.css", "board.js", "common.js", "preview.js", "sports.js", "mark.svg",
    "booth-hero.webp", "PretendardVariable.woff2", "OFL-Pretendard.txt",
)


def export_pages(destination):
    destination = Path(destination)
    public_static = destination / "static"
    public_static.mkdir(parents=True, exist_ok=True)
    renderer = Environment(loader=FileSystemLoader(ROOT / "rankup" / "templates"),
                           autoescape=select_autoescape(("html",)), trim_blocks=True, lstrip_blocks=True)
    # Public branding is independent of the private operation files.
    page = renderer.get_template("index.html").render(
        mode="preview", section="",
        design={"festival": "학교 축제", "booth": "뭉탱이 월드", "date": "12월 24일"},
    )
    (destination / "index.html").write_text(page, encoding="utf-8")
    (destination / ".nojekyll").touch()
    for name in PUBLIC_ASSETS:
        copy2(ROOT / "rankup" / "static" / name, public_static / name)


if __name__ == "__main__":
    export_pages(ROOT / "docs")

