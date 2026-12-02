"""v0.14 site chrome: designed header + footer, chosen deterministically.

The header/footer *style* follows the Creative Director's home composition
(no extra LLM call, no free-form markup). Text comes only from the validated
plan: site title, tagline and the home hero's primary action.
"""
from __future__ import annotations

from typing import Any

from .content_quality import safe_cta_url
from .generative_design import section_layout
from .models import ApplicationSpec, DesignSystem, PageExperienceSpec, PageLayoutSpec

HEADER_STYLES = ("solid", "overlay", "centered", "pill")
FOOTER_STYLES = ("editorial", "dark", "minimal")


def choose_header_style(home_layout: PageLayoutSpec | None, design: DesignSystem) -> str:
    hero = section_layout(home_layout, 0)
    scene = hero.hero_scene if hero is not None else "auto"
    if scene in {"cinematic", "poster"}:
        return "overlay"      # image-led first screen: header floats over it
    if scene == "typographic":
        return "centered"     # editorial masthead matches a type-only cover
    if scene == "collage" or design.radius >= 20:
        return "pill"         # soft, rounded systems get a floating capsule
    return "solid"


def choose_footer_style(home: PageExperienceSpec | None, design: DesignSystem) -> str:
    last = home.section_specs[-1] if home and home.section_specs else None
    if last is not None and last.style_variant in {"dark", "accent"}:
        return "dark"         # continue the dark closing band into the footer
    if design.radius <= 4:
        return "minimal"      # sharp graphic systems: quiet single-row footer
    return "editorial"


def plan_site_chrome(app_spec: ApplicationSpec, pages: list[PageExperienceSpec], design: DesignSystem,
                     layouts: dict[str, PageLayoutSpec]) -> dict[str, Any]:
    home = next((p for p in pages if p.page_slug == "home"), pages[0] if pages else None)
    hero = home.section_specs[0] if home and home.section_specs else None
    cta_label, cta_url = "", ""
    if hero is not None and hero.cta_label and safe_cta_url(hero.cta_url):
        cta_label, cta_url = hero.cta_label[:40], str(hero.cta_url)[:200]
    return {
        "brand": app_spec.site_title.strip()[:60],
        "tagline": app_spec.tagline.strip()[:160],
        "cta_label": cta_label,
        "cta_url": cta_url,
        "header_style": choose_header_style(layouts.get(home.page_slug) if home else None, design),
        "footer_style": choose_footer_style(home, design),
    }


def bridge_supports_chrome(bridge_contract: dict[str, Any]) -> bool:
    try:
        return int(bridge_contract.get("site_chrome", 0)) >= 1
    except (TypeError, ValueError):
        return False
