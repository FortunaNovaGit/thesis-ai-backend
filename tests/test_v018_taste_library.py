"""v0.18: taste library, direction-aware design agent, art-director context, budget."""
from __future__ import annotations

import asyncio
import json

from app import taste_library as tl
from app.agents.prompts import design_prompt
from app.agents.runtime import MockAgentRuntime
from app.config import Settings
from app.design_safety import CYRILLIC_SANS, CYRILLIC_SERIF, accessible_design_palette
from app.models import ProjectBrief
from app.skills import SKILLS
from app.models import AgentRole


def test_library_is_complete_and_cyrillic_safe():
    assert len(tl.ART_DIRECTIONS) >= 10
    allowed = set(CYRILLIC_SERIF + CYRILLIC_SANS)
    for d in tl.ART_DIRECTIONS.values():
        assert d.heading_font in allowed and d.body_font in allowed, d.id
        assert set(d.palette) == {"primary", "accent", "background", "surface", "text", "muted"}
        assert all(v.startswith("#") and len(v) == 7 for v in d.palette.values())
        assert d.signature and d.voice and d.avoid and d.presentations and d.tones
        assert set(d.tones) <= {"default", "soft", "accent", "dark"}
        assert set(d.hero_scenes) <= {"editorial", "cinematic", "collage", "poster", "typographic"}
        # the palette survives the accessibility guard without becoming unreadable
        ds = accessible_design_palette(tl.design_system_for(d.id))
        assert ds.text and ds.background


def test_niche_and_mood_mapping():
    assert tl.suggest_directions("Сайт кав'ярні у Львові")[0] == "warm_craft"
    assert tl.suggest_directions("Стоматологічна клініка, запис онлайн")[0] == "clinical_calm"
    assert tl.suggest_directions("Адвокатське бюро. Стриманий, солідний дизайн.")[0] == "trusted_expert"
    assert tl.suggest_directions("Магазин шоколадних цукерок")[0] == "editorial_luxury"
    # the owner's mood chip wins over the niche
    assert tl.suggest_directions("Стоматологія. Настрій дизайну: Темний розкішний")[0] == "night_premium"
    assert tl.suggest_directions("Портфоліо фотографа. Сміливий і яскравий")[0] == "bold_brutal"
    # short keys are whole words: 'it' must not fire inside other words
    assert tl.suggest_directions("items and credit")[0] == "nordic_minimal"
    assert len(tl.suggest_directions("щось незрозуміле")) == 3


def test_playbook_is_compact_and_resolve_is_safe():
    pb = tl.playbook("editorial_luxury")
    assert pb["signature_move"] and pb["avoid"] and pb["prefer"]["card_presentation"]
    assert len(json.dumps(pb, ensure_ascii=False)) < 2200  # cheap enough for every page call
    assert tl.playbook("made_up") is None
    assert tl.resolve("made_up", "кав'ярня") == "warm_craft"
    assert tl.resolve("bold_brutal", "кав'ярня") == "bold_brutal"


def test_prompt_and_skills_carry_real_taste():
    prompt = design_prompt()
    assert "TASTE (v0.18)" in prompt and "signature_move" in prompt and "індивідуальний підхід" in prompt
    names = {s["name"] for s in SKILLS[AgentRole.DESIGN]}
    assert {"taste-library-art-direction", "anti-template-review", "brand-copywriting"} <= names


def _mock_experience(request: str):
    rt = MockAgentRuntime()
    brief = asyncio.run(rt.orchestrate(request, "elementor"))
    arch = asyncio.run(rt.architect(brief, {}))
    return asyncio.run(rt.design(brief, arch, request_text=request))


def test_mock_design_follows_the_direction():
    exp = _mock_experience("Сайт кав'ярні: головна, меню, контакти")
    assert exp.art_direction == "warm_craft"
    assert exp.design_system.heading_font == "Lora"
    exp2 = _mock_experience("Сайт кав'ярні. Настрій дизайну: Сміливий і яскравий")
    assert exp2.art_direction == "bold_brutal" and exp2.design_system.radius == 0
    layouts = exp2.generative_design.page_layouts
    assert layouts[0].sections[0].hero_scene == "typographic"


def test_rhythm_breaks_template_repetition_without_touching_copy():
    exp = _mock_experience("Сайт кав'ярні")
    # force a template: every section soft + grid
    pages = []
    for p in exp.pages:
        pages.append(p.model_copy(update={"section_specs": [s.model_copy(update={"style_variant": "soft",
                                  "items": s.items or ["А — б", "В — г"]}) for s in p.section_specs]}))
    spec = exp.generative_design
    layouts = [l.model_copy(update={"sections": [s.model_copy(update={"card_presentation": "grid"}) for s in l.sections]})
               for l in spec.page_layouts]
    forced = exp.model_copy(update={"pages": pages, "generative_design": spec.model_copy(update={"page_layouts": layouts})})
    fixed, changes = tl.apply_rhythm(forced, "warm_craft")
    assert changes
    for page, before in zip(fixed.pages, forced.pages):
        tones = [s.style_variant for s in page.section_specs]
        assert not any(tones[i] == tones[i + 1] == tones[i + 2] for i in range(len(tones) - 2))
        assert [s.heading for s in page.section_specs] == [s.heading for s in before.section_specs]
        assert [s.body for s in page.section_specs] == [s.body for s in before.section_specs]


def test_taste_report_finds_cliches():
    exp = _mock_experience("Сайт кав'ярні")
    page = exp.pages[0]
    sec = page.section_specs[1].model_copy(update={"body": "Індивідуальний підхід і якість і надійність для кожного."})
    bad = exp.model_copy(update={"pages": [page.model_copy(update={"section_specs": [page.section_specs[0], sec, *page.section_specs[2:]]}), *exp.pages[1:]]})
    report = tl.taste_report(bad)
    phrases = {c["phrase"] for c in report["cliches"]}
    assert {"індивідуальний підхід", "якість і надійність"} <= phrases


def test_openai_design_sends_options_and_playbook(monkeypatch):
    from app.agents.runtime import OpenAIAgentRuntime
    from app.budget import BudgetLimits, BudgetTracker
    from app.creative_pipeline import CreativeFoundation, CreativePage
    from tests.test_v092_creative_contract import architecture, foundation_data, page_data

    fake = object.__new__(OpenAIAgentRuntime)
    fake.budget = BudgetTracker(BudgetLimits(1.0, 80000, 16))
    arch = architecture()
    payloads = []

    async def mock_typed(key, payload, model):
        payloads.append(payload)
        if model is CreativeFoundation:
            return CreativeFoundation.model_validate({**foundation_data(), "art_direction": "night_premium"})
        slug = payload["page"]["slug"]
        kinds = next(page.section_goals for page in arch.pages if page.slug == slug)
        return CreativePage.model_validate(page_data(slug, kinds))

    fake._run_typed = mock_typed
    brief = ProjectBrief(site_type="ecommerce", primary_goal="Шоколадні подарунки")
    result = asyncio.run(fake.design(brief, arch, request_text="Магазин цукерок. Темний розкішний"))
    options = [o["id"] for o in payloads[0]["art_direction_options"]]
    assert options[0] == "night_premium" and len(options) == 3
    assert all(p["art_direction_playbook"]["id"] == "night_premium" for p in payloads[1:])
    assert result.art_direction == "night_premium"


def test_invalid_ai_direction_falls_back_to_best_fit():
    from app.creative_pipeline import CreativeFoundation
    from tests.test_v092_creative_contract import foundation_data
    f = CreativeFoundation.model_validate({**foundation_data(), "art_direction": "something_else"})
    assert tl.resolve(f.art_direction, "юридична фірма") == "trusted_expert"


def test_critic_receives_direction_context():
    from app.visual_review import CRITIC_SYSTEM
    assert "signature_move" in CRITIC_SYSTEM and "taste_report" in CRITIC_SYSTEM
    brief = tl.critic_brief("bold_brutal")
    assert brief["name"] == "Сміливий контраст" and brief["avoid"]
    assert tl.label("bold_brutal") == {"id": "bold_brutal", "name": "Сміливий контраст"}


def test_budget_defaults_leave_room_for_art_director():
    s = Settings(_env_file=None)
    assert s.max_total_llm_tokens >= 80_000 and s.max_llm_calls >= 16 and s.max_build_cost_usd >= 1.0
    # estimated 3-page build (~33k) still leaves the critic its minimum
    assert s.max_total_llm_tokens - 33_000 >= s.visual_qa_min_tokens_left
    yaml = open("render.yaml", encoding="utf-8").read()
    assert 'value: "80000"' in yaml and 'value: "16"' in yaml and 'value: "1.00"' in yaml


def test_bridge_admin_shows_style():
    import pathlib
    php = pathlib.Path("plugin/thesis-ai-bridge/includes/class-thesis-ai-bridge-admin.php")
    if not php.exists():
        php = pathlib.Path("../src-bridge/thesis-ai-bridge/includes/class-thesis-ai-bridge-admin.php")
    src = php.read_text(encoding="utf-8")
    assert "Стиль сайту:" in src and "art_direction" in src
