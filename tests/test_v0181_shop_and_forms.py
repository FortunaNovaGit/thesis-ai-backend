"""v0.18.1: designed Shop archive (without touching the Shop page) and a real contact form."""
from __future__ import annotations

import asyncio
import json
import pathlib

from app.action_validation import validate_action
from app.agents.runtime import (MockAgentRuntime, architecture_to_application_spec, compile_build_plan,
                                normalize_architecture, reconcile_experience)
from app.capabilities import resolve_capabilities
from app.component_library import booking
from app.models import DesignSystem, SectionContentSpec, SiteSnapshot


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get("elements", []))


def _snapshot(*, shop_parts=True, cf7=False, plugin_management=True):
    plugins = [{"slug": "woocommerce", "active": True}, {"slug": "elementor", "active": True}]
    if cf7:
        plugins.append({"slug": "contact-form-7", "active": True})
    contract = {"bridge_version": "0.18.1", "plugin_management_enabled": plugin_management,
                "filesystem_method": "direct", "abilities": []}
    if shop_parts:
        contract["shop_parts"] = 1
    return SiteSnapshot(site_info={"theme_slug": "hello-elementor"}, plugins=plugins,
                        structure={"active_theme_slug": "hello-elementor"},
                        pages=[{"id": 42, "slug": "shop", "status": "publish", "ai_generated": False}],
                        bridge_contract=contract)


def _plan(snap, request="Створи магазин шоколадних цукерок з Головною, Магазином і Контактами", forms_possible=True):
    async def run():
        rt = MockAgentRuntime()
        brief = await rt.orchestrate(request, "elementor")
        brief = brief.model_copy(update={"requested_pages": ["Головна", "Магазин", "Контакти"]})
        arch = await rt.architect(brief, {"site_info": snap.site_info, "plugins": snap.plugins})
        arch = normalize_architecture(brief, arch, forms_possible=forms_possible)
        resolutions = resolve_capabilities(arch, snap, "elementor")
        app = architecture_to_application_spec(brief, arch, resolutions)
        exp = reconcile_experience(brief, arch, await rt.design(brief, arch, request_text=request))
        return arch, compile_build_plan(app, exp, snap, "elementor", user_request=request)
    return asyncio.run(run())


def test_shop_design_becomes_templates_and_shop_page_is_untouched():
    _, plan = _plan(_snapshot())
    parts = [a for a in plan.actions if a.ability == "thesis-ai-bridge/elementor-ensure-shop-part"]
    assert [a.parameters["slug"] for a in parts][0] == "shop-top"
    assert all(a.parameters["elements"] for a in parts)
    # the WooCommerce Shop page itself is still never overwritten
    assert not any(a.parameters.get("slug") == "shop" and a.ability.endswith("ensure-draft-page") for a in plan.actions)
    top = parts[0].parameters["elements"]
    # the intro carries the Shop H1; the closing part never adds a second H1
    h1 = [n for n in walk(top) if n.get("widgetType") == "heading" and n.get("settings", {}).get("header_size") == "h1"]
    assert len(h1) == 1
    for extra in parts[1:]:
        assert not [n for n in walk(extra.parameters["elements"]) if n.get("settings", {}).get("header_size") == "h1"]
    for action in parts:
        assert validate_action(action.ability, action.parameters) is None


def test_old_bridge_without_shop_parts_keeps_previous_behaviour():
    _, plan = _plan(_snapshot(shop_parts=False))
    assert not any(a.ability == "thesis-ai-bridge/elementor-ensure-shop-part" for a in plan.actions)


def test_contact_page_gets_a_real_form_when_plugin_can_exist():
    arch, plan = _plan(_snapshot(cf7=True))
    contact = next(p for p in arch.pages if p.slug == "contact")
    assert "booking" in contact.section_goals
    assert any(c.capability == "forms" for c in arch.capabilities)
    assert any(a.ability == "thesis-ai-bridge/ensure-contact-form" for a in plan.actions)
    page = next(a for a in plan.actions if a.ability.endswith("elementor-ensure-draft-page") and a.parameters["slug"] == "contact")
    shortcodes = [n["settings"]["shortcode"] for n in walk(page.parameters["elements"]) if n.get("widgetType") == "shortcode"]
    assert '[contact-form-7 title="AI Contact"]' in shortcodes


def test_no_broken_shortcode_when_no_form_plugin_is_possible():
    from app.agents.runtime import _normalize_architecture
    from app.models import ArchitectureBundle, PageIntent, ProjectBrief
    brief = ProjectBrief(site_type="business", primary_goal="Сайт студії")
    base = _plan(_snapshot())[0]
    arch = base.model_copy(update={"pages": [p.model_copy(update={"section_goals": [g for g in p.section_goals if g != "booking"]})
                                             for p in base.pages]})
    plain = brief.model_copy(update={"requirements": []})
    no_forms = _normalize_architecture(plain, arch, forms_possible=False)
    with_forms = _normalize_architecture(plain, arch, forms_possible=True)
    assert "booking" in next(p for p in with_forms.pages if p.slug == "contact").section_goals
    assert "booking" not in next(p for p in no_forms.pages if p.slug == "contact").section_goals
    section = SectionContentSpec(section_type="booking", heading="Залиште заявку", body="Напишіть, що вас цікавить.")
    assert "contact-form-7" not in json.dumps(booking(section, DesignSystem(), forms_ready=False))
    assert "contact-form-7" in json.dumps(booking(section, DesignSystem(), forms_ready=True))


def test_shop_part_is_policy_registered_and_strictly_validated():
    import inspect
    from app import policy
    assert "thesis-ai-bridge/elementor-ensure-shop-part" in inspect.getsource(policy)
    assert validate_action("thesis-ai-bridge/elementor-ensure-shop-part",
                           {"title": "x", "slug": "shop", "elements": [{"elType": "container"}], "settings": {}}) is not None


def test_bridge_storefront_contract_and_safety():
    root = pathlib.Path("plugin/thesis-ai-bridge")
    if not root.exists():
        root = pathlib.Path("../src-bridge/thesis-ai-bridge")
    bridge = (root / "includes/class-thesis-ai-bridge.php").read_text(encoding="utf-8")
    store = (root / "includes/class-thesis-ai-storefront.php").read_text(encoding="utf-8")
    main = (root / "thesis-ai-bridge.php").read_text(encoding="utf-8")
    assert "'shop_parts' => 1" in bridge and "do_elementor_ensure_shop_part" in bridge
    assert "'elementor_library'" in bridge and "kept_owner_version" in bridge  # owner edits are never overwritten
    assert "Thesis_AI_Storefront::init();" in main
    # leads are saved before mail, and a failed mail never shows an error when the lead is stored
    assert "wpcf7_before_send_mail" in store and "wpcf7_feedback_response" in store
    assert "'public' => false" in store and "do_not_allow" in store
    # drafts are a preview for editors only
    assert "current_user_can('edit_pages')" in store and "publish_parts" in store
