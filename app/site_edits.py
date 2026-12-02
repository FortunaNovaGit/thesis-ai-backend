"""v0.16 "Edits by words": the owner types "make the Hero darker" in WordPress.

Flow (backend never calls WordPress; the Bridge pulls the result like a build):
  instruction → interpreter (AI in openai mode, deterministic Ukrainian parser
  otherwise or as fallback) → *bounded operations* on the stored typed specs →
  editorial gate per operation → recompile → only changed pages are sent →
  optional measured visual check (no paid AI) → the Bridge applies, keeps an
  undo copy and refuses to overwrite pages the owner edited by hand.

Safety model, same as the visual review: the interpreter returns data, never
markup/CSS/JS. Text operations may only use facts already on the page or
written by the owner in the instruction (numbers are checked).
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .content_quality import audit_experience, looks_like_filler, looks_like_planning, safe_cta_url
from .design_safety import COLORS, CYRILLIC_SANS, CYRILLIC_SERIF, accessible_design_palette
from .models import DesignSystem, ExperienceSpec
from .visual_review import CARD_TYPES, ReviewOp, apply_operations

LAYOUT_OPS = {"set_tone", "set_presentation", "set_emphasis", "set_spacing", "set_alignment",
              "set_columns", "set_hero_scene", "shorten_heading", "shorten_body"}
TEXT_OPS = {"rewrite_heading", "rewrite_body", "rewrite_eyebrow", "set_cta_label"}
STRUCTURE_OPS = {"move_section", "remove_section", "set_hero_height"}
SITE_OPS = {"set_color", "set_font", "set_radius", "set_header_style", "set_footer_style"}
ALL_OPS = LAYOUT_OPS | TEXT_OPS | STRUCTURE_OPS | SITE_OPS
FONTS = {f.casefold(): f for f in CYRILLIC_SERIF + CYRILLIC_SANS}
HEADER_STYLES = ("solid", "overlay", "centered", "pill")
FOOTER_STYLES = ("editorial", "dark", "minimal")
MAX_OPS = 12


class EditOp(BaseModel):
    op: Literal[tuple(sorted(ALL_OPS))]  # type: ignore[valid-type]
    page_slug: str = Field(default="home", pattern=r"^[a-z0-9_-]{1,80}$")
    section_index: int = Field(default=-1, ge=-1, le=30)
    field: str = Field(default="", max_length=20)
    value: str = Field(min_length=1, max_length=400)


class EditPlan(BaseModel):
    summary: str = Field(default="", max_length=400)
    operations: list[EditOp] = Field(default_factory=list, max_length=MAX_OPS)
    unsupported: list[str] = Field(default_factory=list, max_length=6)


# ---------------------------------------------------------------- outline


def _layouts(experience: ExperienceSpec) -> dict[str, dict[int, Any]]:
    gd = experience.generative_design
    if gd is None:
        return {}
    return {l.page_slug: {s.section_index: s for s in l.sections} for l in gd.page_layouts}


def site_outline(experience: ExperienceSpec) -> dict[str, Any]:
    """Compact, model-readable description of what can be edited."""
    layouts = _layouts(experience)
    pages = []
    for page in experience.pages:
        lay = layouts.get(page.page_slug, {})
        sections = []
        for i, s in enumerate(page.section_specs):
            entry = {"index": i, "type": s.section_type, "tone": s.style_variant, "eyebrow": s.eyebrow,
                     "heading": s.heading, "body": s.body[:220], "cta_label": s.cta_label or ""}
            if i in lay:
                L = lay[i]
                entry["layout"] = {"presentation": L.card_presentation, "columns": L.card_columns,
                                   "emphasis": L.heading_emphasis, "spacing": L.vertical_space,
                                   "alignment": L.content_alignment, "hero_scene": L.hero_scene,
                                   "hero_height": L.hero_height}
            sections.append(entry)
        pages.append({"slug": page.page_slug, "name": page.page_name, "sections": sections})
    ds = experience.design_system
    return {"pages": pages, "design": ds.model_dump(), "chrome": dict(experience.chrome_overrides)}


# ---------------------------------------------------------------- deterministic interpreter

SECTION_WORDS: list[tuple[tuple[str, ...], str]] = [
    (("faq", "питан", "запитан"), "faq"),
    (("переваг", "чому ми", "benefit"), "benefits"),
    (("процес", "кроки", "етап", "як замовити", "як це працює", "process"), "process"),
    (("товар", "колекці", "продукц", "асортимент", "products"), "products"),
    (("послуг", "service"), "services"),
    (("відгук", "довір", "trust"), "trust"),
    (("команд", "team"), "team"),
    (("статистик", "цифр", "stats"), "stats"),
    (("заклик", "cta", "фінальн"), "cta"),
    (("історі", "про нас", "story"), "content"),
    (("цитат", "маніфест", "statement"), "statement"),
    (("бронюван", "запис", "booking"), "booking"),
    (("контактн", "contact"), "contact"),
]
COLOR_NAMES = {
    "чорн": "#151515", "black": "#151515", "біл": "#FFFFFF", "white": "#FFFFFF",
    "зелен": "#2F6B4F", "green": "#2F6B4F", "оливков": "#6B7A3A", "смарагд": "#1F7A5A",
    "син": "#1F4FA3", "blue": "#1F4FA3", "блакит": "#3B8FD6", "бірюз": "#138A8A",
    "червон": "#B3261E", "red": "#B3261E", "бордов": "#7A1F2B", "винн": "#6E1E2E",
    "рожев": "#C2547E", "pink": "#C2547E", "пудров": "#D9A5A0", "фіолет": "#5B3B8C", "лаванд": "#8C7AB8",
    "помаранч": "#D9662B", "orange": "#D9662B", "теракот": "#B5532E", "золот": "#B8893B", "gold": "#B8893B",
    "жовт": "#D8A31A", "yellow": "#D8A31A", "бежев": "#E9DCC7", "кремов": "#F6EEDF", "сір": "#6B6B6B",
    "коричн": "#5A3A28", "шоколадн": "#4A2C1E", "brown": "#5A3A28",
}
_QUOTED = re.compile(r"[«\"“„]([^«»\"“”„]{2,300})[»\"”“]")
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def _norm(text: str) -> str:
    return " ".join(text.casefold().replace("’", "'").split())


def _section_kind(text: str) -> str | None:
    for words, kind in SECTION_WORDS:
        if any(w in text for w in words):
            return kind
    return None


def _find_page(text: str, outline: dict[str, Any]) -> str:
    pages = outline["pages"]
    for p in pages:
        if p["slug"] != "home" and (re.search(rf"\b{re.escape(p['slug'])}\b", text)
                                    or ("сторінк" in text and _norm(p["name"])[:6] in text)):
            return p["slug"]
    kind = _section_kind(text)
    if kind and not re.search(r"hero|перш(ий|у|ому) (екран|блок|секц)|банер", text):
        # "FAQ по центру" on a site whose FAQ lives on /about/: go where it is.
        ordered = sorted(pages, key=lambda p: p["slug"] != "home")
        for p in ordered:
            if any(sec["type"] == kind for sec in p["sections"]):
                return p["slug"]
    hints = {"contacts": ("контакт",), "contact": ("контакт",), "shop": ("магазин",), "about": ("про нас",),
             "menu": ("меню",), "services": ("послуг",), "blog": ("блог",)}
    for p in pages:
        for word in hints.get(p["slug"], ()):
            # "контакт" as a page only when it is not the contact *section* of the current page.
            if word in text and ("сторінк" in text or "page" in text):
                return p["slug"]
    return "home" if any(p["slug"] == "home" for p in pages) else pages[0]["slug"]


def _find_section(text: str, page: dict[str, Any]) -> int | None:
    sections = page["sections"]
    if re.search(r"hero|хиро|геро|перш(ий|у|ому) (екран|блок|секц)|головн(ий|ому) (екран|банер)|банер", text):
        return 0
    m = re.search(r"(?:секці[яюї]|блок)\s*(?:№|номер)?\s*(\d{1,2})", text) or re.search(r"(\d{1,2})[- ]?(?:а|у|ій)?\s*(?:секці|блок)", text)
    if m:
        n = int(m.group(1)) - 1
        return n if 0 <= n < len(sections) else None
    if re.search(r"останн(ій|ю|ього) (блок|секц)", text):
        return len(sections) - 1
    kind = _section_kind(text)
    for s in sections:
        if kind and s["type"] == kind:
            return s["index"]
    return None


def heuristic_interpret(instruction: str, outline: dict[str, Any]) -> EditPlan:
    """Zero-token parser for the most common Ukrainian/English requests.

    Used in mock mode and whenever the AI interpreter is unavailable. The
    request is split into clauses ("Секція 2 темна, заголовок Hero більшим");
    a clause without its own target continues the previous one ("FAQ по
    центру і компактніше"). It never writes new copy on its own: only text the
    owner put in quotes is used.
    """
    quotes: list[str] = []

    def keep_quote(m: re.Match) -> str:
        quotes.append(m.group(1).strip())
        return f" QUOTE{len(quotes) - 1} "

    masked = _QUOTED.sub(keep_quote, instruction)
    clauses = [c for c in re.split(r"[.;!?\n,]+|\s(?:і|й|та|а|а також|and|then)\s", _norm(masked)) if c.strip()]
    ops: list[EditOp] = []
    unsupported: list[str] = []
    slug: str | None = None
    idx: int | None = None
    for clause in clauses or [_norm(masked)]:
        slug, idx = _interpret_clause(clause, instruction, outline, quotes, slug, idx, ops, unsupported)
    text = _norm(masked)
    if re.search(r"додай|додати|нов(у|ий) (секці|блок)|add section", text) and not quotes:
        unsupported.append("Додавати нові секції словами поки не вмію: можна змінювати, переставляти й прибирати існуючі.")
    if re.search(r"картинк|фото|зображен|image|photo", text) and not ops:
        unsupported.append("Заміну зображень робіть у Медіатеці WordPress або новою збіркою; правки словами їх поки не генерують.")
    if not ops and not unsupported:
        unsupported.append("Не зрозумів правку. Приклади: «зроби Hero темнішим», «FAQ по центру», "
                           "«прибери секцію відгуків», «акцентний колір зелений», «темний підвал».")
    unique: list[str] = []
    for note in unsupported:
        if note not in unique:
            unique.append(note)
    return EditPlan(summary="", operations=ops[:MAX_OPS], unsupported=unique[:6])


def _color_in(text: str) -> str | None:
    # Word-start match only: "більшим" must not read as "білим".
    for word, value in COLOR_NAMES.items():
        if re.search(rf"(?<![\w]){word}(ий|ій|а|я|е|є|им|ім|ого|ому|ою|ої|у|ю|і)?(?![\w])", text):
            return value
    return None


def _interpret_clause(text: str, instruction: str, outline: dict[str, Any], quotes: list[str],
                      prev_slug: str | None, prev_idx: int | None, ops: list[EditOp], unsupported: list[str]
                      ) -> tuple[str | None, int | None]:
    has_target = bool(_section_kind(text) or re.search(
        r"hero|хиро|геро|перш(ий|у|ому) (екран|блок|секц)|банер|секці[яюї]\s*\d|\d\s*(-?а|-?у)?\s*секці|блок\s*\d|останн", text))
    explicit_page = next((p["slug"] for p in outline["pages"] if p["slug"] != "home" and (
        re.search(rf"\b{re.escape(p['slug'])}\b", text) or ("сторінк" in text and _norm(p["name"])[:6] in text))), None)
    if has_target or explicit_page or prev_slug is None:
        slug = _find_page(text, outline)
        page = next(p for p in outline["pages"] if p["slug"] == slug)
        idx = _find_section(text, page) if (has_target or prev_slug is None) else None
        if not has_target and prev_slug is not None and slug == prev_slug:
            idx = prev_idx
    else:
        slug, idx = prev_slug, prev_idx
    page = next(p for p in outline["pages"] if p["slug"] == slug)

    def add(op: str, value: str, *, section: int | None = None, field: str = "") -> None:
        target = idx if section is None else section
        if target is None and op not in SITE_OPS:
            kind = _section_kind(text)
            unsupported.append(f"На сайті немає секції «{kind}», яку можна змінити." if kind else
                               "Не зрозумів, яку саме секцію змінити. Назвіть її: «Hero», «FAQ», «переваги», «секція 3»…")
            return
        ops.append(EditOp(op=op, page_slug=slug, section_index=-1 if target is None else target,
                          field=field, value=value))

    quote_ids = [int(n) for n in re.findall(r"quote(\d+)", text)]
    header = re.search(r"шапк|хедер|header|навігац|меню сайту", text)
    footer = re.search(r"підвал|футер|footer", text)
    if header and not footer:
        if re.search(r"прозор|поверх|overlay|скло", text):
            add("set_header_style", "overlay", section=-1)
        elif re.search(r"капсул|пігулк|pill|плаваюч", text):
            add("set_header_style", "pill", section=-1)
        elif re.search(r"по центру|центр", text):
            add("set_header_style", "centered", section=-1)
        elif re.search(r"звичайн|класичн|прост", text):
            add("set_header_style", "solid", section=-1)
        return prev_slug, prev_idx
    if footer:
        if re.search(r"темн|чорн|dark", text):
            add("set_footer_style", "dark", section=-1)
        elif re.search(r"мінімал|прост|коротш|minimal", text):
            add("set_footer_style", "minimal", section=-1)
        elif re.search(r"редакці|багат|розгорн|editorial", text):
            add("set_footer_style", "editorial", section=-1)
        return prev_slug, prev_idx

    # --- site-wide palette, fonts, radius (no section target needed)
    hexes = _HEX.findall(text.upper()) or _HEX.findall(instruction) if "#" in text else []
    named = _color_in(text)
    if re.search(r"кол[іьо]р|палітр|відтін|color", text) and (hexes or named):
        field = ("background" if re.search(r"фон сайту|тло|background", text)
                 else "primary" if re.search(r"основн|головн(ий|им) колір|primary", text)
                 else "text" if re.search(r"колір текст", text) else "accent")
        add("set_color", (hexes[0] if hexes else named).upper(), section=-1, field=field)
        return prev_slug, prev_idx
    if "шрифт" in text or "font" in text:
        role = "body" if re.search(r"основн(ого|ий) текст|для тексту|body", text) else "heading"
        font = next((FONTS[k] for k in sorted(FONTS, key=len, reverse=True) if k in text), None)
        if font is None and re.search(r"серифн|класичн|елегантн|з засічк", text):
            font = "Cormorant Garamond" if role == "heading" else "Lora"
        elif font is None and re.search(r"сучасн|гротеск|без засіч|простіш", text):
            font = "Manrope" if role == "body" else "Unbounded"
        if font:
            add("set_font", font, section=-1, field=role)
        else:
            unsupported.append("Назвіть шрифт з кирилицею: Manrope, Inter, Montserrat, Lora, Playfair Display, "
                               "Cormorant Garamond, Unbounded…")
        return prev_slug, prev_idx
    if re.search(r"заокругл|кругліш|м'якіш(і|ими) кут", text):
        add("set_radius", "24", section=-1)
        return prev_slug, prev_idx
    if re.search(r"гостр(і|ими) кут|без заокругл|квадратн|прям(і|ими) кут", text):
        add("set_radius", "2", section=-1)
        return prev_slug, prev_idx

    # --- owner's own words in quotes
    if quote_ids:
        value = quotes[quote_ids[-1]]
        if re.search(r"кнопк|button|cta", text):
            add("set_cta_label", value)
        elif re.search(r"надпис над|підзаголов|eyebrow|маленьк", text):
            add("rewrite_eyebrow", value)
        elif re.search(r"текст|опис|абзац|body", text):
            add("rewrite_body", value)
        else:
            add("rewrite_heading", value)
        return slug, idx
    if re.search(r"перепиш|скорот|коротш|інш(ий|е) (текст|заголов)|змін\w* (текст|заголов)", text):
        unsupported.append("Переписати текст без готового варіанту може тільки AI-режим. Напишіть новий текст у лапках, "
                           "наприклад: заголовок Hero «Цукерки ручної роботи».")
        return slug, idx

    tone = page["sections"][idx]["tone"] if idx is not None and idx < len(page["sections"]) else "default"
    if re.search(r"темн|dark|чорн(ий|им) фон", text):
        add("set_tone", "dark")
    elif re.search(r"світл|light|біл(ий|им) фон|легш", text):
        add("set_tone", "default" if tone in {"dark", "accent"} else "soft")
    elif re.search(r"акцент(ний|ним|на) фон|яскрав|кольоров(ий|им) фон", text):
        add("set_tone", "accent")
    elif re.search(r"тонован|м'як(ий|им) фон|soft", text):
        add("set_tone", "soft")
    if re.search(r"компактн|щільн|менше (відступ|повітр|місц)|зменш(и|ити) відступ", text):
        add("set_spacing", "compact")
    elif re.search(r"більше (повітр|відступ|простор)|просторіш|збільш(и|ити) відступ", text):
        add("set_spacing", "airy")
    if re.search(r"по центру|вирівня\w* по центр|центруй", text):
        add("set_alignment", "center")
    elif re.search(r"ліворуч|зліва|по лівому", text):
        add("set_alignment", "start")
    if re.search(r"більш(ий|е|им) заголов|заголов\w*(\s+\w+)?\s+(більш|крупн)|виразн|драматичн|крупн|гучн", text):
        add("set_emphasis", "dramatic")
    elif re.search(r"менш(ий|е|им) заголов|заголов\w*(\s+\w+)?\s+менш|спокійн|стриман|тихіш", text):
        add("set_emphasis", "calm")
    if re.search(r"списк", text):
        add("set_presentation", "list")
    elif re.search(r"бенто|bento|мозаїк", text):
        add("set_presentation", "bento")
    elif re.search(r"таймлайн|timeline|хронолог|по кроках", text):
        add("set_presentation", "timeline")
    elif re.search(r"сітк|grid|картк", text) and not re.search(r"видал|прибер", text):
        add("set_presentation", "grid")
    cols = re.search(r"([234]|дв[іа]|три|чотири)\s*(колонк|стовпц|в ряд)", text)
    if cols:
        add("set_columns", {"дві": "2", "два": "2", "три": "3", "чотири": "4"}.get(cols.group(1), cols.group(1)))
    for word, scene in (("кінематограф", "cinematic"), ("постер", "poster"), ("колаж", "collage"),
                        ("типограф", "typographic"), ("редакційн", "editorial")):
        if word in text:
            add("set_hero_scene", scene, section=0)
            break
    if re.search(r"на весь екран|повноекран|fullscreen", text):
        add("set_hero_height", "fullscreen", section=0)
    elif re.search(r"вищ(ий|им) (hero|банер|перш)|висок", text):
        add("set_hero_height", "tall", section=0)
    if re.search(r"видал|прибер|забер|remove|delete", text):
        add("remove_section", "remove")
    elif re.search(r"вище|підн(ім|я)|вгору|раніше|на початок", text):
        add("move_section", "up")
    elif re.search(r"нижче|опуст|вниз|пізніше|в кінець", text):
        add("move_section", "down")
    return slug, idx


# ---------------------------------------------------------------- AI interpreter

EDITOR_SYSTEM = """You translate a website owner's edit request into bounded edit operations.
You receive the request and a JSON outline of the current site (pages, sections with index, type, tone,
texts and layout; design tokens). Return ONLY JSON:
{"summary": "<one short Ukrainian sentence of what you will change>",
 "operations": [{"op": "...", "page_slug": "home", "section_index": 0, "field": "", "value": "..."}],
 "unsupported": ["<Ukrainian explanation of any part you cannot do>"]}
Allowed ops (value formats):
- set_tone: default|soft|accent|dark            - set_presentation: grid|bento|list|timeline (card sections)
- set_emphasis: calm|balanced|dramatic          - set_spacing: compact|normal|airy
- set_alignment: start|center                   - set_columns: 2|3|4 (card sections)
- set_hero_scene (section 0): editorial|cinematic|collage|poster|typographic
- set_hero_height (section 0): standard|tall|fullscreen
- rewrite_heading / rewrite_body / rewrite_eyebrow / set_cta_label: the new text
- move_section: up|down|<new 1-based position>; remove_section: remove (never section 0)
- set_color (section_index -1, field primary|accent|background|surface|text|muted): #RRGGBB
- set_font (section_index -1, field heading|body): a Google font with Cyrillic
- set_radius (section_index -1): 0..40
- set_header_style (-1): solid|overlay|centered|pill; set_footer_style (-1): editorial|dark|minimal
Rules: change only what the owner asked; at most 12 operations; never invent facts — new texts may use
only facts present in the outline or written by the owner (no new prices, numbers, addresses, names,
reviews, guarantees); keep the site language; no HTML, CSS, URLs or code. If a part of the request needs
something not in this list (new sections, images, plugins, products), put it in "unsupported"."""


def parse_editor_body(body: dict[str, Any]) -> tuple[EditPlan, dict[str, int]]:
    text = "".join(part.get("text", "") for item in body.get("output", []) if item.get("type") == "message"
                   for part in item.get("content", []) if part.get("type") == "output_text")
    usage = body.get("usage", {}) or {}
    raw = json.loads(text)
    ops = []
    for op in (raw.get("operations") or [])[:MAX_OPS]:
        try:
            ops.append(EditOp.model_validate({**op, "value": str(op.get("value", "")),
                                              "field": str(op.get("field", "") or "")}))
        except (ValidationError, TypeError, AttributeError):
            continue
    unsupported = [str(x)[:300] for x in (raw.get("unsupported") or []) if str(x).strip()][:6]
    plan = EditPlan(summary=str(raw.get("summary", ""))[:400], operations=ops, unsupported=unsupported)
    return plan, {"input_tokens": int(usage.get("input_tokens", 0)), "output_tokens": int(usage.get("output_tokens", 0))}


async def openai_interpret(instruction: str, outline: dict[str, Any], *, api_key: str, model: str,
                           timeout: float = 60.0) -> tuple[EditPlan, dict[str, int]]:
    payload = {"model": model, "input": [
        {"role": "system", "content": [{"type": "input_text", "text": EDITOR_SYSTEM}]},
        {"role": "user", "content": [{"type": "input_text", "text": json.dumps(
            {"request": instruction, "site": outline}, ensure_ascii=False)}]}],
        "text": {"format": {"type": "json_object"}}, "max_output_tokens": 1500}
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
        response = await client.post("https://api.openai.com/v1/responses",
                                     headers={"Authorization": f"Bearer {api_key}"}, json=payload)
        response.raise_for_status()
        return parse_editor_body(response.json())


# ---------------------------------------------------------------- applying

_DIGITS = re.compile(r"\d+")


def safe_owner_text(old: str, new: str, instruction: str, *, min_len: int, max_len: int) -> str | None:
    """Reason string if ``new`` is unsafe, else None.

    Numbers (prices, years, counts, phone digits) are allowed only if they are
    already in the old text or the owner wrote them in the instruction.
    """
    new = new.strip()
    if not (min_len <= len(new) <= max_len):
        return f"довжина тексту має бути {min_len}–{max_len} символів"
    if re.search(r"[<>{}]|https?://|www\.|\[/?\w+", new):
        return "у тексті не може бути розмітки, посилань чи коду"
    allowed = set(_DIGITS.findall(old)) | set(_DIGITS.findall(instruction))
    if not set(_DIGITS.findall(new)) <= allowed:
        return "у тексті з'явились нові цифри, яких немає ні на сторінці, ні у вашій правці"
    if looks_like_planning(new) or looks_like_filler(new):
        return "текст схожий на службову чернетку або порожню фразу"
    if new == old.strip():
        return "текст не змінився"
    return None


def _remap_layout(experience: ExperienceSpec, slug: str, mapping: Callable[[int], int | None]) -> Any:
    gd = experience.generative_design
    if gd is None:
        return None
    layouts = list(gd.page_layouts)
    for k, l in enumerate(layouts):
        if l.page_slug != slug:
            continue
        sections = []
        for s in l.sections:
            new_i = mapping(s.section_index)
            if new_i is not None:
                sections.append(s.model_copy(update={"section_index": new_i}))
        if not sections:
            return gd  # keep the old layout rather than an empty (invalid) one
        layouts[k] = l.model_copy(update={"sections": sorted(sections, key=lambda x: x.section_index)})
    return gd.model_copy(update={"page_layouts": layouts})


def _apply_one(exp: ExperienceSpec, op: EditOp, instruction: str) -> tuple[ExperienceSpec | None, str]:
    """Returns (new experience, "") or (None, reason in Ukrainian)."""
    if op.op in SITE_OPS:
        return _apply_site(exp, op)
    page_i = next((i for i, p in enumerate(exp.pages) if p.page_slug == op.page_slug), None)
    if page_i is None:
        return None, "такої сторінки немає"
    page = exp.pages[page_i]
    specs = list(page.section_specs)
    i = op.section_index
    if not (0 <= i < len(specs)):
        return None, "такої секції немає"
    v = op.value.strip()
    if op.op in LAYOUT_OPS:
        if op.op in {"set_presentation", "set_columns"} and specs[i].section_type not in CARD_TYPES:
            return None, "ця секція не має карток"
        if op.op not in {"set_tone", "shorten_heading", "shorten_body"} and exp.generative_design is None:
            return None, "у цій збірці немає розкладки, яку можна змінювати (потрібна збірка v0.10+)"
        mapped = {"start": "left"}.get(v, v) if op.op == "set_alignment" else v
        new, applied, rejected = apply_operations(exp, op.page_slug, [ReviewOp(op=op.op, section_index=i, value=mapped)])
        if not applied:
            return None, _review_reason(rejected[0]["reason"] if rejected else "")
        if new.model_dump() == exp.model_dump():
            return None, "вже так і є"
        return new, ""
    if op.op == "set_hero_height":
        if i != 0 or v not in {"standard", "tall", "fullscreen"}:
            return None, "висоту можна змінювати тільки першому екрану"
        lay = _layouts(exp).get(op.page_slug, {})
        if 0 not in lay:
            return None, "у цій збірці немає розкладки першого екрана"
        gd = exp.generative_design
        layouts = [l.model_copy(update={"sections": [s.model_copy(update={"hero_height": v}) if s.section_index == 0 else s
                                                     for s in l.sections]}) if l.page_slug == op.page_slug else l
                   for l in gd.page_layouts]
        return exp.model_copy(update={"generative_design": gd.model_copy(update={"page_layouts": layouts})}), ""
    if op.op in TEXT_OPS:
        field, (lo, hi) = {"rewrite_heading": ("heading", (4, 90)), "rewrite_body": ("body", (12, 600)),
                           "rewrite_eyebrow": ("eyebrow", (2, 40)), "set_cta_label": ("cta_label", (2, 32))}[op.op]
        if op.op == "set_cta_label" and not (specs[i].cta_label and safe_cta_url(specs[i].cta_url)):
            return None, "у цій секції немає кнопки"
        reason = safe_owner_text(str(getattr(specs[i], field) or ""), v, instruction, min_len=lo, max_len=hi)
        if reason:
            return None, reason
        specs[i] = specs[i].model_copy(update={field: v})
        return _with_specs(exp, page_i, specs), ""
    if op.op == "remove_section":
        if i == 0:
            return None, "перший екран прибрати не можна"
        if len(specs) <= 2:
            return None, "на сторінці має лишитися хоча б дві секції"
        del specs[i]
        new = _with_specs(exp, page_i, specs, drop=i)
        gd = _remap_layout(exp, op.page_slug, lambda k: None if k == i else (k - 1 if k > i else k))
        return new.model_copy(update={"generative_design": gd}) if gd is not None else new, ""
    if op.op == "move_section":
        j = _move_target(v, i)
        if j is None:
            return None, "незрозуміло, куди перемістити"
        if i == 0 or j <= 0 or j >= len(specs) or j == i:
            return None, "перший екран лишається першим; іншу секцію можна переставити лише між секціями 2…" + str(len(specs))
        order = list(range(len(specs)))
        order.insert(j, order.pop(i))           # new position -> old index
        specs = [specs[k] for k in order]
        new_of_old = {old: new for new, old in enumerate(order)}
        new = _with_specs(exp, page_i, specs, order=order)
        gd = _remap_layout(exp, op.page_slug, lambda k: new_of_old.get(k, k))
        return new.model_copy(update={"generative_design": gd}) if gd is not None else new, ""
    return None, "непідтримувана дія"


def _with_specs(exp: ExperienceSpec, page_i: int, specs: list[Any], *, drop: int | None = None,
                order: list[int] | None = None) -> ExperienceSpec:
    page = exp.pages[page_i]
    names = list(page.sections)
    if len(names) == len(page.section_specs):
        if drop is not None:
            del names[drop]
        if order is not None:
            names = [names[k] for k in order]
    else:
        names = [s.section_type for s in specs]
    pages = list(exp.pages)
    pages[page_i] = page.model_copy(update={"section_specs": specs, "sections": names})
    return exp.model_copy(update={"pages": pages})


def _review_reason(reason: str) -> str:
    return {"bad tone": "невідомий фон секції", "presentation not applicable": "ця секція не має карток",
            "hero scene only for the first section": "композицію можна змінити тільки першому екрану",
            "heading must be shorter, factual and without new numbers": "заголовок має стати коротшим без нових фактів",
            "body must be shorter, factual and without new numbers": "текст має стати коротшим без нових фактів",
            }.get(reason, "значення не підходить для цієї секції")


def _apply_site(exp: ExperienceSpec, op: EditOp) -> tuple[ExperienceSpec | None, str]:
    v = op.value.strip()
    ds = exp.design_system
    if op.op == "set_header_style":
        if v not in HEADER_STYLES:
            return None, "невідомий стиль шапки"
        return exp.model_copy(update={"chrome_overrides": {**exp.chrome_overrides, "header_style": v}}), ""
    if op.op == "set_footer_style":
        if v not in FOOTER_STYLES:
            return None, "невідомий стиль підвалу"
        return exp.model_copy(update={"chrome_overrides": {**exp.chrome_overrides, "footer_style": v}}), ""
    if op.op == "set_color":
        if op.field not in COLORS or not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            return None, "колір має бути у форматі #RRGGBB для primary/accent/background/surface/text/muted"
        candidate = ds.model_copy(update={op.field: v.upper()})
        try:
            candidate = accessible_design_palette(candidate)
        except ValueError:
            return None, "з цим кольором текст стане нечитабельним"
    elif op.op == "set_font":
        font = FONTS.get(" ".join(v.split()).casefold())
        if op.field not in {"heading", "body"} or font is None:
            return None, "цей шрифт не має кирилиці або не підтримується"
        if op.field == "body" and font in CYRILLIC_SERIF and font not in {"Lora", "PT Serif", "Literata", "Spectral",
                                                                         "Source Serif 4", "IBM Plex Serif",
                                                                         "Noto Serif", "Merriweather"}:
            return None, "декоративний шрифт погано читається в основному тексті"
        candidate = ds.model_copy(update={f"{op.field}_font": font})
    elif op.op == "set_radius":
        if not v.isdigit() or not 0 <= int(v) <= 40:
            return None, "заокруглення має бути від 0 до 40"
        candidate = ds.model_copy(update={"radius": int(v)})
    else:
        return None, "непідтримувана дія"
    if candidate == ds:
        return None, "вже так і є"
    return exp.model_copy(update={"design_system": candidate, "design_locked": True}), ""


def _issue_keys(exp: ExperienceSpec) -> set[tuple[str, str]]:
    return {(i.code, i.page) for i in audit_experience(exp)}


def _move_target(value: str, i: int) -> int | None:
    v = value.strip()
    return i - 1 if v == "up" else i + 1 if v == "down" else int(v) - 1 if v.isdigit() else None


def apply_edit_plan(experience: ExperienceSpec, plan: EditPlan, instruction: str
                    ) -> tuple[ExperienceSpec, list[dict[str, Any]], list[dict[str, Any]]]:
    """Sequential, all-pure. Each operation must keep the editorial gate clean.

    Section indices always refer to the site *as the owner saw it* (the
    outline); after a move/remove later operations are re-targeted.
    """
    current = experience
    applied: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    where: dict[str, list[int | None]] = {p.page_slug: list(range(len(p.section_specs))) for p in experience.pages}
    for original in plan.operations[:MAX_OPS]:
        op = original
        mapping = where.get(original.page_slug)
        if original.op not in SITE_OPS and mapping is not None and 0 <= original.section_index < len(mapping):
            cur = mapping[original.section_index]
            if cur is None:
                rejected.append({**original.model_dump(), "label": describe(original, experience),
                                 "reason": "цю секцію вже прибрано"})
                continue
            if original.op == "move_section" and original.value.strip().isdigit():
                op = original  # an absolute target position is already in the current order
            op = op.model_copy(update={"section_index": cur})
        before_issues = _issue_keys(current)
        new, reason = _apply_one(current, op, instruction)
        if new is not None and not reason:
            fresh = _issue_keys(new) - before_issues
            if fresh:
                new, reason = None, "текст не пройшов редакторську перевірку (" + ", ".join(sorted(c for c, _ in fresh)) + ")"
        entry = {**original.model_dump(), "label": describe(op, current)}
        if new is None:
            rejected.append({**entry, "reason": reason})
            continue
        applied.append(entry)
        current = new
        if mapping is not None and op.op == "remove_section":
            i = op.section_index
            where[op.page_slug] = [None if m == i else (m - 1 if m is not None and m > i else m) for m in mapping]
        elif mapping is not None and op.op == "move_section":
            i, j = op.section_index, _move_target(op.value, op.section_index)
            order = list(range(sum(m is not None for m in mapping)))
            order.insert(j, order.pop(i))
            new_of_old = {old: n for n, old in enumerate(order)}
            where[op.page_slug] = [None if m is None else new_of_old[m] for m in mapping]
    return current, applied, rejected


TONES = {"default": "основний", "soft": "м'який тонований", "accent": "акцентний", "dark": "темний"}
WORDS = {"grid": "сітка", "bento": "бенто", "list": "список", "timeline": "таймлайн", "calm": "спокійний",
         "balanced": "збалансований", "dramatic": "виразний", "compact": "компактні", "normal": "звичайні",
         "airy": "просторі", "start": "ліворуч", "left": "ліворуч", "center": "по центру", "up": "вище",
         "down": "нижче", "standard": "звичайна", "tall": "висока", "fullscreen": "на весь екран",
         "solid": "звичайна", "overlay": "прозора поверх першого екрана", "centered": "по центру",
         "pill": "плаваюча капсула", "editorial": "редакційний", "dark": "темний", "minimal": "мінімальний",
         "cinematic": "кінематографічна", "collage": "колаж", "poster": "постер", "typographic": "типографічна"}


def describe(op: EditOp, exp: ExperienceSpec) -> str:
    """Ukrainian, human-readable label for the WordPress report."""
    page = next((p for p in exp.pages if p.page_slug == op.page_slug), None)
    where = ""
    if op.op not in SITE_OPS and page is not None:
        name = page.page_name or op.page_slug
        if 0 <= op.section_index < len(page.section_specs):
            s = page.section_specs[op.section_index]
            where = f"{name} · секція {op.section_index + 1} ({'Hero' if op.section_index == 0 else s.section_type}): "
        else:
            where = f"{name}: "
    v = op.value.strip()
    label = {
        "set_tone": f"фон → {TONES.get(v, v)}", "set_presentation": f"картки → {WORDS.get(v, v)}",
        "set_emphasis": f"заголовок → {WORDS.get(v, v)}", "set_spacing": f"відступи → {WORDS.get(v, v)}",
        "set_alignment": f"вирівнювання → {WORDS.get(v, v)}", "set_columns": f"колонок → {v}",
        "set_hero_scene": f"композиція → {WORDS.get(v, v)}", "set_hero_height": f"висота → {WORDS.get(v, v)}",
        "shorten_heading": f"коротший заголовок «{v[:60]}»", "shorten_body": "коротший текст",
        "rewrite_heading": f"заголовок → «{v[:70]}»", "rewrite_body": f"текст → «{v[:70]}{'…' if len(v) > 70 else ''}»",
        "rewrite_eyebrow": f"надпис над заголовком → «{v[:40]}»", "set_cta_label": f"кнопка → «{v[:32]}»",
        "move_section": f"переміщено {WORDS.get(v, 'на позицію ' + v)}", "remove_section": "секцію прибрано",
        "set_color": f"колір {op.field} → {v.upper()}", "set_font": f"шрифт {'заголовків' if op.field == 'heading' else 'тексту'} → {v}",
        "set_radius": f"заокруглення → {v}px", "set_header_style": f"шапка → {WORDS.get(v, v)}",
        "set_footer_style": f"підвал → {WORDS.get(v, v)}",
    }.get(op.op, op.op)
    return where + label


# ---------------------------------------------------------------- recompiling only what changed


def _strip_ids(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _strip_ids(v) for k, v in node.items() if k != "id"}
    if isinstance(node, list):
        return [_strip_ids(x) for x in node]
    return node


def edit_actions(app_spec: Any, before: ExperienceSpec, after: ExperienceSpec, snapshot: Any, renderer: str,
                 user_request: str, edit_id: str) -> tuple[list[Any], list[str], bool]:
    """Compile both versions against the *same* current snapshot and emit
    in-place updates only for pages whose output changed, plus the site design
    when tokens/chrome changed. Returns (actions, changed slugs, design changed)."""
    from .agents.runtime import compile_build_plan
    from .models import BuildAction
    old = compile_build_plan(app_spec, before, snapshot, renderer, user_request=user_request)
    new = compile_build_plan(app_spec, after, snapshot, renderer, user_request=user_request)

    def pages(plan: Any) -> dict[str, Any]:
        return {a.parameters["slug"]: a for a in plan.actions if a.ability == "thesis-ai-bridge/elementor-ensure-draft-page"}

    def design(plan: Any) -> Any:
        return next((a for a in plan.actions if a.ability == "thesis-ai-bridge/apply-site-design"), None)

    actions, changed = [], []
    old_pages, new_pages = pages(old), pages(new)
    for slug, action in new_pages.items():
        previous = old_pages.get(slug)
        if previous is not None and _strip_ids(previous.parameters["elements"]) == _strip_ids(action.parameters["elements"]):
            continue
        changed.append(slug)
        actions.append(BuildAction(
            ability="thesis-ai-bridge/elementor-apply-page-edit",
            parameters={"title": action.parameters["title"], "slug": slug, "elements": action.parameters["elements"],
                        "settings": action.parameters["settings"], "edit_id": edit_id},
            rationale=f"Owner edit by words: update the AI page /{slug}/ in place (undo copy kept)"))
    new_design, old_design = design(new), design(old)
    design_changed = bool(new_design and (old_design is None or new_design.parameters != old_design.parameters))
    if design_changed:
        actions.append(new_design)
    return actions, changed, design_changed


def bridge_supports_edits(bridge_contract: dict[str, Any]) -> bool:
    try:
        return int(bridge_contract.get("site_edits", 0)) >= 1
    except (TypeError, ValueError):
        return False


def design_tokens(ds: DesignSystem) -> dict[str, Any]:
    return {k: getattr(ds, k) for k in (*COLORS, "heading_font", "body_font", "radius")}


# ---------------------------------------------------------------- orchestration

SEVERE = {"horizontal_overflow", "clipped_heading", "h1_count"}


async def measured_check(before: ExperienceSpec, after: ExperienceSpec, slugs: list[str], media: list[dict[str, Any]],
                         product_names: list[str], *, offline: bool = False) -> dict[str, Any]:
    """Zero-token: render changed pages before/after and compare measured defects."""
    from collections import Counter
    from .visual_review import VisualReviewUnavailable, _page_html, capture_page, objective_problems
    report: dict[str, Any] = {"status": "done", "pages": {}, "new_severe": [], "new_warnings": []}
    for slug in slugs[:2]:
        if not any(p.page_slug == slug for p in before.pages):
            continue
        try:
            caps = []
            for exp in (before, after):
                caps.append(await capture_page(_page_html(exp, slug, media, product_names, {}), offline=offline, max_tiles=1))
        except VisualReviewUnavailable as exc:
            return {"status": "unavailable", "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 - never fail the edit here
            return {"status": "unavailable", "reason": f"render failed ({type(exc).__name__})"}
        old = Counter(p["code"] for p in objective_problems(caps[0]))
        new = Counter(p["code"] for p in objective_problems(caps[1]))
        grown = sorted(code for code in new if new[code] > old.get(code, 0))
        report["pages"][slug] = {"before": sorted(old.elements()), "after": sorted(new.elements())}
        report["new_severe"] += [f"{slug}: {c}" for c in grown if c in SEVERE]
        report["new_warnings"] += [f"{slug}: {c}" for c in grown if c not in SEVERE]
    return report


async def run_edit(base: dict[str, Any], instruction: str, snapshot: Any, *, settings: Any, edit_id: str,
                   base_job_id: str, progress: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Returns a full plan bundle (same shape as a build) with only edit actions."""
    import asyncio
    import uuid
    from .agents.runtime import make_agent_runtime, safe_demo_products
    from .models import ApplicationSpec
    from .pull_workflow import PullPlanningWorkflow

    async def report(stage: str, pct: int, detail: str) -> None:
        if progress is not None:
            value = progress(stage, pct, detail)
            if hasattr(value, "__await__"):
                await value

    renderer = str(base.get("renderer", "elementor"))
    if renderer not in {"elementor", "auto"}:
        raise RuntimeError("Правки словами працюють лише для сайтів на Elementor.")
    if not bridge_supports_edits(snapshot.bridge_contract):
        raise RuntimeError("Оновіть плагін WordPress Bridge до v0.16.0, щоб застосовувати правки словами.")
    app_spec = ApplicationSpec.model_validate(base["application_spec"])
    before = ExperienceSpec.model_validate(base["experience_spec"])
    outline = site_outline(before)
    usage = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0}
    interpreter = "rules"
    warnings: list[str] = []
    await report("edit_interpret", 20, "Розбираємо правку")
    plan: EditPlan | None = None
    if settings.resolved_agent_mode == "openai" and settings.openai_api_key:
        try:
            plan, used = await asyncio.wait_for(openai_interpret(
                instruction, outline, api_key=settings.openai_api_key, model=settings.model_router["design"]), 75)
            interpreter = "ai"
            usage.update(requests=1, input_tokens=used["input_tokens"], output_tokens=used["output_tokens"],
                         total_tokens=used["input_tokens"] + used["output_tokens"])
        except Exception as exc:  # noqa: BLE001 - deterministic fallback
            warnings.append(f"AI-інтерпретатор недоступний ({type(exc).__name__}); використано вбудовані правила.")
    if plan is None or (not plan.operations and not plan.unsupported):
        plan = heuristic_interpret(instruction, outline)
        interpreter = "rules" if interpreter != "ai" or not plan.operations else interpreter

    await report("edit_apply", 45, "Застосовуємо безпечні зміни")
    after, applied, rejected = apply_edit_plan(before, plan, instruction)
    product_names = safe_demo_products(str(base.get("user_request", "")))
    actions, changed, design_changed = ([], [], False)
    visual: dict[str, Any] = {"status": "skipped", "reason": "no changes"}
    if applied:
        actions, changed, design_changed = edit_actions(app_spec, before, after, snapshot, renderer,
                                                        str(base.get("user_request", "")), edit_id)
        if changed and settings.enable_visual_qa:
            await report("edit_visual_check", 65, "Перевіряємо, що сторінка не зламалась")
            try:
                visual = await asyncio.wait_for(measured_check(before, after, changed, list(snapshot.media), product_names), 120)
            except asyncio.TimeoutError:
                visual = {"status": "unavailable", "reason": "timeout"}
            if visual.get("new_severe"):
                rejected = rejected + [{**a, "reason": "після правки з'явився дефект верстки: " + ", ".join(visual["new_severe"])}
                                       for a in applied]
                applied, actions, changed, design_changed, after = [], [], [], False, before
        elif changed:
            visual = {"status": "skipped", "reason": "ENABLE_VISUAL_QA=false"}
    planner = PullPlanningWorkflow(settings, make_agent_runtime("mock", settings.openai_model))
    gated = planner._gate_actions(actions)
    if gated["blocked"]:
        raise RuntimeError("Policy blocked an edit action: " + str(gated["blocked"][0]["policy"].get("reason", "")))
    await report("ready", 100, "Правка готова")
    edit = {
        "edit_id": edit_id, "base_job_id": base_job_id, "instruction": instruction, "interpreter": interpreter,
        "summary": plan.summary, "applied": applied, "rejected": rejected, "unsupported": plan.unsupported,
        "pages_changed": changed, "design_changed": design_changed, "visual_check": visual, "warnings": warnings,
        "design_before": design_tokens(before.design_system), "design_after": design_tokens(after.design_system),
    }
    from .models import BuildPlan
    return {
        **{k: v for k, v in base.items() if k not in {"visual_review", "media_recompiled_job_id"}},
        "plan_id": str(uuid.uuid4()),
        "kind": "edit",
        "site_snapshot": snapshot.model_dump(mode="json"),
        "experience_spec": after.model_dump(mode="json"),
        "build_plan": BuildPlan(actions=actions).model_dump(mode="json"),
        "approved_actions": gated["allowed"], "pending_actions": gated["pending"], "blocked_actions": [],
        "edit": edit,
        "usage": usage,
        "budget": {},
        "agent_mode": settings.resolved_agent_mode,
    }
