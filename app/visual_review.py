"""v0.15 "Designer's eyes": render → measure → critique → bounded fixes → re-check.

The Creative Director never saw its own output. This step renders the compiled
Elementor pages in headless Chromium (app.visual_render), measures objective
problems (contrast, overflow, clipped headings, sparse bands) and asks a
vision model, acting as an art director, to score the page and propose fixes.

Safety model — the reviewer returns *data*, never markup or CSS:
  * only an allow-list of operations on existing typed specs
    (section tone, card presentation, emphasis, spacing, alignment, columns,
    hero scene, and *shortening* a heading/body without adding new facts);
  * every operation is validated; invalid ones are dropped and reported;
  * a round that makes the page measurably worse (or scores lower) is reverted;
  * any failure (no Chromium, timeout, model error, budget) keeps the original
    plan: the visual review can improve a build, it can never break one.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .component_library import compile_elementor_page
from .content_quality import looks_like_filler, looks_like_planning
from .generative_design import validate_creative_layout
from .models import ExperienceSpec, PageLayoutSpec
from .visual_render import build_page_html

DESKTOP = (1440, 1000)
MOBILE = (390, 844)
CARD_TYPES = {"services", "benefits", "trust", "team", "process", "stats", "content"}
SPACING = {"compact": 72, "normal": 104, "airy": 136}

# ---------------------------------------------------------------- contracts


class ReviewIssue(BaseModel):
    section_index: int = Field(ge=-1, le=30)
    severity: Literal["high", "medium", "low"] = "medium"
    problem: str = Field(min_length=3, max_length=220)


class ReviewOp(BaseModel):
    op: Literal["set_tone", "set_presentation", "set_emphasis", "set_spacing", "set_alignment",
                "set_columns", "set_hero_scene", "shorten_heading", "shorten_body"]
    section_index: int = Field(ge=0, le=30)
    value: str = Field(min_length=1, max_length=260)


class ReviewResult(BaseModel):
    score: float = Field(ge=0, le=10)
    summary: str = Field(default="", max_length=700)
    issues: list[ReviewIssue] = Field(default_factory=list, max_length=12)
    operations: list[ReviewOp] = Field(default_factory=list, max_length=8)


@dataclass
class Capture:
    metrics: dict[str, Any]
    desktop: list[bytes] = field(default_factory=list)
    mobile: list[bytes] = field(default_factory=list)
    mobile_metrics: dict[str, Any] = field(default_factory=dict)


class VisualReviewUnavailable(RuntimeError):
    pass


# ---------------------------------------------------------------- rendering

METRICS_JS = r"""
() => {
  const parse = c => { const m = (c || '').match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return {r:p[0], g:p[1], b:p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= .04045 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
    return .2126 * f(c.r) + .7152 * f(c.g) + .0722 * f(c.b); };
  const bgOf = el => { while (el) { const c = parse(getComputedStyle(el).backgroundColor); if (c && c.a > .5) return c; el = el.parentElement; }
    return {r:255, g:255, b:255, a:1}; };
  const contrast = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const vw = innerWidth;
  const sections = [...document.querySelectorAll('.elementor-1 > .thesis-ai-section')].map((s, index) => {
    const r = s.getBoundingClientRect();
    const cls = s.className;
    const kind = (cls.match(/tai-kind-([a-z]+)/) || [,'unknown'])[1];
    const tone = (cls.match(/tai-tone-([a-z]+)/) || [,'default'])[1];
    let minC = 99, fails = [], ink = 0;
    s.querySelectorAll('.elementor-heading-title, .elementor-widget-text-editor p, .elementor-widget-text-editor summary, .elementor-button-text').forEach(t => {
      const tr = t.getBoundingClientRect(); if (!tr.width || !tr.height) return;
      ink += tr.width * tr.height;
      if (t.closest('.tai-bg-media')) return;
      const st = getComputedStyle(t); const fg = parse(st.color); if (!fg) return;
      const size = parseFloat(st.fontSize), bold = parseInt(st.fontWeight) >= 700;
      const need = (size >= 24 || (size >= 18.6 && bold)) ? 3 : 4.5;
      const c = contrast(fg, bgOf(t)); minC = Math.min(minC, c);
      if (c < need) fails.push({text: (t.innerText || '').trim().slice(0, 50), ratio: Math.round(c * 100) / 100, need});
    });
    s.querySelectorAll('img, .elementor-icon').forEach(m => { const mr = m.getBoundingClientRect(); ink += mr.width * mr.height; });
    const clipped = [...s.querySelectorAll('h1,h2,h3')].filter(h => { const hr = h.getBoundingClientRect();
      return hr.width > 0 && (hr.left < -2 || hr.right > vw + 2 || h.scrollWidth > h.clientWidth + 4); }).length;
    const words = (s.innerText || '').split(/\s+/).filter(Boolean).length;
    return {index, kind, tone, top: Math.round(r.top + scrollY), height: Math.round(r.height), words,
            ink: Math.round(1000 * Math.min(1, ink / Math.max(1, r.width * r.height))) / 1000,
            contrast_min: Math.round(minC * 100) / 100, contrast_fails: fails.slice(0, 3), clipped,
            images: s.querySelectorAll('img').length};
  });
  return {scroll_width: document.documentElement.scrollWidth, viewport: vw,
          height: document.documentElement.scrollHeight, h1: document.querySelectorAll('h1').length, sections};
}
"""


async def capture_page(html: str, *, offline: bool = False, max_tiles: int = 6) -> Capture:
    """Render once at desktop and mobile width; return JPEG tiles + metrics."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:  # pragma: no cover - depends on the image
        raise VisualReviewUnavailable("Playwright is not installed in this backend image") from exc
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        except Exception as exc:  # noqa: BLE001
            raise VisualReviewUnavailable(f"Chromium could not start ({type(exc).__name__})") from exc
        try:
            out = Capture(metrics={})
            for (width, height), scale, target in ((DESKTOP, 0.5, "desktop"), (MOBILE, 1.0, "mobile")):
                ctx = await browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                                reduced_motion="reduce")
                page = await ctx.new_page()
                if offline:
                    await page.route(re.compile(r"^https?://"), lambda route: route.abort())
                await page.set_content(html, wait_until="domcontentloaded", timeout=20_000)
                try:
                    await asyncio.wait_for(page.evaluate("document.fonts.ready.then(() => true)"), 6)
                except Exception:  # noqa: BLE001 - fonts are best effort
                    pass
                await page.wait_for_timeout(250)
                metrics = await page.evaluate(METRICS_JS)
                total = int(metrics["height"])
                chunk = max(height, -(-total // max_tiles)) if target == "desktop" else max(1300, -(-total // 4))
                tiles = []
                for y in range(0, total, chunk):
                    tiles.append(await page.screenshot(type="jpeg", quality=68, full_page=True,
                                                       clip={"x": 0, "y": y, "width": width, "height": min(chunk, total - y)}))
                if target == "desktop":
                    out.metrics, out.desktop = metrics, tiles[:max_tiles]
                    out.metrics["tile_height"] = chunk
                else:
                    out.mobile_metrics, out.mobile = metrics, tiles[:4]
                await ctx.close()
            return out
        finally:
            await browser.close()


# ---------------------------------------------------------------- objective checks


def objective_problems(cap: Capture) -> list[dict[str, Any]]:
    """Measured, model-independent defects (also the revert criterion)."""
    problems: list[dict[str, Any]] = []
    for label, m in (("desktop", cap.metrics), ("mobile", cap.mobile_metrics)):
        if not m:
            continue
        if m.get("scroll_width", 0) > m.get("viewport", 0) + 2:
            problems.append({"section_index": -1, "code": "horizontal_overflow", "where": label})
        for s in m.get("sections", []):
            if s.get("contrast_fails"):
                problems.append({"section_index": s["index"], "code": "low_contrast", "where": label,
                                 "detail": s["contrast_fails"][0]})
            if s.get("clipped"):
                problems.append({"section_index": s["index"], "code": "clipped_heading", "where": label})
            if (label == "desktop" and s["kind"] not in {"hero", "statement", "cta"}
                    and s["height"] > 1150 and s["words"] < 45 and s["images"] == 0):
                problems.append({"section_index": s["index"], "code": "sparse_band", "where": label})
    if cap.metrics and cap.metrics.get("h1") != 1:
        problems.append({"section_index": -1, "code": "h1_count", "where": "desktop", "detail": cap.metrics.get("h1")})
    return problems


def heuristic_review(cap: Capture, page_specs: list[Any]) -> ReviewResult:
    """Deterministic reviewer used in mock mode and as the model fallback."""
    problems = objective_problems(cap)
    ops: list[ReviewOp] = []
    issues: list[ReviewIssue] = []
    seen: set[tuple[str, int]] = set()
    for p in problems:
        i = p["section_index"]
        if (p["code"], i) in seen:
            continue
        seen.add((p["code"], i))
        if p["code"] == "low_contrast" and 0 <= i < len(page_specs):
            tone = page_specs[i].style_variant
            issues.append(ReviewIssue(section_index=i, severity="high", problem="Низький контраст тексту з фоном"))
            if tone in {"accent", "dark"}:
                ops.append(ReviewOp(op="set_tone", section_index=i, value="dark" if tone == "accent" else "default"))
        elif p["code"] == "clipped_heading" and i >= 0:
            issues.append(ReviewIssue(section_index=i, severity="high", problem="Заголовок не вміщується в ширину"))
            ops.append(ReviewOp(op="set_emphasis", section_index=i, value="calm"))
        elif p["code"] == "sparse_band" and i >= 0:
            issues.append(ReviewIssue(section_index=i, severity="medium", problem="Порожня висока смуга з малим вмістом"))
            ops.append(ReviewOp(op="set_spacing", section_index=i, value="compact"))
        elif p["code"] == "horizontal_overflow":
            issues.append(ReviewIssue(section_index=-1, severity="high", problem="Горизонтальна прокрутка сторінки"))
    # One defect seen on desktop and mobile counts once.
    unique = {(p["code"], p["section_index"]) for p in problems}
    penalty = sum({"low_contrast": 1.2, "clipped_heading": 1.5, "sparse_band": .5,
                   "horizontal_overflow": 2.5, "h1_count": 1.0}.get(code, .5) for code, _ in unique)
    score = max(1.0, round(9.0 - penalty, 1))
    return ReviewResult(score=score, summary="Автоматичні вимірювання (без AI-оцінки).",
                        issues=issues[:12], operations=ops[:8])


# ---------------------------------------------------------------- applying fixes

_DIGITS = re.compile(r"\d+")


def _safe_shorter(old: str, new: str, *, max_len: int, min_len: int) -> bool:
    new = new.strip()
    if not (min_len <= len(new) <= max_len) or len(new) >= len(old.strip()):
        return False
    if re.search(r"[<>{}]|https?://|www\.", new):
        return False
    # No new numbers: a shorter line must not invent prices, counts or dates.
    if not set(_DIGITS.findall(new)) <= set(_DIGITS.findall(old)):
        return False
    return not looks_like_planning(new) and not looks_like_filler(new)


def apply_operations(experience: ExperienceSpec, page_slug: str, ops: list[ReviewOp]) -> tuple[ExperienceSpec, list[dict], list[dict]]:
    """Pure function: returns (new experience, applied, rejected)."""
    pages = list(experience.pages)
    page_i = next((i for i, p in enumerate(pages) if p.page_slug == page_slug), None)
    if page_i is None:
        return experience, [], [{"op": o.model_dump(), "reason": "unknown page"} for o in ops]
    specs = list(pages[page_i].section_specs)
    gd = experience.generative_design
    layout_i = None
    layout_sections: list[Any] = []
    if gd is not None:
        layout_i = next((i for i, l in enumerate(gd.page_layouts) if l.page_slug == page_slug), None)
        if layout_i is not None:
            layout_sections = list(gd.page_layouts[layout_i].sections)
    applied, rejected = [], []
    touched: set[tuple[str, int]] = set()

    def layout_update(index: int, **update) -> bool:
        pos = next((k for k, s in enumerate(layout_sections) if s.section_index == index), None)
        if pos is None:
            return False
        layout_sections[pos] = layout_sections[pos].model_copy(update=update)
        return True

    for op in ops:
        i, v = op.section_index, op.value.strip()
        reason = ""
        if i >= len(specs):
            reason = "section out of range"
        elif (op.op, i) in touched:
            reason = "duplicate operation"
        elif op.op == "set_tone":
            if v not in {"default", "soft", "dark", "accent"}:
                reason = "bad tone"
            else:
                specs[i] = specs[i].model_copy(update={"style_variant": v})
        elif op.op == "set_presentation":
            if v not in {"grid", "bento", "list", "timeline"} or specs[i].section_type not in CARD_TYPES:
                reason = "presentation not applicable"
            elif not layout_update(i, card_presentation=v):
                reason = "no layout for section"
        elif op.op == "set_emphasis":
            if v not in {"calm", "balanced", "dramatic"} or not layout_update(i, heading_emphasis=v):
                reason = "bad emphasis or no layout"
        elif op.op == "set_spacing":
            if v not in SPACING or not layout_update(i, vertical_space=SPACING[v]):
                reason = "bad spacing or no layout"
        elif op.op == "set_alignment":
            mapped = {"left": "start", "start": "start", "center": "center"}.get(v)
            if mapped is None or not layout_update(i, content_alignment=mapped):
                reason = "bad alignment or no layout"
        elif op.op == "set_columns":
            if v not in {"2", "3", "4"} or specs[i].section_type not in CARD_TYPES or not layout_update(i, card_columns=int(v)):
                reason = "bad columns or no layout"
        elif op.op == "set_hero_scene":
            if i != 0 or v not in {"editorial", "cinematic", "collage", "poster", "typographic"} or not layout_update(i, hero_scene=v):
                reason = "hero scene only for the first section"
        elif op.op == "shorten_heading":
            if not _safe_shorter(specs[i].heading, v, max_len=70, min_len=8):
                reason = "heading must be shorter, factual and without new numbers"
            else:
                specs[i] = specs[i].model_copy(update={"heading": v})
        elif op.op == "shorten_body":
            if not _safe_shorter(specs[i].body, v, max_len=320, min_len=20):
                reason = "body must be shorter, factual and without new numbers"
            else:
                specs[i] = specs[i].model_copy(update={"body": v})
        if reason:
            rejected.append({"op": op.model_dump(), "reason": reason})
        else:
            touched.add((op.op, i))
            applied.append(op.model_dump())
    pages[page_i] = pages[page_i].model_copy(update={"section_specs": specs})
    update: dict[str, Any] = {"pages": pages}
    if gd is not None and layout_i is not None:
        layouts = list(gd.page_layouts)
        layouts[layout_i] = layouts[layout_i].model_copy(update={"sections": layout_sections})
        update["generative_design"] = gd.model_copy(update={"page_layouts": layouts})
    return experience.model_copy(update=update), applied, rejected


# ---------------------------------------------------------------- vision critic

CRITIC_SYSTEM = """You are a senior art director reviewing a website draft before it goes live.
You see screenshots of ONE page (desktop tiles at half scale, then mobile tiles) plus measured metrics.
Grey/brown abstract gradient boxes are placeholders for photos generated later: judge their size and
placement, never their content. Site header/footer are rendered separately and are not shown.

Score 0-10 as a demanding agency would (8+ = portfolio quality). Judge: visual hierarchy, rhythm
and variety between sections, contrast/readability, density (empty or cramped areas), alignment,
typographic scale, mobile layout, and whether it looks generic/template-like.
If art_direction is supplied, also judge whether the page visibly delivers its signature_move and avoids its
"avoid" list; a page that ignores its direction or shows taste_report cliches cannot score above 7.

Then propose at most 8 operations. ONLY these are allowed (anything else is discarded):
- set_tone(section_index, default|soft|dark|accent)       background band of a section
- set_presentation(section_index, grid|bento|list|timeline) card sections only
- set_emphasis(section_index, calm|balanced|dramatic)    heading scale
- set_spacing(section_index, compact|normal|airy)        vertical padding
- set_alignment(section_index, left|center)
- set_columns(section_index, 2|3|4)                      card sections only
- set_hero_scene(0, editorial|cinematic|collage|poster|typographic)
- shorten_heading(section_index, "new shorter heading")  same meaning, NO new facts or numbers
- shorten_body(section_index, "new shorter paragraph")   same meaning, NO new facts or numbers
Prefer few, high-impact fixes. Do not change what already works. Write problems and summary in Ukrainian.
Return JSON: {"score": n, "summary": "...", "issues": [{"section_index": i, "severity": "high|medium|low",
"problem": "..."}], "operations": [{"op": "...", "section_index": i, "value": "..."}]}"""


def _section_brief(page_specs: list[Any], metrics: dict[str, Any]) -> list[dict[str, Any]]:
    by_index = {s["index"]: s for s in metrics.get("sections", [])}
    out = []
    for i, spec in enumerate(page_specs):
        m = by_index.get(i, {})
        out.append({"index": i, "type": spec.section_type, "tone": spec.style_variant,
                    "heading": spec.heading[:90], "items": len(spec.items),
                    "y": m.get("top"), "height": m.get("height"), "words": m.get("words"),
                    "contrast_min": m.get("contrast_min"), "images": m.get("images")})
    return out


async def openai_critic(cap: Capture, page_specs: list[Any], *, api_key: str, model: str,
                        timeout: float = 90.0, context: dict[str, Any] | None = None) -> tuple[ReviewResult, dict[str, int]]:
    content: list[dict[str, Any]] = [{"type": "input_text", "text": json.dumps({
        **(context or {}),
        "sections": _section_brief(page_specs, cap.metrics),
        "measured_problems": objective_problems(cap),
        "desktop_tile_height_css_px": cap.metrics.get("tile_height"),
    }, ensure_ascii=False)}]
    for kind, tiles, detail in (("desktop", cap.desktop, "high"), ("mobile", cap.mobile, "low")):
        for n, raw in enumerate(tiles):
            content.append({"type": "input_text", "text": f"{kind} tile {n + 1}/{len(tiles)}"})
            content.append({"type": "input_image", "detail": detail,
                            "image_url": "data:image/jpeg;base64," + base64.b64encode(raw).decode()})
    payload = {"model": model, "input": [
        {"role": "system", "content": [{"type": "input_text", "text": CRITIC_SYSTEM}]},
        {"role": "user", "content": content}], "text": {"format": {"type": "json_object"}},
        "max_output_tokens": 1800}
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
        response = await client.post("https://api.openai.com/v1/responses",
                                     headers={"Authorization": f"Bearer {api_key}"}, json=payload)
        response.raise_for_status()
        body = response.json()
    return parse_critic_body(body)


def parse_critic_body(body: dict[str, Any]) -> tuple[ReviewResult, dict[str, int]]:
    """Parse a Responses API body; malformed operations/issues are dropped one by one."""
    text = "".join(part.get("text", "") for item in body.get("output", []) if item.get("type") == "message"
                   for part in item.get("content", []) if part.get("type") == "output_text")
    usage = body.get("usage", {}) or {}
    raw = json.loads(text)
    ops = []
    for op in raw.get("operations", [])[:8]:
        try:
            ops.append(ReviewOp.model_validate({**op, "value": str(op.get("value", ""))}))
        except (ValidationError, TypeError):
            continue
    issues = []
    for issue in raw.get("issues", [])[:12]:
        try:
            issues.append(ReviewIssue.model_validate(issue))
        except (ValidationError, TypeError):
            continue
    result = ReviewResult(score=max(0.0, min(10.0, float(raw.get("score", 0)))),
                          summary=str(raw.get("summary", ""))[:700], issues=issues, operations=ops)
    return result, {"input_tokens": int(usage.get("input_tokens", 0)), "output_tokens": int(usage.get("output_tokens", 0))}


# ---------------------------------------------------------------- orchestration

Critic = Callable[[Capture, list[Any]], Awaitable[tuple[ReviewResult, dict[str, int]]]]


def _page_html(experience: ExperienceSpec, slug: str, snapshot_media: list[dict[str, Any]],
               product_names: list[str], placeholders: dict[str, str]) -> str:
    page = next(p for p in experience.pages if p.page_slug == slug)
    layouts: dict[str, PageLayoutSpec] = validate_creative_layout(experience, required=False)
    elements = compile_elementor_page(page, experience.design_system, snapshot_media, layout=layouts.get(slug),
                                      product_names=product_names)
    return build_page_html(elements, experience.design_system, images=placeholders)


def _planned_media(experience: ExperienceSpec, slug: str, manifest: list[dict[str, Any]],
                   existing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Owner media + placeholders for slots that will be generated, so the
    reviewer judges the final composition rather than an image-less draft."""
    media = list(existing)
    known = {str(m.get("ai_generated_role")) for m in existing}
    for n, item in enumerate(manifest):
        if item.get("page_slug") == slug and item["role"] not in known:
            media.append({"id": 900_000 + n, "url": f"https://placeholder.invalid/{item['role']}.webp",
                          "ai_generated_role": item["role"]})
    return media


def _regressed(before: Capture, after: Capture) -> bool:
    def weight(cap: Capture) -> float:
        return sum({"horizontal_overflow": 5, "clipped_heading": 3, "low_contrast": 2, "h1_count": 3}.get(p["code"], .5)
                   for p in objective_problems(cap))
    return weight(after) > weight(before)


async def run_visual_review(experience: ExperienceSpec, *, page_slug: str = "home", media: list[dict[str, Any]],
                            manifest: list[dict[str, Any]], product_names: list[str], critic: Critic | None,
                            rounds: int = 1, offline: bool = False,
                            can_call: Callable[[], bool] = lambda: True,
                            record: Callable[[dict[str, int]], None] = lambda usage: None
                            ) -> tuple[ExperienceSpec, dict[str, Any]]:
    """Returns the (possibly improved) experience and a report for the bundle."""
    report: dict[str, Any] = {"status": "done", "page": page_slug, "rounds": [], "reviewer": "ai" if critic else "heuristic"}
    if not any(p.page_slug == page_slug for p in experience.pages):
        return experience, {**report, "status": "skipped", "reason": "page not found"}
    planned = _planned_media(experience, page_slug, manifest, media)

    async def evaluate(exp: ExperienceSpec) -> tuple[Capture, ReviewResult, str]:
        html = _page_html(exp, page_slug, planned, product_names, {})
        cap = await capture_page(html, offline=offline)
        specs = next(p for p in exp.pages if p.page_slug == page_slug).section_specs
        source = "heuristic"
        result = heuristic_review(cap, specs)
        if critic is not None and can_call():
            try:
                ai_result, usage = await critic(cap, specs)
                record(usage)
                # Measured defects are never hidden by an optimistic model.
                measured = {(i.section_index, i.problem) for i in result.issues}
                ai_result.issues = (ai_result.issues + [i for i in result.issues
                                    if (i.section_index, i.problem) not in measured and i.severity == "high"])[:12]
                if not ai_result.operations:
                    ai_result.operations = result.operations
                result, source = ai_result, "ai"
            except Exception as exc:  # noqa: BLE001 - never fail the build here
                report.setdefault("warnings", []).append(f"AI critic unavailable ({type(exc).__name__}); measured checks used")
        return cap, result, source

    try:
        cap, result, source = await evaluate(experience)
    except VisualReviewUnavailable as exc:
        return experience, {**report, "status": "unavailable", "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return experience, {**report, "status": "unavailable", "reason": f"render failed ({type(exc).__name__})"}
    report["score_before"] = result.score
    report["summary_before"] = result.summary
    report["issues_before"] = [i.model_dump() for i in result.issues]
    report["measured_before"] = objective_problems(cap)
    best = experience
    for n in range(max(0, rounds)):
        if not result.operations:
            break
        candidate, applied, rejected = apply_operations(best, page_slug, result.operations)
        entry: dict[str, Any] = {"round": n + 1, "reviewer": source, "applied": applied, "rejected": rejected}
        if not applied:
            report["rounds"].append({**entry, "kept": False, "reason": "no valid operation"})
            break
        try:
            new_cap, new_result, new_source = await evaluate(candidate)
        except Exception as exc:  # noqa: BLE001
            report["rounds"].append({**entry, "kept": False, "reason": f"re-render failed ({type(exc).__name__})"})
            break
        # Scores are only comparable from the same reviewer (AI vs measured).
        worse = _regressed(cap, new_cap) or (new_source == source and new_result.score + 0.5 < result.score)
        entry.update(score=new_result.score, kept=not worse)
        report["rounds"].append(entry)
        if worse:
            break
        best, cap, result, source = candidate, new_cap, new_result, new_source
    report["score_after"] = result.score
    report["summary_after"] = result.summary
    report["issues_after"] = [i.model_dump() for i in result.issues]
    report["measured_after"] = objective_problems(cap)
    return best, report
