"""Elementor-emulating HTML renderer (no WordPress needed).

Turns compiled Elementor V3 JSON into DOM + the per-element CSS Elementor
generates from widget settings, with the Bridge stylesheets on top. Used by
the v0.15 visual review (backend) and by the QA preview scripts. It is an
approximation of the live page, not a replacement for a staging check.
"""
from __future__ import annotations

import hashlib
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .models import DesignSystem

FA = "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css"
PLUGIN_ASSETS = Path(__file__).resolve().parents[1] / "plugin" / "thesis-ai-bridge" / "assets"
CSS_FILES = ("front.css", "visual-composer.css", "rich-sections.css", "site-chrome.css")


def _dim(v) -> str:
    if isinstance(v, dict):
        return f"{v.get('size', 0)}{v.get('unit', 'px')}"
    return str(v)


def _box(v) -> str:
    if isinstance(v, dict):
        u = v.get("unit", "px")
        return " ".join(f"{v.get(k, 0)}{u}" for k in ("top", "right", "bottom", "left"))
    return str(v)


def placeholder_image(seed: str) -> str:
    """Neutral, tone-varied stand-in for a photo that will be generated later.
    Deliberately abstract so the reviewer judges layout, not image content."""
    h = int(hashlib.sha256(seed.encode()).hexdigest()[:6], 16)
    a, b = f"hsl({h % 360},18%,{38 + h % 14}%)", f"hsl({(h // 7) % 360},14%,{16 + h % 10}%)"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900"><defs><radialGradient id="g" cx=".35" cy=".3" r="1">'
           f'<stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></radialGradient></defs>'
           f'<rect width="1200" height="900" fill="url(#g)"/><circle cx="760" cy="520" r="210" fill="#fff" opacity=".09"/></svg>')
    return "data:image/svg+xml;charset=utf-8," + quote(svg)


def fonts_url(ds: DesignSystem) -> str:
    fams = []
    for f in (ds.heading_font, ds.body_font):
        name = "".join(ch for ch in f if ch.isalnum() or ch == " ").strip()
        if name and name not in fams:
            fams.append(name)
    return "https://fonts.googleapis.com/css2?" + "&".join(
        f"family={n.replace(' ', '+')}:ital,wght@0,400;0,500;0,600;0,700;1,500" for n in fams) + "&display=swap"


def element_css(node: dict, eid: str) -> str:
    """Approximate the CSS Elementor generates from element settings."""
    s = node.get("settings", {})
    # Same specificity as Elementor's generated post CSS (.elementor-<post> ...).
    sel = f".elementor-1 .elementor-element.elementor-element-{eid}"
    rules: list[str] = []
    if node["elType"] == "container":
        d = []
        if s.get("background_color"):
            d.append(f"background-color:{s['background_color']}")
        if s.get("padding"):
            d.append(f"padding:{_box(s['padding'])}")
        if s.get("border_radius"):
            d.append(f"border-radius:{_box(s['border_radius'])}")
        if s.get("gap"):
            d.append(f"gap:{_dim(s['gap'])}")
        if s.get("flex_direction"):
            d.append(f"flex-direction:{s['flex_direction']}")
        if s.get("flex_wrap"):
            d.append(f"flex-wrap:{s['flex_wrap']}")
        if s.get("align_items"):
            d.append(f"align-items:{s['align_items']}")
        if s.get("justify_content"):
            d.append(f"justify-content:{s['justify_content']}")
        if s.get("width"):
            d.append(f"--width:{_dim(s['width'])};width:var(--width)")
        rules.append(f"{sel}{{{';'.join(d)}}}")
        mob = []
        if s.get("width_mobile"):
            mob.append(f"--width:{_dim(s['width_mobile'])}")
        if s.get("flex_direction_mobile"):
            mob.append(f"flex-direction:{s['flex_direction_mobile']}")
        if mob:
            rules.append(f"@media(max-width:767px){{{sel}{{{';'.join(mob)}}}}}")
        return "".join(rules)
    t = node.get("widgetType")
    if t == "heading":
        d = []
        if s.get("title_color"):
            d.append(f"color:{s['title_color']}")
        if s.get("typography_font_family"):
            d.append(f"font-family:'{s['typography_font_family']}'")
        if s.get("typography_font_size"):
            d.append(f"font-size:{_dim(s['typography_font_size'])}")
        if s.get("typography_font_weight"):
            d.append(f"font-weight:{s['typography_font_weight']}")
        if s.get("typography_line_height"):
            d.append(f"line-height:{_dim(s['typography_line_height'])}")
        rules.append(f"{sel} .elementor-heading-title{{{';'.join(d)}}}")
        rules.append(_responsive(s, f"{sel} .elementor-heading-title"))
    elif t == "text-editor":
        d = []
        if s.get("text_color"):
            d.append(f"color:{s['text_color']}")
        if s.get("typography_font_family"):
            d.append(f"font-family:'{s['typography_font_family']}'")
        if s.get("typography_font_size"):
            d.append(f"font-size:{_dim(s['typography_font_size'])}")
        if s.get("typography_line_height"):
            d.append(f"line-height:{_dim(s['typography_line_height'])}")
        rules.append(f"{sel}{{{';'.join(d)}}}")
        rules.append(_responsive(s, sel))
    elif t == "button":
        d = []
        if s.get("background_color"):
            d.append(f"background-color:{s['background_color']}")
        if s.get("button_text_color"):
            d.append(f"color:{s['button_text_color']}")
        if s.get("typography_font_family"):
            d.append(f"font-family:'{s['typography_font_family']}'")
        if s.get("border_radius"):
            d.append(f"border-radius:{_box(s['border_radius'])}")
        if s.get("typography_font_weight"):
            d.append(f"font-weight:{s['typography_font_weight']}")
        rules.append(f"{sel} .elementor-button{{{';'.join(d)}}}")
    elif t == "icon":
        if s.get("primary_color"):
            rules.append(f"{sel} .elementor-icon{{color:{s['primary_color']}}}")
    elif t == "divider":
        if s.get("color"):
            rules.append(f"{sel} .elementor-divider-separator{{border-color:{s['color']}}}")
    return "".join(rules)


def _responsive(s: dict, selector: str) -> str:
    out = ""
    if s.get("typography_font_size_tablet"):
        out += f"@media(max-width:1024px){{{selector}{{font-size:{_dim(s['typography_font_size_tablet'])}}}}}"
    if s.get("typography_font_size_mobile"):
        out += f"@media(max-width:767px){{{selector}{{font-size:{_dim(s['typography_font_size_mobile'])}}}}}"
    return out


ICON_SVG = '<svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.5l1.2-6L3.3 9.3l6.1-.7z"/></svg>'


def render(node: dict, css: list[str], counter: list[int], images: dict[str, str] | None = None,
           fallback_image: str = "") -> str:
    counter[0] += 1
    eid = node.get("id") or f"x{counter[0]}"
    eid = f"{eid}-{counter[0]}"
    css.append(element_css(node, eid))
    s = node.get("settings", {})
    classes = f"elementor-element elementor-element-{eid} " + s.get("css_classes", s.get("_css_classes", ""))
    anchor = f' id="{escape(s["_element_id"], quote=True)}"' if s.get("_element_id") else ""
    if node["elType"] == "container":
        inner = "".join(render(ch, css, counter, images, fallback_image) for ch in node.get("elements", []))
        boxed = s.get("content_width") == "boxed"
        if boxed:
            inner = f'<div class="e-con-inner">{inner}</div>'
        return f'<div{anchor} class="e-con e-flex {"e-con-boxed" if boxed else "e-con-full"} {escape(classes, quote=True)}">{inner}</div>'
    kind = node.get("widgetType", "widget")
    if kind == "heading":
        tag = s.get("header_size", "h2")
        tag = tag if tag in ("div", "h1", "h2", "h3", "h4", "p", "span") else "div"
        child = f'<{tag} class="elementor-heading-title elementor-size-default">{s.get("title", "")}</{tag}>'
    elif kind == "text-editor":
        child = s.get("editor", "")
    elif kind == "button":
        child = f'<div class="elementor-button-wrapper"><a class="elementor-button elementor-size-{s.get("size", "md")}" href="#"><span class="elementor-button-content-wrapper"><span class="elementor-button-text">{escape(str(s.get("text", "")))}</span></span></a></div>'
    elif kind == "image":
        url = str(node.get("settings", {}).get("image", {}).get("url", ""))
        child = f'<img src="{escape((images or {}).get(url, fallback_image or placeholder_image(url)), quote=True)}" alt="" width="1200" height="900">'
    elif kind == "icon":
        icon = escape(str((s.get("selected_icon") or {}).get("value", "")), quote=True)
        child = f'<div class="elementor-icon-wrapper"><div class="elementor-icon"><i class="{icon}" aria-hidden="true"></i></div></div>' if icon else ICON_SVG
    elif kind == "divider":
        child = '<div class="elementor-divider"><span class="elementor-divider-separator"></span></div>'
    elif kind == "shortcode":
        child = '<div class="elementor-shortcode"><form class="wpcf7-form"><p><label>Ім’я<br><input type="text"></label></p><p><label>Email<br><input type="email"></label></p><p><input type="submit" value="Надіслати" class="wpcf7-submit"></p></form></div>'
    else:
        child = ""
    return f'<div class="elementor-widget elementor-widget-{escape(kind)} {escape(classes, quote=True)}"><div class="elementor-widget-container">{child}</div></div>'


ELEMENTOR_BASE = """
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{font:16px/1.5 Manrope,system-ui,sans-serif;-webkit-font-smoothing:antialiased}
.e-con{display:flex;flex-direction:column;position:relative;min-width:0}
.e-con-boxed>.e-con-inner{display:flex;flex-direction:inherit;flex-wrap:inherit;gap:inherit;align-items:inherit;justify-content:inherit;width:100%;max-width:1180px;margin:0 auto}
.elementor-heading-title{margin:0;padding:0}
.elementor-widget-text-editor p{margin:0 0 .6em}.elementor-widget-text-editor p:last-child{margin-bottom:0}
.elementor-button{display:inline-block;padding:15px 30px;font-size:15px;line-height:1;text-decoration:none;background:#69727d;color:#fff;transition:all .3s}
.elementor-icon{display:inline-block;font-size:50px;line-height:1;color:#69727d}
.elementor-divider{display:flex;padding:12px 0}.elementor-divider-separator{display:block;width:100%;border-top:1px solid #d5d8dc}
img{max-width:100%;height:auto;display:block}
.site-header{display:flex;justify-content:space-between;align-items:center;padding:18px 32px;font:600 15px Manrope}
.site-header nav a{margin-left:26px;text-decoration:none}
@media(max-width:600px){.site-header{flex-wrap:wrap;gap:8px;padding:14px 20px}.site-header nav a{margin:0 16px 0 0}}
"""


def build_page_html(elements: list[dict[str, Any]], ds: DesignSystem, *, chrome: dict[str, str] | None = None,
                    images: dict[str, str] | None = None, assets: Path | None = None, extra_head: str = "") -> str:
    css: list[str] = []
    counter = [0]
    body = "".join(render(x, css, counter, images) for x in elements)
    root = assets or PLUGIN_ASSETS
    plugin_css = "".join(f"<style>{(root / name).read_text()}</style>" for name in CSS_FILES if (root / name).is_file())
    site_vars = (f":root{{--tai-primary:{ds.primary};--tai-accent:{ds.accent};--tai-bg:{ds.background};"
                 f"--tai-surface:{ds.surface};--tai-text:{ds.text};--tai-muted:{ds.muted};--tai-radius:{ds.radius}px;"
                 f"--tai-on-primary:#FFFFFF;--tai-heading-font:'{ds.heading_font}',serif;--tai-body-font:'{ds.body_font}',sans-serif}}"
                 "body.thesis-ai-generated{background:var(--tai-bg);color:var(--tai-text)}")
    head = ("<!doctype html><html lang=uk><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<link rel=stylesheet href='{fonts_url(ds)}'><link rel=stylesheet href='{FA}'><style>{ELEMENTOR_BASE}</style>"
            f"<style>{''.join(css)}</style><style>{site_vars}</style>{plugin_css}{extra_head}</head>")
    if chrome:
        return (head + "<body class='page thesis-ai-generated tai-has-chrome'>" + chrome.get("header", "")
                + f"<main class='site-main'><div class='elementor elementor-1'>{body}</div></main>"
                + chrome.get("footer", "") + "</body></html>")
    return (head + "<body class='page thesis-ai-generated'>"
            + f"<main class='site-main'><div class='elementor elementor-1'>{body}</div></main></body></html>")
