"""v0.18 taste library: curated art-direction knowledge for the Creative Director.

Before v0.18 the design agent only received skill *names*. A model that is told
only what it must not do picks the safest average, which reads as a template.
This module gives it positive, opinionated knowledge instead:

* ART_DIRECTIONS - ten reviewed directions, each with Cyrillic-safe type pairs,
  a palette, a rhythm, one signature move and its own anti-patterns;
* NICHES / MOODS - which directions suit a business or an owner-chosen mood;
* COPY_RULES / TEMPLATE_TELLS - how to write and what makes a site look generated.

Everything here is static data reviewed in code. The model develops a direction,
it does not receive a template, and nothing here is executable.
Only the selected direction's playbook is sent with page calls (token economy).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .models import DesignSystem


@dataclass(frozen=True)
class ArtDirection:
    id: str
    name: str                      # Ukrainian label shown to the site owner
    essence: str                   # one line: the feeling
    heading_font: str
    body_font: str
    palette: dict[str, str]
    radius: int
    spacing: int                   # base vertical rhythm, px
    container: int
    hero_scenes: tuple[str, ...]
    presentations: tuple[str, ...]  # preferred card presentations, in order
    tones: tuple[str, ...]          # preferred band rhythm after the hero
    emphasis: str                   # default heading emphasis
    motifs: tuple[str, ...]
    alignment: str
    signature: str                  # the one move this site must visibly make
    composition: tuple[str, ...]
    voice: str
    avoid: tuple[str, ...] = field(default_factory=tuple)


ART_DIRECTIONS: dict[str, ArtDirection] = {d.id: d for d in (
    ArtDirection(
        id="editorial_luxury", name="Редакційна розкіш",
        essence="A printed luxury magazine: large serif type, hairline rules, calm ivory paper.",
        heading_font="Cormorant Garamond", body_font="Manrope",
        palette={"primary": "#2A1F18", "accent": "#9A7440", "background": "#F7F2EA",
                 "surface": "#EFE6D8", "text": "#1B1612", "muted": "#6B5C4F"},
        radius=2, spacing=120, container=1280,
        hero_scenes=("editorial", "poster"), presentations=("list", "bento", "grid"),
        tones=("default", "soft", "default", "dark"), emphasis="dramatic",
        motifs=("lines", "frame"), alignment="start",
        signature="A very large serif headline whose last word is set in accent italic, then a numbered editorial list with hairline rules.",
        composition=("asymmetric offset columns with generous margins", "one statement section as a full-width typographic pause",
                     "numbers as typography (01, 02) instead of icons"),
        voice="Quiet confidence. Short, sensory sentences. Name materials, rituals and details; never shout.",
        avoid=("rounded pill cards", "bright gradients", "icon grids", "more than one accent colour", "exclamation marks"),
    ),
    ArtDirection(
        id="warm_craft", name="Тепле ремесло",
        essence="Handmade warmth: cream paper, terracotta, a story told step by step.",
        heading_font="Lora", body_font="Nunito Sans",
        palette={"primary": "#4A3527", "accent": "#B0532C", "background": "#FBF6EE",
                 "surface": "#F2E6D6", "text": "#2B2018", "muted": "#6E5A4A"},
        radius=14, spacing=96, container=1200,
        hero_scenes=("editorial", "collage", "typographic"), presentations=("timeline", "bento", "grid"),
        tones=("soft", "default", "soft", "accent"), emphasis="balanced",
        motifs=("halo", "frame"), alignment="start",
        signature="A process timeline that tells how the thing is made or served, in the owner's own steps.",
        composition=("split rows that alternate text and image sides", "soft tinted bands, never cold white",
                     "one warm accent band before the final CTA"),
        voice="Like the owner talking at the counter: friendly, specific, a little personal; concrete verbs (печемо, обсмажуємо, збираємо).",
        avoid=("cold blue", "corporate phrases", "pure black", "sharp 0px corners"),
    ),
    ArtDirection(
        id="clinical_calm", name="Спокійна клініка",
        essence="Calm, clean, reassuring: air, soft teal, every step explained.",
        heading_font="Manrope", body_font="Inter",
        palette={"primary": "#0F4C5C", "accent": "#2E8F84", "background": "#FFFFFF",
                 "surface": "#EEF5F6", "text": "#0E2430", "muted": "#4F6470"},
        radius=18, spacing=104, container=1180,
        hero_scenes=("cinematic", "editorial", "typographic"), presentations=("timeline", "grid", "list"),
        tones=("default", "soft", "default", "soft"), emphasis="calm",
        motifs=("halo", "none"), alignment="start",
        signature="A 'first visit step by step' timeline plus an FAQ that answers real fears in plain words.",
        composition=("wide margins and short line length", "soft tints only; a dark band at most once, for the final CTA",
                     "one primary action repeated consistently"),
        voice="Gentle and exact. Explain what will happen, remove fear, no hype, no promises of results.",
        avoid=("dramatic italic headings", "aggressive sales copy", "many dark bands", "stock smile clichés"),
    ),
    ArtDirection(
        id="bold_brutal", name="Сміливий контраст",
        essence="A poster wall: huge grotesk type, hard black and off-white bands, one loud colour.",
        heading_font="Unbounded", body_font="Inter",
        palette={"primary": "#111111", "accent": "#E4471B", "background": "#F3F0E9",
                 "surface": "#E6E1D6", "text": "#0B0B0B", "muted": "#4A4743"},
        radius=0, spacing=112, container=1320,
        hero_scenes=("poster", "typographic"), presentations=("grid", "list", "bento"),
        tones=("dark", "default", "accent", "default"), emphasis="dramatic",
        motifs=("lines", "frame"), alignment="start",
        signature="A typographic poster hero and hard alternating dark/light bands with visible rules between cards.",
        composition=("left-aligned, edge-to-edge type", "strict grid with visible rules", "few words, very large"),
        voice="Direct and short. Statements, not explanations. Strong verbs, no softeners.",
        avoid=("soft shadows", "pastel tints", "halos and glows", "centring everything", "long paragraphs"),
    ),
    ArtDirection(
        id="nordic_minimal", name="Північний мінімалізм",
        essence="Scandinavian restraint: strict grid, sage and stone, a lot of quiet air.",
        heading_font="Jost", body_font="Inter",
        palette={"primary": "#22313F", "accent": "#5E7F72", "background": "#FAFAF7",
                 "surface": "#EDECE6", "text": "#1C2630", "muted": "#5B6670"},
        radius=6, spacing=112, container=1200,
        hero_scenes=("editorial", "typographic", "cinematic"), presentations=("list", "grid", "timeline"),
        tones=("default", "default", "soft", "default"), emphasis="calm",
        motifs=("none", "lines"), alignment="start",
        signature="Offset compositions on a strict grid with small eyebrows and very calm, precise headlines.",
        composition=("offset text blocks, never centred stacks", "two colours plus neutrals", "airy spacing over decoration"),
        voice="Plain, precise, unhurried. Facts the owner gave, said simply.",
        avoid=("more than two colours", "dramatic italic", "busy bento grids", "decorative motifs everywhere"),
    ),
    ArtDirection(
        id="night_premium", name="Вечірній преміум",
        essence="Evening luxury: deep ink bands, warm gold rules, cinematic photography.",
        heading_font="Cormorant Garamond", body_font="Montserrat",
        palette={"primary": "#14110F", "accent": "#B08A46", "background": "#F5F1EA",
                 "surface": "#E9E2D6", "text": "#15120F", "muted": "#5F574E"},
        radius=4, spacing=120, container=1280,
        hero_scenes=("cinematic", "editorial"), presentations=("bento", "list", "grid"),
        tones=("dark", "default", "dark", "soft"), emphasis="dramatic",
        motifs=("frame", "lines"), alignment="start",
        signature="A cinematic full-width hero and dark ink bands for about 40% of the page, framed by thin gold rules.",
        composition=("alternate dark and ivory bands", "big imagery, small precise text", "a final dark CTA"),
        voice="Evocative and exclusive but factual: atmosphere, ritual, occasion.",
        avoid=("bright saturated colours", "playful rounded shapes", "dense text", "cheap urgency"),
    ),
    ArtDirection(
        id="playful_fresh", name="Свіжа енергія",
        essence="Friendly energy: rounded bento, coral and ink, short punchy lines.",
        heading_font="Rubik", body_font="Nunito",
        palette={"primary": "#2B2D7C", "accent": "#E8553A", "background": "#FFFDF7",
                 "surface": "#FFF0D9", "text": "#1E1F4A", "muted": "#55577A"},
        radius=24, spacing=96, container=1200,
        hero_scenes=("collage", "poster", "typographic"), presentations=("bento", "grid", "timeline"),
        tones=("soft", "accent", "default", "soft"), emphasis="balanced",
        motifs=("halo", "gradient"), alignment="start",
        signature="A bento grid with one big leading card and an accent-coloured band in the middle of the page.",
        composition=("rounded cards of different sizes", "one accent band", "short sections, quick rhythm"),
        voice="Warm, upbeat, conversational; short sentences; speaks to 'ти' only if the owner does.",
        avoid=("luxury serif tone", "long paragraphs", "grey on grey", "corporate jargon"),
    ),
    ArtDirection(
        id="trusted_expert", name="Надійний експерт",
        essence="Quiet authority: navy and parchment, a serif of record, clear principles.",
        heading_font="Playfair Display", body_font="IBM Plex Sans",
        palette={"primary": "#1F2A44", "accent": "#8A6A30", "background": "#FFFFFF",
                 "surface": "#F3F1EC", "text": "#141B2D", "muted": "#545B6B"},
        radius=4, spacing=104, container=1180,
        hero_scenes=("editorial", "typographic"), presentations=("list", "timeline", "grid"),
        tones=("default", "soft", "default", "dark"), emphasis="balanced",
        motifs=("lines", "none"), alignment="start",
        signature="A statement section stating one working principle, and practice areas as a numbered list, not icon cards.",
        composition=("left-aligned, document-like hierarchy", "numbered lists and timelines", "one restrained dark band"),
        voice="Measured and precise; explain the process and what the client receives; no superlatives.",
        avoid=("playful shapes", "gradients", "exclamation marks", "promised outcomes"),
    ),
    ArtDirection(
        id="natural_organic", name="Природна м'якість",
        essence="Soft and natural: sage, clay, rounded forms, gentle light.",
        heading_font="Cormorant Infant", body_font="Raleway",
        palette={"primary": "#3E4F3A", "accent": "#A4664D", "background": "#F6F3EE",
                 "surface": "#E7ECE2", "text": "#26301F", "muted": "#5C6656"},
        radius=28, spacing=108, container=1180,
        hero_scenes=("editorial", "collage", "cinematic"), presentations=("bento", "list", "grid"),
        tones=("soft", "default", "soft", "accent"), emphasis="balanced",
        motifs=("halo", "frame"), alignment="center",
        signature="A centred statement section on a sage band and portrait-ratio imagery with very soft rounded corners.",
        composition=("rounded portrait media", "centred quiet statements between left-aligned content", "soft tints"),
        voice="Calm, caring, sensory; describe how the visitor will feel and what the ritual is.",
        avoid=("hard black", "square brutal grids", "neon colours", "technical jargon"),
    ),
    ArtDirection(
        id="tech_precise", name="Технологічна точність",
        essence="Precise and modern: cool stone, one burnt-orange signal, modular bento.",
        heading_font="Manrope", body_font="IBM Plex Sans",
        palette={"primary": "#111827", "accent": "#C2410C", "background": "#F7F8FA",
                 "surface": "#ECEFF4", "text": "#0F1522", "muted": "#4B5565"},
        radius=10, spacing=100, container=1240,
        hero_scenes=("typographic", "editorial", "poster"), presentations=("bento", "timeline", "list"),
        tones=("default", "soft", "dark", "default"), emphasis="balanced",
        motifs=("lines", "frame"), alignment="start",
        signature="A bento grid with one leading capability card and index numbers as small accent details.",
        composition=("modular cards with clear hierarchy", "index accents (01/02) instead of icons", "a dark band for the core offer"),
        voice="Clear and concrete: what it does, for whom, how it works. No buzzwords.",
        avoid=("purple-blue gradients", "'innovative solutions'", "fake metrics", "floating 3D blobs"),
    ),
)}


# (keywords, preferred direction ids). The first match wins; mood words win over niches.
MOODS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("редакційн", "журнал", "editorial", "magazine"), ("editorial_luxury", "nordic_minimal")),
    (("темн", "вечір", "нічн", "dark"), ("night_premium", "editorial_luxury")),
    (("теплий преміальн", "тепл", "затишн", "cozy", "warm"), ("warm_craft", "editorial_luxury")),
    (("мінімал", "minimal", "скандинав"), ("nordic_minimal", "clinical_calm")),
    (("сміл", "яскрав", "контраст", "bold", "brutal"), ("bold_brutal", "playful_fresh")),
    (("природн", "світл", "ніжн", "natural", "organic"), ("natural_organic", "nordic_minimal")),
    (("розкіш", "преміум", "luxury", "premium", "елегант"), ("editorial_luxury", "night_premium")),
    (("солідн", "стриман", "серйозн"), ("trusted_expert", "nordic_minimal")),
    (("повітрян", "легк"), ("nordic_minimal", "natural_organic")),
)

NICHES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("шоколад", "цукерк", "кондитер", "десерт", "ювелір", "jewel", "вино", "винн", "парфум"),
     ("editorial_luxury", "night_premium", "warm_craft")),
    (("стомат", "клінік", "лікар", "медич", "dental", "clinic", "ветерин", "психолог"),
     ("clinical_calm", "nordic_minimal", "trusted_expert")),
    (("юрист", "юридич", "адвокат", "нотар", "бухгалт", "консалт", "фінанс", "law", "аудит", "страхов"),
     ("trusted_expert", "editorial_luxury", "nordic_minimal")),
    (("готел", "hotel", "коктейл", "бар ", "ресторан", "lounge", "кальян"),
     ("night_premium", "editorial_luxury", "warm_craft")),
    (("кав'яр", "кава", "кави", "кавов", "coffee", "пекар", "bakery", "кафе", "піц", "бістро", "сніданк", "випічк", "хліб"),
     ("warm_craft", "editorial_luxury", "playful_fresh")),
    (("фотограф", "photo", "агенц", "архітект", "дизайн-студ", "студія дизайну", "галере", "art"),
     ("bold_brutal", "editorial_luxury", "nordic_minimal")),
    (("салон", "beauty", "краси", "spa", "спа", "йога", "йоги", "масаж", "квіт", "косметик", "wellness", "манікюр"),
     ("natural_organic", "editorial_luxury", "nordic_minimal")),
    (("одяг", "fashion", "взутт", "аксесуар"), ("editorial_luxury", "bold_brutal", "nordic_minimal")),
    (("it", "айті", "saas", "стартап", "розробк", "програм", "tech", "автосервіс", "сервіс авто", "електрон"),
     ("tech_precise", "bold_brutal", "nordic_minimal")),
    (("дитяч", "дітей", "kids", "школ", "курс", "навчан", "academy", "академі", "англійськ"),
     ("playful_fresh", "warm_craft", "nordic_minimal")),
    (("меблі", "інтер'єр", "інтерєр", "ремонт", "будів", "декор"), ("nordic_minimal", "bold_brutal", "warm_craft")),
    (("ферм", "екологіч", "еко-", "мед ", "сироварн", "чай", "чайн"), ("warm_craft", "natural_organic", "editorial_luxury")),
)
DEFAULT_DIRECTIONS = ("nordic_minimal", "editorial_luxury", "warm_craft")


COPY_RULES: tuple[str, ...] = (
    "Hero H1 is a specific promise or picture from the visitor's world, never just the business category "
    "(not 'Стоматологічна клініка', but what the visitor gets or feels).",
    "Use concrete nouns and verbs from the brief: the actual products, place, ritual, process. One idea per headline.",
    "Vary rhythm: a short sentence after a longer one. Headlines under 9 words; bodies 1-3 sentences.",
    "Every CTA says what happens next ('Забронювати столик', 'Обрати набір'); never the same CTA label twice on a page.",
    "Eyebrows are 1-3 words that add meaning, not a repeat of the headline or the page name.",
    "Write in the direction's voice consistently on every page.",
)

TEMPLATE_TELLS: tuple[str, ...] = (
    "the same card presentation or the same band tone in two consecutive sections",
    "three identical icon cards as the answer to every section",
    "every section centred, or every section the same width and spacing",
    "generic phrases: 'якість і надійність', 'індивідуальний підхід', 'команда професіоналів', "
    "'інноваційні рішення', 'широкий асортимент', 'ми цінуємо кожного клієнта', 'найкращий сервіс'",
    "a hero headline that only names the category, or 'Ласкаво просимо'",
    "purple-blue gradients, emoji, exclamation marks, fake urgency",
    "more than one statement section; FAQ, CTA and contact all styled identically in a row",
)

# Phrases measured in generated copy (casefolded substrings) for the taste report.
CLICHE_PHRASES: tuple[str, ...] = (
    "якість і надійність", "якість та надійність", "індивідуальний підхід", "команда професіоналів",
    "інноваційні рішення", "широкий асортимент", "цінуємо кожного клієнта", "найкращий сервіс",
    "ласкаво просимо", "високий рівень сервісу", "ми працюємо для вас", "максимальний комфорт",
)


def get(direction_id: str | None) -> ArtDirection | None:
    return ART_DIRECTIONS.get((direction_id or "").strip())


def _matches(text: str, table) -> list[str]:
    padded = f" {text} "
    out: list[str] = []
    for keys, ids in table:
        if any(re.search(r"(?<!\w)" + re.escape(k.strip()) + r"(?!\w)", padded) if len(k.strip()) <= 3
               else k in padded for k in keys):
            out.extend(i for i in ids if i not in out)
    return out


def suggest_directions(text: str, *, limit: int = 3) -> list[str]:
    """Direction ids that fit an owner's request: chosen mood first, then niche, then defaults."""
    low = (text or "").casefold()
    ordered: list[str] = []
    for source in (_matches(low, MOODS), _matches(low, NICHES), list(DEFAULT_DIRECTIONS)):
        for item in source:
            if item not in ordered:
                ordered.append(item)
    return ordered[:limit]


def option_card(direction_id: str) -> dict[str, Any]:
    d = ART_DIRECTIONS[direction_id]
    return {"id": d.id, "name": d.name, "essence": d.essence, "signature": d.signature,
            "fonts": f"{d.heading_font} / {d.body_font}"}


def playbook(direction_id: str | None) -> dict[str, Any] | None:
    """Compact, model-facing playbook for ONE direction (sent with each page call)."""
    d = get(direction_id)
    if d is None:
        return None
    return {
        "id": d.id, "name": d.name, "essence": d.essence, "signature_move": d.signature,
        "fonts": {"heading": d.heading_font, "body": d.body_font},
        "palette": d.palette, "radius": d.radius,
        "prefer": {"hero_scene": list(d.hero_scenes), "card_presentation": list(d.presentations),
                   "band_rhythm_after_hero": list(d.tones), "heading_emphasis": d.emphasis,
                   "motif": list(d.motifs), "content_alignment": d.alignment,
                   "vertical_space": d.spacing},
        "composition": list(d.composition), "voice": d.voice, "avoid": list(d.avoid),
    }


def taste_brief() -> dict[str, Any]:
    """Site-independent writing and anti-template rules."""
    return {"copy_rules": list(COPY_RULES), "template_tells_to_avoid": list(TEMPLATE_TELLS)}


def design_system_for(direction_id: str | None, base: DesignSystem | None = None) -> DesignSystem:
    d = get(direction_id)
    base = base or DesignSystem()
    if d is None:
        return base
    return base.model_copy(update={**d.palette, "heading_font": d.heading_font, "body_font": d.body_font,
                                   "radius": d.radius, "section_spacing": d.spacing, "container_width": d.container})


def resolve(selected: str | None, request_text: str) -> str:
    """The AI's library choice if valid, otherwise the best fit for the request."""
    if get(selected):
        return str(selected).strip()
    return suggest_directions(request_text, limit=1)[0]


_CARD_KINDS = {"services", "benefits", "trust", "team", "process", "faq", "products", "stats"}


def apply_rhythm(experience, direction_id: str | None):
    """Layout-only taste fixes; never touches copy or facts.

    * two consecutive card sections never share one presentation;
    * three consecutive bands never share one tone (the middle one is varied).
    Returns (experience, list of applied changes).
    """
    d = get(direction_id)
    spec = experience.generative_design
    if d is None or spec is None:
        return experience, []
    layouts = {p.page_slug: p for p in spec.page_layouts}
    changes: list[dict[str, Any]] = []
    new_pages = []
    new_layouts = []
    for page in experience.pages:
        layout = layouts.get(page.page_slug)
        specs = list(page.section_specs)
        by_index = {s.section_index: s for s in (layout.sections if layout else [])}
        prev_pres = None
        for i, sec in enumerate(specs):
            lay = by_index.get(i)
            if lay is None or sec.section_type not in _CARD_KINDS or len(sec.items) < 2:
                prev_pres = None
                continue
            if prev_pres is not None and lay.card_presentation == prev_pres:
                choice = next((p for p in d.presentations if p != prev_pres), "list" if prev_pres != "list" else "grid")
                by_index[i] = lay.model_copy(update={"card_presentation": choice})
                changes.append({"page": page.page_slug, "section_index": i, "op": "set_presentation", "value": choice})
            prev_pres = by_index[i].card_presentation
        for i in range(1, len(specs) - 1):
            a, b, c = specs[i - 1].style_variant, specs[i].style_variant, specs[i + 1].style_variant
            if a == b == c:
                alt = "soft" if b != "soft" else "default"
                specs[i] = specs[i].model_copy(update={"style_variant": alt})
                changes.append({"page": page.page_slug, "section_index": i, "op": "set_tone", "value": alt})
        new_pages.append(page.model_copy(update={"section_specs": specs}))
        if layout:
            new_layouts.append(layout.model_copy(update={"sections": [by_index[k] for k in sorted(by_index)]}))
    if not changes:
        return experience, []
    others = [l for l in spec.page_layouts if l.page_slug not in {p.page_slug for p in experience.pages}]
    return experience.model_copy(update={
        "pages": new_pages,
        "generative_design": spec.model_copy(update={"page_layouts": new_layouts + others}),
    }), changes


def taste_report(experience) -> dict[str, Any]:
    """Measured template tells in the finished spec (reported, shown to the critic)."""
    found: list[dict[str, Any]] = []
    for page in experience.pages:
        for i, sec in enumerate(page.section_specs):
            text = " ".join([sec.heading or "", sec.body or "", *sec.items]).casefold()
            for phrase in CLICHE_PHRASES:
                if phrase in text:
                    found.append({"page": page.page_slug, "section_index": i, "phrase": phrase})
    statements = {p.page_slug: sum(1 for s in p.section_specs if s.section_type == "statement") for p in experience.pages}
    return {"cliches": found[:20], "pages_with_multiple_statements": [k for k, v in statements.items() if v > 1]}


def label(direction_id: str | None) -> dict[str, str] | None:
    d = get(direction_id)
    return {"id": d.id, "name": d.name} if d else None


def critic_brief(direction_id: str | None) -> dict[str, Any] | None:
    d = get(direction_id)
    if d is None:
        return None
    return {"name": d.name, "essence": d.essence, "signature_move": d.signature, "avoid": list(d.avoid)}
