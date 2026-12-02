"""Offline visual preview of a compiled Fortuna Nova Home (no WordPress, no API).

Emulates the Elementor V3 DOM *and* the per-element CSS Elementor generates
from widget settings (colors, font sizes, font families, padding, widths), so
the screenshot is close to what the real page shows with the Bridge CSS.
It is still synthetic evidence, NOT a live EasyWP/Elementor screenshot.

Usage (inside the QA container, from the backend root):
    python qa/rich_preview.py qa/rich-evidence [--plugin ../src-bridge/thesis-ai-bridge]
"""
from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.component_library import compile_elementor_page  # noqa: E402
from app.models import (DesignSystem, PageExperienceSpec, PageLayoutSpec,  # noqa: E402
                        SectionContentSpec, SectionLayoutSpec, SeoSpec)

FONTS = "https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,500;1,600&family=Manrope:wght@400;500;600;700&family=Unbounded:wght@400;500;600;700&family=Jost:ital,wght@0,400;0,500;0,600;0,700;1,500&display=swap"

FA = "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css"
ART = '''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1400"><defs><radialGradient id="g" cx=".35" cy=".3" r=".9"><stop stop-color="#a1704a"/><stop offset=".55" stop-color="#4a2c1e"/><stop offset="1" stop-color="#1c110c"/></radialGradient></defs><rect width="1200" height="1400" fill="url(#g)"/><g fill="#d9b27c" opacity=".85"><circle cx="420" cy="620" r="150"/><circle cx="760" cy="760" r="120"/><circle cx="560" cy="930" r="135"/></g><g fill="#3a2117"><circle cx="420" cy="620" r="118"/><circle cx="760" cy="760" r="92"/><circle cx="560" cy="930" r="104"/></g></svg>'''
IMAGE = "data:image/svg+xml;charset=utf-8," + quote(ART)
IMAGES_BY_URL: dict[str, str] = {}


def concept_art(seed: int, w: int, h: int) -> str:
    """Offline stand-in for a generated still life (no paid API in QA):
    shaded truffle spheres, bokeh and vignette, varied per slot."""
    import random
    rnd = random.Random(seed)
    tones = [("#6b4029", "#2a160e", "#d7a86e"), ("#8a5a3a", "#3a2216", "#f0c890"),
             ("#4d3226", "#160c08", "#c99a62"), ("#a2754c", "#4a2c1e", "#f5dcae")][seed % 4]
    spheres = []
    for i in range(rnd.randint(3, 6)):
        r = rnd.randint(int(h * .09), int(h * .17))
        cx, cy = rnd.randint(int(w * .18), int(w * .85)), rnd.randint(int(h * .5), int(h * .82))
        spheres.append(f'<ellipse cx="{cx}" cy="{cy + r * .92:.0f}" rx="{r * 1.05:.0f}" ry="{r * .22:.0f}" fill="#000" opacity=".35" filter="url(#b2)"/>'
                       f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#s{i % 2})"/>'
                       f'<path d="M{cx - r * .55:.0f} {cy - r * .35:.0f} q{r * .55:.0f} -{r * .35:.0f} {r * 1.1:.0f} 0" stroke="{tones[2]}" stroke-width="{max(2, r // 14)}" fill="none" opacity=".75"/>')
    bokeh = "".join(f'<circle cx="{rnd.randint(0, w)}" cy="{rnd.randint(0, int(h * .45))}" r="{rnd.randint(18, 70)}" fill="{tones[2]}" opacity="{rnd.uniform(.08, .3):.2f}"/>' for _ in range(14))
    return ("data:image/svg+xml;charset=utf-8," + quote(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<defs><radialGradient id="bg" cx="{rnd.uniform(.25, .75):.2f}" cy=".25" r="1"><stop stop-color="{tones[0]}"/><stop offset="1" stop-color="{tones[1]}"/></radialGradient>'
        f'<radialGradient id="s0" cx=".35" cy=".3" r=".75"><stop stop-color="#8b5a3c"/><stop offset=".55" stop-color="#3b2116"/><stop offset="1" stop-color="#120905"/></radialGradient>'
        f'<radialGradient id="s1" cx=".35" cy=".3" r=".75"><stop stop-color="#f3e2c4"/><stop offset=".6" stop-color="#b98d5e"/><stop offset="1" stop-color="#5a3a24"/></radialGradient>'
        f'<radialGradient id="v" cx=".5" cy=".5" r=".75"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".55"/></radialGradient>'
        f'<filter id="b"><feGaussianBlur stdDeviation="14"/></filter><filter id="b2"><feGaussianBlur stdDeviation="9"/></filter></defs>'
        f'<rect width="{w}" height="{h}" fill="url(#bg)"/><g filter="url(#b)">{bokeh}</g>'
        f'<rect y="{h * .62:.0f}" width="{w}" height="{h * .38:.0f}" fill="#000" opacity=".18"/>{"".join(spheres)}'
        f'<rect width="{w}" height="{h}" fill="url(#v)"/></svg>'))


def fortuna_home(with_media: bool, direction: str = "warm") -> tuple[PageExperienceSpec, PageLayoutSpec, DesignSystem, list[dict]]:
    S = SectionContentSpec
    sections = [
        S(section_type="hero", eyebrow="Шоколадна майстерня · Львів",
          heading="Цукерки, які хочеться дарувати повільно",
          body="Fortuna Nova збирає авторські набори шоколадних цукерок ручної роботи — для подарунка, свята або тихого вечора з кавою.",
          items=["Ручна робота — кожна цукерка формується та декорується вручну",
                 "Подарункові набори — 16 і 24 цукерки в коробці",
                 "Замовлення онлайн — оберіть набір у каталозі"],
          cta_label="Обрати цукерки", cta_url="/shop/", style_variant="default"),
        S(section_type="statement", component_key="statement", eyebrow="Наша ідея",
          heading="Шоколад — це привід зупинитися на хвилину",
          body="Ми робимо невеликі партії, щоб кожен набір виглядав як особистий жест, а не як коробка з полиці супермаркету.",
          style_variant="soft"),
        S(section_type="benefits", eyebrow="Чому Fortuna Nova",
          heading="Що відрізняє наш набір від звичайної коробки",
          body="Три речі, на які варто звернути увагу, коли обираєте подарунок.",
          items=["Невеликі партії — цукерки готуються під замовлення, а не лежать місяцями на складі",
                 "Подарункова подача — коробка, яку не соромно вручити без додаткової упаковки",
                 "Чесний склад — точний перелік інгредієнтів вказаний на сторінці кожного набору"],
          style_variant="default"),
        S(section_type="products", eyebrow="Колекції", heading="Два формати для різних приводів",
          body="Невеликий набір для знайомства або більший — для свята та компанії.",
          cta_label="Перейти до магазину", cta_url="/shop/", style_variant="soft"),
        S(section_type="process", eyebrow="Як замовити", heading="Від вибору до подарунка — три кроки",
          body="Оформлення займає кілька хвилин.",
          items=["Оберіть набір — порівняйте формати в каталозі",
                 "Залиште замовлення — вкажіть контакт для підтвердження",
                 "Отримайте коробку — ми узгодимо зручну доставку"],
          style_variant="default"),
        S(section_type="faq", eyebrow="Питання", heading="Перед замовленням часто запитують",
          body="Коротко про найважливіше.",
          items=["Чи можна обрати смаки? — Напишіть нам через форму, і ми підкажемо доступні варіанти",
                 "Де подивитися склад? — Склад та алергени вказані на сторінці кожного набору",
                 "Як довго зберігаються цукерки? — Термін зберігання зазначений на упаковці"],
          style_variant="soft"),
        S(section_type="cta", heading="Подаруйте смак, який запам'ятається",
          body="Оберіть свій набір у каталозі або напишіть нам — допоможемо з вибором.",
          cta_label="Обрати цукерки", cta_url="/shop/", style_variant="dark"),
    ]
    page = PageExperienceSpec(page_name="Головна", page_slug="home", page_goal="Продаж наборів",
                              sections=[s.section_type for s in sections], section_specs=sections,
                              seo=SeoSpec(slug="/", title="Fortuna Nova", meta_description="Набори цукерок", h1=sections[0].heading))
    L = SectionLayoutSpec
    layout = PageLayoutSpec(page_slug="home", sections=[
        L(section_index=0, composition="split", hero_scene="editorial" if with_media else "typographic",
          hero_height="tall", visual_treatment="media" if with_media else "typography", heading_emphasis="dramatic", motif="halo"),
        L(section_index=1, composition="centered", content_alignment="center", heading_emphasis="dramatic"),
        L(section_index=2, card_presentation="bento", card_columns=3, accent_detail="index"),
        L(section_index=3, card_presentation="grid", card_columns=2),
        L(section_index=4, card_presentation="timeline", card_columns=3) if "timeline" in L.model_fields["card_presentation"].annotation.__args__ else L(section_index=4, card_presentation="list"),
        L(section_index=5, composition="split"),
        L(section_index=6, composition="centered", content_alignment="center", motif="halo"),
    ])
    ds = DesignSystem(primary="#4A2C1E", accent="#B8864B", background="#FBF6EE", surface="#F2E7D8",
                      text="#22150F", muted="#6B5446", heading_font="Cormorant Garamond", body_font="Manrope",
                      radius=14, section_spacing=104)
    if direction == "minimal":
        # Same copy, different Creative Direction: graphic minimalism.
        ds = DesignSystem(primary="#1B1B1F", accent="#C2502E", background="#FFFFFF", surface="#F3F1EE",
                          text="#141416", muted="#5E5A57", heading_font="Unbounded", body_font="Jost",
                          radius=4, section_spacing=112)
        page.section_specs[-1] = page.section_specs[-1].model_copy(update={"style_variant": "accent"})
        layout = PageLayoutSpec(page_slug="home", sections=[
            L(section_index=0, composition="centered", hero_scene="editorial" if with_media else "typographic",
              hero_height="standard", visual_treatment="media" if with_media else "typography", heading_emphasis="balanced"),
            L(section_index=1, composition="centered", content_alignment="center", heading_emphasis="calm"),
            L(section_index=2, card_presentation="list"),
            L(section_index=3, card_presentation="grid", card_columns=2),
            L(section_index=4, card_presentation="timeline"),
            L(section_index=5, composition="split"),
            L(section_index=6, composition="centered", content_alignment="center"),
        ])
    media = [{"id": 55, "url": "https://wp.local/hero.webp", "preferred_home_hero": True, "alt": "Цукерки"}] if with_media else []
    return page, layout, ds, media


def _dim(v) -> str:
    if isinstance(v, dict) and "size" in v:
        return f"{v['size']}{v.get('unit', 'px')}"
    return ""


def _box(v) -> str:
    if not isinstance(v, dict):
        return ""
    u = v.get("unit", "px")
    return " ".join(f"{v.get(k, 0)}{u}" for k in ("top", "right", "bottom", "left"))


from app.visual_render import element_css, ELEMENTOR_BASE, render as _render  # noqa: E402


def render(node: dict, css: list[str], counter: list[int]) -> str:
    return _render(node, css, counter, IMAGES_BY_URL, IMAGE)



CHROME: dict[str, str] = {}


def build_html(elements: list[dict], css_files: list[Path], ds: DesignSystem) -> str:
    css: list[str] = []
    counter = [0]
    body = "".join(render(x, css, counter) for x in elements)
    site_vars = (f":root{{--tai-primary:{ds.primary};--tai-accent:{ds.accent};--tai-bg:{ds.background};"
                 f"--tai-surface:{ds.surface};--tai-text:{ds.text};--tai-muted:{ds.muted};--tai-radius:{ds.radius}px;"
                 f"--tai-on-primary:#FFFFFF;--tai-heading-font:'{ds.heading_font}',serif;--tai-body-font:'{ds.body_font}',sans-serif}}"
                 f"body.thesis-ai-generated{{background:var(--tai-bg);color:var(--tai-text)}}"
                 f"body.thesis-ai-generated .site-header{{background:var(--tai-bg);color:var(--tai-primary)}}"
                 f"body.thesis-ai-generated .site-header a{{color:var(--tai-text)}}")
    plugin_css = "".join(f"<style>{p.read_text()}</style>" for p in css_files if p.is_file())
    return ("<!doctype html><html lang=uk><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<link rel=stylesheet href='{FONTS}'><link rel=stylesheet href='{FA}'><style>{ELEMENTOR_BASE}</style>"
            f"<style>{''.join(css)}</style><style>{site_vars}</style>{plugin_css}</head>"
            + ("<body class='page thesis-ai-generated tai-has-chrome'>" + CHROME["header"] if CHROME else
               "<body class='page thesis-ai-generated'>"
               f"<header class='site-header'><strong style=\"font-family:'{ds.heading_font}';font-size:24px\">Fortuna Nova</strong>"
               "<nav><a href='#'>Головна</a><a href='#'>Магазин</a><a href='#'>Контакти</a></nav></header>")
            + f"<main class='site-main'><div class='elementor elementor-1'>{body}</div></main>"
            + (CHROME.get("footer", "") if CHROME else "") + "</body></html>")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=str(ROOT / "qa" / "rich-evidence"))
    ap.add_argument("--plugin", default=str(ROOT / "plugin" / "thesis-ai-bridge"))
    ap.add_argument("--tag", default="current")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--direction", default="warm", choices=["warm", "minimal"])
    ap.add_argument("--chrome", default="", help="JSON {header, footer} rendered by tests/chrome_smoke.php")
    args = ap.parse_args()
    if args.chrome:
        CHROME.update(json.loads(Path(args.chrome).read_text()))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    assets = Path(args.plugin) / "assets"
    css_files = [assets / "front.css", assets / "visual-composer.css", assets / "rich-sections.css", assets / "site-chrome.css"]
    results = []
    variants = {}
    from app.media_pipeline import page_media_slots, SIZES
    for mode in ("type", "photo", "auto"):
        page, layout, ds, media = fortuna_home(mode != "type", args.direction)
        if mode == "auto":
            # v0.13: every manifest slot filled with a (synthetic) generated concept.
            media = []
            for i, slot in enumerate(page_media_slots(page.page_slug, page.sections)):
                url = f"https://wp.local/ai-{slot['key']}.webp"
                w, h = (int(x) for x in SIZES.get(slot["kind"], "1024x1024").split("x"))
                IMAGES_BY_URL[url] = concept_art(i + 3, w, h)
                media.append({"id": 300 + i, "url": url, "ai_generated_role": slot["key"]})
        elements = compile_elementor_page(page, ds, media=media, layout=layout, product_names=["Асорті 16 цукерок", "Асорті 24 цукерки"])
        name = f"{args.tag}-{mode}"
        html = build_html(elements, css_files, ds)
        (out / f"{name}.html").write_text(html)
        variants[name] = html
    if args.no_browser:
        print("HTML written to", out)
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        for name, html in variants.items():
            for width in (1440, 390):
                # Reduced motion = final state of scroll-reveal animations in a full-page capture.
                p = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
                errors: list[str] = []
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.set_content(html, wait_until="networkidle")
                p.wait_for_timeout(400)
                metrics = p.evaluate("""() => {
                  const sw = document.documentElement.scrollWidth;
                  const hs = [...document.querySelectorAll('h1,h2,h3')].filter(h => {
                    const r = h.getBoundingClientRect(); return r.width > 0 && (r.left < -2 || r.right > innerWidth + 2);});
                  return {scrollWidth: sw, clippedHeadings: hs.length, h1: document.querySelectorAll('h1').length,
                          height: document.documentElement.scrollHeight};
                }""")
                metrics.update(variant=name, viewport=width, errors=errors)
                results.append(metrics)
                p.screenshot(path=str(out / f"{name}-{width}.png"), full_page=True)
                p.close()
        browser.close()
    (out / f"{args.tag}-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    bad = [r for r in results if r["scrollWidth"] > r["viewport"] + 2 or r["clippedHeadings"] or r["h1"] != 1 or r["errors"]]
    print(json.dumps(results, ensure_ascii=False))
    if bad:
        raise SystemExit(f"FAIL: {bad}")
    print("PASS", len(results), "synthetic viewport checks ->", out)


if __name__ == "__main__":
    main()
