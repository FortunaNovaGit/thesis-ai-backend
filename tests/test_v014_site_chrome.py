"""v0.14 designed header/footer: planning, validation, Bridge wiring (offline)."""
from pathlib import Path

from app.action_validation import validate_action
from app.agents.runtime import compile_build_plan
from app.models import (ApplicationSpec, DesignSystem, ExperienceSpec, PageLayoutSpec, SectionLayoutSpec,
                        SiteSnapshot)
from app.site_chrome import choose_footer_style, choose_header_style, plan_site_chrome
from test_v011_media_pipeline import sample_bundle

PLUGIN = Path(__file__).resolve().parents[1] / "plugin/thesis-ai-bridge"


def _plan(contract):
    snapshot, bundle = sample_bundle()
    snap = snapshot.model_copy(update={"bridge_contract": contract})
    plan = compile_build_plan(ApplicationSpec.model_validate(bundle["application_spec"]),
                              ExperienceSpec.model_validate(bundle["experience_spec"]), snap, "elementor",
                              user_request=bundle["user_request"])
    return next(a for a in plan.actions if a.ability == "thesis-ai-bridge/apply-site-design")


def test_chrome_is_sent_only_to_bridges_that_render_it():
    old = _plan({"abilities": []})
    assert "chrome" not in old.parameters
    new = _plan({"abilities": [], "site_chrome": 1})
    chrome = new.parameters["chrome"]
    assert chrome["brand"] and chrome["header_style"] in {"solid", "overlay", "centered", "pill"}
    assert validate_action("thesis-ai-bridge/apply-site-design", new.parameters) is None


def test_header_style_follows_home_composition():
    ds = DesignSystem(radius=12)
    lay = lambda scene: PageLayoutSpec(page_slug="home", sections=[SectionLayoutSpec(section_index=0, hero_scene=scene)])
    assert choose_header_style(lay("cinematic"), ds) == "overlay"
    assert choose_header_style(lay("poster"), ds) == "overlay"
    assert choose_header_style(lay("typographic"), ds) == "centered"
    assert choose_header_style(lay("collage"), ds) == "pill"
    assert choose_header_style(lay("editorial"), ds) == "solid"
    assert choose_header_style(None, DesignSystem(radius=24)) == "pill"


def test_footer_continues_dark_finale_and_minimal_systems():
    exp = ExperienceSpec.model_validate(sample_bundle()[1]["experience_spec"])
    home = next(p for p in exp.pages if p.page_slug == "home")
    dark = home.model_copy(update={"section_specs": home.section_specs[:-1] + [
        home.section_specs[-1].model_copy(update={"style_variant": "dark"})]})
    light = home.model_copy(update={"section_specs": home.section_specs[:-1] + [
        home.section_specs[-1].model_copy(update={"style_variant": "default"})]})
    assert choose_footer_style(dark, DesignSystem()) == "dark"
    assert choose_footer_style(light, DesignSystem(radius=2)) == "minimal"
    assert choose_footer_style(light, DesignSystem(radius=14)) == "editorial"


def test_chrome_never_takes_an_unsafe_cta():
    _, bundle = sample_bundle()
    app = ApplicationSpec.model_validate(bundle["application_spec"])
    exp = ExperienceSpec.model_validate(bundle["experience_spec"])
    home = next(p for p in exp.pages if p.page_slug == "home")
    hero = home.section_specs[0].model_copy(update={"cta_label": "Купити", "cta_url": "https://evil.example/"})
    home = home.model_copy(update={"section_specs": [hero] + home.section_specs[1:]})
    chrome = plan_site_chrome(app, [home], DesignSystem(), {})
    assert chrome["cta_url"] == "" and chrome["cta_label"] == ""


def test_validation_rejects_bad_chrome():
    base = {"primary": "#111111", "accent": "#222222", "background": "#FFFFFF", "surface": "#F0F0F0",
            "text": "#111111", "muted": "#555555", "heading_font": "Lora", "body_font": "Manrope",
            "container_width": 1200, "radius": 12}
    ok = {**base, "chrome": {"brand": "Fortuna Nova", "cta_label": "До магазину", "cta_url": "/shop/"}}
    assert validate_action("thesis-ai-bridge/apply-site-design", ok) is None
    for chrome in ({"brand": "X", "cta_label": "Go", "cta_url": "javascript:alert(1)"},
                   {"brand": "X", "cta_label": "Go", "cta_url": "//evil.example"},
                   {"brand": "X", "header_style": "custom-html"},
                   {"brand": "X", "cta_url": "/shop/"},
                   {"brand": "X", "html": "<b>"}):
        assert validate_action("thesis-ai-bridge/apply-site-design", {**base, "chrome": chrome}) is not None


def test_bridge_renders_chrome_only_with_hello_and_in_scope():
    chrome = (PLUGIN / "includes/class-thesis-ai-site-chrome.php").read_text()
    bridge = (PLUGIN / "includes/class-thesis-ai-bridge.php").read_text()
    main = (PLUGIN / "thesis-ai-bridge.php").read_text()
    admin = (PLUGIN / "includes/class-thesis-ai-bridge-admin.php").read_text()
    assert "add_filter('hello_elementor_header_footer'" in chrome
    assert "get_template() === 'hello-elementor'" in chrome
    assert "'_thesis_ai_generated', true) === '1'" in chrome
    assert "check_admin_referer('thesis_ai_chrome')" in chrome and "current_user_can('manage_options')" in chrome
    # The owner's opt-out survives a rebuild.
    assert "if (isset($previous['enabled']) && !$previous['enabled']) { $chrome['enabled'] = false; }" in chrome
    assert "'radius', 'chrome']" in bridge and "'site_chrome' => 1" in bridge
    assert "class-thesis-ai-site-chrome.php" in main and "Thesis_AI_Site_Chrome::init();" in main
    assert "Thesis_AI_Site_Chrome::render_admin_card();" in admin
    css = (PLUGIN / "assets/site-chrome.css").read_text()
    rules = [r.split("{")[0].strip() for r in css.replace("}", "}\n").splitlines() if "{" in r]
    selectors = [s.strip() for r in rules for s in r.split(",") if s.strip()
                 and not s.strip().startswith(("@", "from", "to")) and s.strip() != ""]
    assert all(s.startswith("body.") for s in selectors), [s for s in selectors if not s.startswith("body.")]
