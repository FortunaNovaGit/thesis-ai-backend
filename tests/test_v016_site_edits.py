"""v0.16 edits by words: interpretation, fact safety, minimal recompile, API, Bridge (offline)."""
import asyncio
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import site_edits as se
from app.action_validation import validate_action
from app.config import Settings
from app.generative_design import validate_creative_layout
from app.models import ApplicationSpec, ExperienceSpec
from app.policy import PolicyEngine
from app.models import AgentRole, BuildAction
from app.site_edits import (EditOp, EditPlan, apply_edit_plan, edit_actions, heuristic_interpret, parse_editor_body,
                            run_edit, safe_owner_text, site_outline)
from test_v011_media_pipeline import sample_bundle

PLUGIN = Path(__file__).resolve().parents[1] / "plugin/thesis-ai-bridge"
EDIT_ID = "12345678-1234-1234-1234-123456789012"
CONTRACT = {"abilities": [], "site_chrome": 1, "site_edits": 1}


@pytest.fixture(scope="module")
def site():
    snapshot, bundle = sample_bundle()
    return snapshot.model_copy(update={"bridge_contract": CONTRACT}), bundle


def exp_of(bundle):
    return ExperienceSpec.model_validate(bundle["experience_spec"])


def ops(text, bundle):
    return [(o.op, o.page_slug, o.section_index, o.field, o.value)
            for o in heuristic_interpret(text, site_outline(exp_of(bundle))).operations]


def test_rules_understand_common_ukrainian_requests(site):
    _, b = site
    assert ("set_emphasis", "home", 0, "", "dramatic") in ops("Зроби заголовок Hero більшим", b)
    # FAQ-like sections are found on the page where they actually live.
    assert set(ops("процес по центру, компактніше", b)) == {("set_spacing", "about", 3, "", "compact"),
                                                            ("set_alignment", "about", 3, "", "center")}
    assert ops("прибери секцію з командою", b) == [("remove_section", "home", 4, "", "remove")]
    assert ops("перемісти товари вище", b) == [("move_section", "home", 5, "", "up")]
    assert ops("секція 3 списком у 2 колонки", b) == [("set_presentation", "home", 2, "", "list"),
                                                      ("set_columns", "home", 2, "", "2")]
    assert ops("Акцентний колір зелений", b) == [("set_color", "home", -1, "accent", "#2F6B4F")]
    assert ops("темний підвал і прозора шапка", b) == [("set_footer_style", "home", -1, "", "dark"),
                                                      ("set_header_style", "home", -1, "", "overlay")]
    assert ops("шрифт заголовків Playfair Display", b) == [("set_font", "home", -1, "heading", "Playfair Display")]
    # Owner's own words in quotes, apostrophes inside are kept.
    assert ops("заголовок Hero «Цукерки, які пам'ятають руки»", b) == [
        ("rewrite_heading", "home", 0, "", "Цукерки, які пам'ятають руки")]
    assert ops("кнопку в Hero назви «До колекції»", b) == [("set_cta_label", "home", 0, "", "До колекції")]


def test_rules_split_a_request_into_clauses(site):
    _, b = site
    got = ops("Акцентний колір зелений. Секція 2 темна, заголовок Hero більшим. Перемісти товари вище", b)
    assert got == [("set_color", "home", -1, "accent", "#2F6B4F"), ("set_tone", "home", 1, "", "dark"),
                   ("set_emphasis", "home", 0, "", "dramatic"), ("move_section", "home", 5, "", "up")]
    # "більшим" is not "білим"; a clause without a target continues the previous one.
    assert ops("FAQ по центру і компактніше", b) == []  # no FAQ on this site
    assert ops("зроби Hero світлим і заголовок більшим", b) == [("set_tone", "home", 0, "", "default"),
                                                               ("set_emphasis", "home", 0, "", "dramatic")]
    assert ops("темний Hero і мінімальний підвал", b) == [("set_tone", "home", 0, "", "dark"),
                                                        ("set_footer_style", "home", -1, "", "minimal")]


def test_rules_explain_what_they_cannot_do(site):
    _, b = site
    for text, fragment in (("зроби все гарніше", "Не зрозумів"),
                           ("додай секцію з відгуками", "нові секції"),
                           ("перепиши текст про нас", "лапках"),
                           ("FAQ по центру", "немає секції")):
        plan = heuristic_interpret(text, site_outline(exp_of(b)))
        assert not plan.operations and any(fragment in u for u in plan.unsupported), (text, plan)


def test_texts_may_only_use_facts_from_the_page_or_the_owner():
    old = "Шоколад ручної роботи зі Львова"
    assert safe_owner_text(old, "Цукерки ручної роботи", "заголовок «Цукерки ручної роботи»", min_len=4, max_len=90) is None
    assert "цифри" in safe_owner_text(old, "Знижка 30% сьогодні", "зроби заголовок продаючим", min_len=4, max_len=90)
    assert safe_owner_text(old, "Знижка 30% сьогодні", "заголовок «Знижка 30% сьогодні»", min_len=4, max_len=90) is None
    assert "розмітки" in safe_owner_text(old, "Купуйте <b>зараз</b>", "", min_len=4, max_len=90)
    assert "розмітки" in safe_owner_text(old, "Дивіться https://evil.example", "", min_len=4, max_len=90)
    assert safe_owner_text(old, old, "", min_len=4, max_len=90) == "текст не змінився"


def test_structure_edits_keep_layout_consistent_and_protect_the_hero(site):
    _, b = site
    exp = exp_of(b)
    home = next(p for p in exp.pages if p.page_slug == "home")
    plan = EditPlan(operations=[EditOp(op="move_section", section_index=5, value="2"),
                                EditOp(op="remove_section", section_index=4, value="remove"),
                                EditOp(op="remove_section", section_index=0, value="remove"),
                                EditOp(op="move_section", section_index=0, value="down"),
                                EditOp(op="move_section", section_index=2, value="1")])
    new, applied, rejected = apply_edit_plan(exp, plan, "")
    assert [a["op"] for a in applied] == ["move_section", "remove_section"]
    assert len(rejected) == 3
    new_home = next(p for p in new.pages if p.page_slug == "home")
    # Indices refer to the page as the owner saw it: "remove 4" is still the team section.
    assert [s.section_type for s in home.section_specs] == ["hero", "services", "benefits", "trust", "team", "products", "cta"]
    assert [s.section_type for s in new_home.section_specs] == ["hero", "products", "services", "benefits", "trust", "cta"]
    layouts = validate_creative_layout(new, required=False)
    indices = [s.section_index for s in layouts["home"].sections]
    assert indices == sorted(indices) and max(indices) < len(new_home.section_specs)
    assert len(new_home.sections) == len(new_home.section_specs)


def test_only_changed_pages_are_recompiled_and_actions_pass_policy(site):
    snap, b = site
    app = ApplicationSpec.model_validate(b["application_spec"])
    exp = exp_of(b)
    policy = PolicyEngine()

    def run(op):
        new, applied, _ = apply_edit_plan(exp, EditPlan(operations=[op]), "")
        assert applied, op
        return edit_actions(app, exp, new, snap, "elementor", b["user_request"], EDIT_ID)

    actions, changed, design = run(EditOp(op="set_tone", page_slug="about", section_index=1, value="dark"))
    assert changed == ["about"] and design is False
    assert [a.ability for a in actions] == ["thesis-ai-bridge/elementor-apply-page-edit"]
    assert actions[0].parameters["edit_id"] == EDIT_ID
    for action in actions:
        assert validate_action(action.ability, action.parameters) is None
        assert policy.evaluate(AgentRole.BUILDER, action).outcome.value == "allow"
    actions, changed, design = run(EditOp(op="set_footer_style", value="minimal"))
    assert changed == [] and design is True and actions[0].parameters["chrome"]["footer_style"] == "minimal"
    actions, changed, design = run(EditOp(op="set_color", field="accent", value="#2F6B4F"))
    assert set(changed) == {"home", "about", "contact"} and design is True
    unchanged_actions, unchanged, _ = edit_actions(app, exp, exp, snap, "elementor", b["user_request"], EDIT_ID)
    assert unchanged_actions == [] and unchanged == []
    assert validate_action("thesis-ai-bridge/elementor-apply-page-edit", {**actions[0].parameters, "edit_id": "../x"})


def test_owner_palette_survives_the_legacy_industry_preset(site):
    snap, b = site
    app = ApplicationSpec.model_validate(b["application_spec"])
    legacy = exp_of(b).model_copy(update={"generative_design": None})
    new, applied, _ = apply_edit_plan(legacy, EditPlan(operations=[EditOp(op="set_color", field="accent", value="#2F6B4F")]), "")
    assert applied and new.design_locked
    actions, _, design = edit_actions(app, legacy, new, snap, "elementor", "шоколадні цукерки", EDIT_ID)
    sent = next(a for a in actions if a.ability.endswith("apply-site-design")).parameters
    assert design and sent["accent"].upper() == new.design_system.accent.upper()


def test_mock_edit_returns_a_bundle_with_only_edit_actions(site):
    snap, b = site
    result = asyncio.run(run_edit(b, "Зроби секцію 2 темною", snap, settings=Settings(agent_mode="mock", enable_visual_qa=False),
                                  edit_id=EDIT_ID, base_job_id="b" * 36))
    edit = result["edit"]
    assert result["kind"] == "edit" and edit["interpreter"] == "rules" and edit["pages_changed"] == ["home"]
    assert [x["action"]["ability"] for x in result["approved_actions"]] == ["thesis-ai-bridge/elementor-apply-page-edit"]
    assert edit["applied"][0]["label"].startswith("Головна · секція 2")
    assert "visual_review" not in result and result["usage"]["total_tokens"] == 0
    with pytest.raises(RuntimeError, match="v0.16"):
        asyncio.run(run_edit(b, "x темніше", snap.model_copy(update={"bridge_contract": {"abilities": []}}),
                             settings=Settings(agent_mode="mock"), edit_id=EDIT_ID, base_job_id="b" * 36))
    with pytest.raises(RuntimeError, match="Elementor"):
        asyncio.run(run_edit({**b, "renderer": "gutenberg"}, "x", snap, settings=Settings(agent_mode="mock"),
                             edit_id=EDIT_ID, base_job_id="b" * 36))


def test_an_edit_that_breaks_the_layout_is_withdrawn(site, monkeypatch):
    snap, b = site

    async def broken(*a, **k):
        return {"status": "done", "pages": {}, "new_severe": ["home: horizontal_overflow"], "new_warnings": []}
    monkeypatch.setattr(se, "measured_check", broken)
    result = asyncio.run(run_edit(b, "Зроби секцію 2 темною", snap, settings=Settings(agent_mode="mock", enable_visual_qa=True),
                                  edit_id=EDIT_ID, base_job_id="b" * 36))
    assert result["approved_actions"] == [] and result["edit"]["applied"] == []
    assert "дефект верстки" in result["edit"]["rejected"][0]["reason"]
    assert result["experience_spec"] == b["experience_spec"]


def test_ai_interpreter_output_is_parsed_defensively():
    body = {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps({
        "summary": "Зробимо Hero темнішим",
        "operations": [{"op": "set_tone", "page_slug": "home", "section_index": 0, "value": "dark"},
                       {"op": "inject_css", "section_index": 0, "value": "body{}"},
                       {"op": "set_tone", "page_slug": "../etc", "section_index": 0, "value": "dark"},
                       {"op": "set_color", "section_index": -1, "field": "accent", "value": "#123456"}],
        "unsupported": ["Нові секції поки недоступні", ""]})}]}], "usage": {"input_tokens": 900, "output_tokens": 80}}
    plan, usage = parse_editor_body(body)
    assert [o.op for o in plan.operations] == ["set_tone", "set_color"]
    assert plan.unsupported == ["Нові секції поки недоступні"] and usage["input_tokens"] == 900


def test_api_edit_flow_and_newest_plan_is_never_expired(tmp_path, monkeypatch):
    from app import api
    from app.repository import JobRepository
    repo = JobRepository(f"sqlite:///{tmp_path / 'jobs.sqlite3'}")
    old_repo = api.repository
    monkeypatch.setattr(api, "repository", repo)
    monkeypatch.setattr(api.settings, "allow_private_wordpress", True)
    monkeypatch.setattr(api.settings, "agent_mode", "mock")
    monkeypatch.setattr(api.settings, "enable_visual_qa", False)
    snap, bundle = sample_bundle()
    try:
        with TestClient(api.app) as client:
            assert client.get("/health").json()["site_edits"] == "edits_by_words_v1"
            conn = client.post("/v2/sites/connect", json={"site_url": "https://demo.test", "bridge_version": "0.16.0"}).json()
            site_id, headers = conn["site_id"], {"Authorization": f"Bearer {conn['site_token']}"}
            base_id = "a" * 8 + "-aaaa-aaaa-aaaa-" + "a" * 12
            repo.put({"job_id": base_id, "site_id": site_id, "status": "completed", "result": bundle})
            payload = {"base_plan_job_id": base_id, "instruction": "Зроби секцію 2 темною",
                       "site_snapshot": snap.model_copy(update={"bridge_contract": CONTRACT}).model_dump(mode="json")}
            assert client.post(f"/v2/sites/{site_id}/edits", json={**payload, "base_plan_job_id": "f" * 36},
                               headers=headers).status_code == 409
            started = client.post(f"/v2/sites/{site_id}/edits", json=payload, headers=headers)
            assert started.status_code == 202, started.text
            job_id = started.json()["job_id"]
            for _ in range(100):
                item = client.get(f"/v2/sites/{site_id}/plans/{job_id}", headers=headers).json()
                if item["status"] in {"completed", "failed"}:
                    break
                time.sleep(0.05)
            assert item["status"] == "completed", item
            assert item["kind"] == "edit" and item["result"]["edit"]["pages_changed"] == ["home"]
            assert item["result"]["approved_actions"][0]["action"]["parameters"]["edit_id"] == job_id
            other = client.post("/v2/sites/connect", json={"site_url": "https://other.test", "bridge_version": "0.16.0"}).json()
            assert client.post(f"/v2/sites/{other['site_id']}/edits", json=payload,
                               headers={"Authorization": f"Bearer {other['site_token']}"}).status_code == 409
    finally:
        monkeypatch.setattr(api, "repository", old_repo)
    # Retention: an old newest plan per site stays; older ones go.
    from datetime import timedelta
    from sqlalchemy import update
    from app.repository import _jobs, _now
    repo.put({"job_id": "old-" + "1" * 32, "site_id": "s2", "status": "completed"})
    repo.put({"job_id": "older-" + "1" * 30, "site_id": "s2", "status": "completed"})
    with repo.engine.begin() as con:
        con.execute(update(_jobs).where(_jobs.c.job_id == "old-" + "1" * 32).values(updated_at=_now() - timedelta(days=40)))
        con.execute(update(_jobs).where(_jobs.c.job_id == "older-" + "1" * 30).values(updated_at=_now() - timedelta(days=50)))
    repo.cleanup(14)
    assert repo.get("old-" + "1" * 32, "s2") and repo.get("older-" + "1" * 30, "s2") is None
    repo.close()


def test_bridge_applies_edits_in_place_with_guard_and_undo():
    bridge = (PLUGIN / "includes/class-thesis-ai-bridge.php").read_text()
    cloud = (PLUGIN / "includes/class-thesis-ai-cloud.php").read_text()
    admin = (PLUGIN / "includes/class-thesis-ai-bridge-admin.php").read_text()
    assert "'site_edits' => 1" in bridge and "'elementor-apply-page-edit' => [" in bridge
    assert "'elementor-apply-page-edit' => ['title', 'slug', 'elements', 'settings', 'edit_id']" in bridge
    # Baseline hash after every AI save, refusal on manual edits, undo copy before saving.
    ensure = bridge[bridge.index("private static function do_elementor_ensure_draft_page"):bridge.index("public static function elementor_hash")]
    assert "update_post_meta($page_id, self::META_AI_HASH, self::elementor_hash($page_id));" in ensure
    assert "'thesis_ai_owner_edited'" in bridge and "!self::$allow_owner_overwrite" in bridge
    assert bridge.index("update_post_meta($page_id, self::META_UNDO") < bridge.index("$saved = $document->save(['settings' => $settings, 'elements' => $sanitized]);")
    assert "wc_get_page_id('shop')" in bridge and "'_thesis_ai_generated', true) !== '1'" in bridge
    assert "'thesis_ai_undo_conflict'" in bridge
    # Edit lifecycle: never a paid rebuild on a lost job, never replaces the last build on failure.
    assert "Never turn a lost edit into a new paid full build." in cloud
    assert "A failed edit never replaces the last successful build summary." in cloud
    assert "'plan_job_id' => (string)($active['job_id'] ?? '')" in cloud
    assert "Thesis_AI_Bridge::$allow_owner_overwrite = false;" in cloud
    assert "check_admin_referer($nonce_action)" in admin
    assert "self::require_admin('thesis_ai_edit');" in admin and "self::require_admin('thesis_ai_undo_edit');" in admin
    assert "wp_nonce_field('thesis_ai_edit')" in admin and "wp_nonce_field('thesis_ai_undo_edit')" in admin


def test_edit_round_trip_passes_the_normal_verification():
    from app.agents.runtime import MockAgentRuntime
    from app.models import SiteSnapshot
    from app.pull_workflow import PullPlanningWorkflow
    from app.tools.wordpress import MockWordPressExecutor
    from test_pull_workflow import _empty_snapshot
    settings = Settings(agent_mode="mock", auto_approve_medium_risk=True, max_repair_loops=2, enable_visual_qa=False)
    workflow = PullPlanningWorkflow(settings, MockAgentRuntime())
    bundle = asyncio.run(workflow.plan("Створи простий сайт стоматології", "elementor", _empty_snapshot()))
    executor = MockWordPressExecutor()

    def execute(items):
        out = []
        for item in items:
            result = asyncio.run(executor.execute(BuildAction.model_validate(item["action"])))
            out.append({"action": item["action"], "policy": item["policy"], "executed": True, "result": result, "error": None, "attempt": 1})
        return out

    execute(bundle["approved_actions"])
    snapshot = SiteSnapshot.model_validate(asyncio.run(executor.execute(BuildAction(
        ability="thesis-ai-bridge/get-site-snapshot", parameters={}, rationale="edit"))))
    snapshot = snapshot.model_copy(update={"bridge_contract": CONTRACT})
    edited = asyncio.run(run_edit(bundle, "Зроби секцію 2 темною і мінімальний підвал", snapshot, settings=settings,
                                  edit_id=EDIT_ID, base_job_id="b" * 36))
    abilities = [x["action"]["ability"] for x in edited["approved_actions"]]
    assert abilities == ["thesis-ai-bridge/elementor-apply-page-edit", "thesis-ai-bridge/apply-site-design"], edited["edit"]
    executions = execute(edited["approved_actions"])
    after = SiteSnapshot.model_validate(asyncio.run(executor.execute(BuildAction(
        ability="thesis-ai-bridge/get-site-snapshot", parameters={}, rationale="verify"))))
    result = asyncio.run(workflow.verify(bundle=edited, executions=executions, verification_snapshot=after, repair_attempts=0))
    assert result["quality_report"]["passed"] is True, result["quality_report"]
    assert result["repair_actions"] == []
