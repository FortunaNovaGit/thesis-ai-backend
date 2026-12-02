"""v0.14 synthetic preview of the designed header/footer (no WordPress).

Step 1 (python):  python qa/chrome_preview.py config OUT
Step 2 (php):     php plugin/thesis-ai-bridge/tests/chrome_smoke.php render OUT/cfg-X.json > OUT/chrome-X.json
Step 3 (python):  python qa/chrome_preview.py gallery OUT --plugin plugin/thesis-ai-bridge
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "qa"))

from app.models import ApplicationSpec  # noqa: E402
from app.site_chrome import plan_site_chrome, HEADER_STYLES, FOOTER_STYLES  # noqa: E402
from rich_preview import fortuna_home, FONTS, FA  # noqa: E402

HOME = "https://fortuna.test/"
NAV = [{"label": "Головна", "url": HOME, "current": True},
       {"label": "Магазин", "url": HOME + "shop/", "current": False},
       {"label": "Про нас", "url": HOME + "about/", "current": False},
       {"label": "Контакти", "url": HOME + "contacts/", "current": False}]
APP = ApplicationSpec(site_type="shop", site_title="Fortuna Nova", tagline="Авторські набори шоколадних цукерок ручної роботи.",
                      goals=["sell"], pages=[], features=[])


def config(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for direction in ("warm", "minimal"):
        page, layout, ds, _ = fortuna_home(True, direction)
        chrome = plan_site_chrome(APP, [page], ds, {"home": layout})
        (out / f"cfg-{direction}.json").write_text(json.dumps({"chrome": chrome, "nav": NAV, "home": HOME}, ensure_ascii=False))
        print(direction, chrome["header_style"], chrome["footer_style"])
    base = plan_site_chrome(APP, [fortuna_home(True, "warm")[0]], fortuna_home(True, "warm")[2], {})
    for style in HEADER_STYLES:
        (out / f"cfg-h-{style}.json").write_text(json.dumps({"chrome": {**base, "header_style": style}, "nav": NAV, "home": HOME}, ensure_ascii=False))
    for style in FOOTER_STYLES:
        (out / f"cfg-f-{style}.json").write_text(json.dumps({"chrome": {**base, "footer_style": style}, "nav": NAV, "home": HOME}, ensure_ascii=False))


def gallery(out: Path, plugin: Path) -> None:
    _, _, ds, _ = fortuna_home(True, "warm")
    css = (plugin / "assets" / "site-chrome.css").read_text()
    tokens = (f":root{{--tai-primary:{ds.primary};--tai-accent:{ds.accent};--tai-bg:{ds.background};--tai-surface:{ds.surface};"
              f"--tai-text:{ds.text};--tai-muted:{ds.muted};--tai-radius:{ds.radius}px;--tai-on-primary:#fff;"
              f"--tai-heading-font:'{ds.heading_font}',serif;--tai-body-font:'{ds.body_font}',sans-serif}}"
              "body{margin:0;background:var(--tai-bg)}.demo{padding:56px 0 64px;width:min(calc(100% - 48px),1200px);margin:auto;"
              "font:500 15px/1.4 var(--tai-body-font);color:var(--tai-muted);letter-spacing:.12em;text-transform:uppercase}"
              ".demo strong{display:block;margin-top:8px;font:500 clamp(30px,4vw,52px)/1.05 var(--tai-heading-font);"
              "letter-spacing:-.02em;text-transform:none;color:var(--tai-text)}.sep{height:10px;background:#d9cfc2}")
    parts = []
    for style in HEADER_STYLES:
        rendered = json.loads((out / f"chrome-h-{style}.json").read_text())
        parts.append(f"<div style='position:relative'>{rendered['header']}<div class='demo'>Шапка «{style}»"
                     f"<strong>Цукерки, які хочеться дарувати повільно</strong></div></div><div class='sep'></div>")
    for style in FOOTER_STYLES:
        rendered = json.loads((out / f"chrome-f-{style}.json").read_text())
        parts.append(f"<div class='demo'>Підвал «{style}»</div>{rendered['footer']}<div class='sep'></div>")
    html = ("<!doctype html><html lang=uk><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<link rel=stylesheet href='{FONTS}'><style>{tokens}</style><style>{css}</style>"
            "<style>body.tai-has-chrome .tai-chrome-header{position:relative}</style></head>"
            f"<body class='tai-has-chrome'>{''.join(parts)}</body></html>")
    (out / "chrome-gallery.html").write_text(html)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
            page.set_content(html, wait_until="networkidle")
            page.wait_for_timeout(300)
            sw = page.evaluate("document.documentElement.scrollWidth")
            page.screenshot(path=str(out / f"chrome-gallery-{width}.png"), full_page=True)
            if width == 390:
                # Open the first mobile menu to capture the sheet.
                page.locator("details.tai-h-mobile summary").first.click()
                page.wait_for_timeout(200)
                page.screenshot(path=str(out / "chrome-mobile-menu-390.png"), clip={"x": 0, "y": 0, "width": 390, "height": 520})
            print(width, "scrollWidth", sw)
            assert sw <= width + 2, f"horizontal overflow at {width}: {sw}"
            page.close()
        browser.close()
    print("PASS chrome gallery ->", out)


if __name__ == "__main__":
    mode, target = sys.argv[1], Path(sys.argv[2])
    plugin = Path(sys.argv[sys.argv.index("--plugin") + 1]) if "--plugin" in sys.argv else ROOT / "plugin" / "thesis-ai-bridge"
    config(target) if mode == "config" else gallery(target, plugin)
