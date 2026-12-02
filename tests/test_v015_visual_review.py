"""v0.15 designer's eyes: bounded fixes, measured checks, real Chromium render (offline)."""
import asyncio
import json

import pytest

from app import visual_review as vr
from app.config import Settings
from app.models import (DesignSystem, ExperienceSpec, GenerativeDesignSpec, PageLayoutSpec, SectionLayoutSpec)
from app.visual_review import (Capture, ReviewOp, ReviewResult, apply_operations, heuristic_review,
                               objective_problems, parse_critic_body, run_visual_review)
from test_v011_media_pipeline import sample_bundle
from test_v013_auto_imagery import page

try:
    import playwright  # noqa: F401
    HAS_BROWSER = True
except ImportError:  # pragma: no cover
    HAS_BROWSER = False


def experience(with_layout=True):
    home = page("home", ["hero", "benefits", "process", "faq", "cta"])
    gd = None
    if with_layout:
        from app.models import CreativeDirection
        exp0 = ExperienceSpec.model_validate(sample_bundle()[1]["experience_spec"])
        base_gd = exp0.generative_design
        if base_gd is None:
            return ExperienceSpec(design_direction="editorial", design_system=DesignSystem(), pages=[home])
        gd = GenerativeDesignSpec(candidates=base_gd.candidates, selected_direction_id=base_gd.selected_direction_id,
                                  selection_reason=base_gd.selection_reason,
                                  page_layouts=[PageLayoutSpec(page_slug="home", sections=[
                                      SectionLayoutSpec(section_index=i) for i in range(5)])])
    return ExperienceSpec(design_direction="editorial", design_system=DesignSystem(), pages=[home], generative_design=gd)


def specs(exp):
    return exp.pages[0].section_specs


def test_operations_are_bounded_and_validated():
    exp = experience()
    ops = [ReviewOp(op="set_tone", section_index=1, value="soft"),
           ReviewOp(op="set_presentation", section_index=1, value="list"),
           ReviewOp(op="set_presentation", section_index=3, value="bento"),       # FAQ is not a card section
           ReviewOp(op="set_hero_scene", section_index=2, value="poster"),         # hero only
           ReviewOp(op="set_spacing", section_index=2, value="compact"),
           ReviewOp(op="set_tone", section_index=1, value="dark"),                 # duplicate
           ReviewOp(op="set_tone", section_index=9, value="soft"),                 # out of range
           ReviewOp(op="set_tone", section_index=2, value="neon")]
    new, applied, rejected = apply_operations(exp, "home", ops)
    assert [a["op"] for a in applied] == ["set_tone", "set_presentation", "set_spacing"]
    assert len(rejected) == 5
    assert specs(new)[1].style_variant == "soft"
    lay = {s.section_index: s for s in new.generative_design.page_layouts[0].sections}
    assert lay[1].card_presentation == "list" and lay[2].vertical_space == 72
    assert specs(exp)[1].style_variant == "default", "original experience is not mutated"


def test_text_edits_may_only_shorten_without_new_facts():
    exp = experience()
    original = specs(exp)[1].heading  # "Секція home 1 benefits"
    cases = {
        "Секція home 1": True,                       # shorter, same facts
        original + " і ще більше": False,            # longer
        "Секція 25 home": False,                     # new number
        "Секція <b>x</b>": False,                    # markup
        "Короткий": True,
    }
    for text, ok in cases.items():
        _, applied, _ = apply_operations(exp, "home", [ReviewOp(op="shorten_heading", section_index=1, value=text)])
        assert bool(applied) is ok, text


def _cap(sections, scroll=1440, h1=1):
    return Capture(metrics={"scroll_width": scroll, "viewport": 1440, "height": 5000, "h1": h1, "sections": sections})


def _sec(i, kind="benefits", **kw):
    base = {"index": i, "kind": kind, "tone": "default", "top": i * 800, "height": 700, "words": 80, "ink": .3,
            "contrast_min": 7, "contrast_fails": [], "clipped": 0, "images": 0}
    return {**base, **kw}


def test_measured_problems_and_heuristic_fixes():
    exp = experience()
    s = list(specs(exp))
    s[4] = s[4].model_copy(update={"style_variant": "accent"})
    cap = _cap([_sec(0, "hero"), _sec(1, height=1400, words=20), _sec(2), _sec(3, clipped=1),
                _sec(4, "cta", contrast_fails=[{"text": "Купити", "ratio": 2.1, "need": 4.5}])], scroll=1500)
    codes = {p["code"] for p in objective_problems(cap)}
    assert codes == {"horizontal_overflow", "sparse_band", "clipped_heading", "low_contrast"}
    result = heuristic_review(cap, s)
    ops = {(o.op, o.section_index, o.value) for o in result.operations}
    assert ("set_spacing", 1, "compact") in ops and ("set_emphasis", 3, "calm") in ops
    assert ("set_tone", 4, "dark") in ops
    assert result.score < 6


def test_critic_output_parsing_drops_malformed_items():
    body = {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps({
        "score": 12, "summary": "Добре", "issues": [{"section_index": 1, "severity": "high", "problem": "Слабкий ритм"},
                                                     {"section_index": "x"}],
        "operations": [{"op": "set_tone", "section_index": 1, "value": "soft"},
                       {"op": "inject_css", "section_index": 1, "value": "body{}"},
                       {"op": "set_tone", "section_index": 99, "value": "soft"}]})}]}],
        "usage": {"input_tokens": 3100, "output_tokens": 240}}
    result, usage = parse_critic_body(body)
    assert result.score == 10 and len(result.issues) == 1
    assert [o.op for o in result.operations] == ["set_tone"]
    assert usage == {"input_tokens": 3100, "output_tokens": 240}


def test_unavailable_renderer_never_breaks_the_build(monkeypatch):
    async def boom(*a, **k):
        raise vr.VisualReviewUnavailable("no chromium")
    monkeypatch.setattr(vr, "capture_page", boom)
    exp = experience()
    out, report = asyncio.run(run_visual_review(exp, media=[], manifest=[], product_names=[], critic=None))
    assert out is exp and report["status"] == "unavailable"


def test_budget_guard_skips_the_ai_critic(monkeypatch):
    async def fake_capture(html, **kw):
        return _cap([_sec(i) for i in range(5)])
    calls = []

    async def critic(cap, s):
        calls.append(1)
        return ReviewResult(score=7), {}
    monkeypatch.setattr(vr, "capture_page", fake_capture)
    _, report = asyncio.run(run_visual_review(experience(), media=[], manifest=[], product_names=[],
                                              critic=critic, can_call=lambda: False))
    assert calls == [] and report["status"] == "done"


@pytest.mark.skipif(not HAS_BROWSER, reason="Playwright/Chromium not installed")
def test_real_render_review_keeps_improvement_and_reverts_regression():
    exp = experience()
    scores = iter([5.5, 8.0])

    async def improving(cap, s):
        assert cap.desktop and cap.mobile and cap.metrics["sections"]
        assert len(cap.metrics["sections"]) == 5
        return ReviewResult(score=next(scores), summary="ok",
                            operations=[ReviewOp(op="set_tone", section_index=2, value="soft")]), {"input_tokens": 10, "output_tokens": 5}
    used = []
    out, report = asyncio.run(run_visual_review(exp, media=[], manifest=[], product_names=[], critic=improving,
                                                offline=True, record=used.append))
    assert report["status"] == "done" and report["score_before"] == 5.5 and report["score_after"] == 8.0
    assert report["rounds"][0]["kept"] is True and specs(out)[2].style_variant == "soft"
    assert len(used) == 2

    worse_scores = iter([7.0, 4.0])

    async def worsening(cap, s):
        return ReviewResult(score=next(worse_scores),
                            operations=[ReviewOp(op="set_tone", section_index=1, value="accent")]), {}
    out2, report2 = asyncio.run(run_visual_review(exp, media=[], manifest=[], product_names=[], critic=worsening,
                                                  offline=True))
    assert report2["rounds"][0]["kept"] is False
    assert out2 is exp and specs(out2)[1].style_variant == "default"


@pytest.mark.skipif(not HAS_BROWSER, reason="Playwright/Chromium not installed")
def test_planning_bundle_contains_visual_review(monkeypatch):
    from app.agents.runtime import MockAgentRuntime
    from app.pull_workflow import PullPlanningWorkflow
    snapshot, _ = sample_bundle()
    settings = Settings(agent_mode="mock", enable_visual_qa=True)
    bundle = asyncio.run(PullPlanningWorkflow(settings, MockAgentRuntime()).plan(
        "Створи преміальний магазин шоколадних цукерок Fortuna Nova українською, головна, магазин, контакти",
        "elementor", snapshot))
    review = bundle["visual_review"]
    assert review["status"] in {"done", "unavailable"}
    if review["status"] == "done":
        assert review["reviewer"] == "heuristic" and "score_before" in review


def test_accent_small_text_is_made_readable_by_the_compiler():
    from app.component_library import compile_elementor_page
    from app.design_safety import contrast, readable_on
    from test_v094_quality_first import walk
    assert readable_on("#B8864B", "#FBF6EE") != "#B8864B"
    assert contrast(readable_on("#B8864B", "#FBF6EE"), "#FBF6EE") >= 4.5
    assert readable_on("#1D4ED8", "#FFFFFF") == "#1D4ED8"  # already readable: unchanged
    ds = DesignSystem(primary="#4A2C1E", accent="#B8864B", background="#FBF6EE", surface="#F2E7D8",
                      text="#22150F", muted="#6B5446")
    home = page("home", ["hero", "benefits"])
    home.section_specs[1] = home.section_specs[1].model_copy(update={"eyebrow": "Чому ми"})
    nodes = compile_elementor_page(home, ds)
    eyebrows = [n for n in walk(nodes) if "tai-eyebrow" in n.get("settings", {}).get("_css_classes", "")]
    assert eyebrows and all(contrast(n["settings"]["title_color"], ds.background) >= 4.5 for n in eyebrows)


def test_bridge_shows_visual_review_and_docker_has_chromium():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    admin = (root / "plugin/thesis-ai-bridge/includes/class-thesis-ai-bridge-admin.php").read_text()
    cloud = (root / "plugin/thesis-ai-bridge/includes/class-thesis-ai-cloud.php").read_text()
    assert "private static function render_visual_review(array $review)" in admin
    assert "'visual_review' => (array)($bundle['visual_review'] ?? [])" in cloud
    docker = (root / "Dockerfile").read_text()
    assert "playwright install --with-deps chromium" in docker and "plugin/thesis-ai-bridge/assets" in docker
