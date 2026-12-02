from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict


class AgentRole(str, Enum):
    ORCHESTRATOR = "orchestrator"
    ARCHITECT = "architect_capability"
    DESIGN = "design_content_seo"
    BUILDER = "wordpress_implementation"
    QUALITY = "quality_security"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PolicyOutcome(str, Enum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    BLOCK = "block"


Renderer = Literal["elementor", "gutenberg", "auto"]


class TaskItem(BaseModel):
    id: str
    title: str
    agent: AgentRole
    depends_on: list[str] = Field(default_factory=list)
    expected_output: str


class TaskPlan(BaseModel):
    project_summary: str
    tasks: list[TaskItem]


class SiteSnapshot(BaseModel):
    site_info: dict[str, Any] = Field(default_factory=dict)
    pages: list[dict[str, Any]] = Field(default_factory=list)
    plugins: list[dict[str, Any]] = Field(default_factory=list)
    themes: list[dict[str, Any]] = Field(default_factory=list)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    structure: dict[str, Any] = Field(default_factory=dict)
    bridge_contract: dict[str, Any] = Field(default_factory=dict)
    media: list[dict[str, Any]] = Field(default_factory=list)
    commerce: dict[str, Any] = Field(default_factory=dict)

    def plugin_state(self, slug: str) -> dict[str, Any] | None:
        for plugin in self.plugins:
            if str(plugin.get("slug", "")) == slug:
                return plugin
        approved = self.capabilities.get("approved_plugins", {})
        if isinstance(approved, dict) and isinstance(approved.get(slug), dict):
            return approved[slug]
        return None

    def theme_state(self, slug: str) -> dict[str, Any] | None:
        for theme in self.themes:
            if str(theme.get("slug", "")) == slug:
                return theme
        return None


# ---------- v0.7 structured cross-agent artifacts ----------


class ProjectBrief(BaseModel):
    site_type: str
    language: str = "uk"
    primary_goal: str
    # Server-injected per-build creative diversity cue, not visitor-facing copy.
    creative_seed: str = ""
    secondary_goals: list[str] = Field(default_factory=list)
    audiences: list[str] = Field(default_factory=list)
    tone: str = "professional"
    renderer: Renderer = "elementor"
    requested_pages: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    known_facts: dict[str, str] = Field(default_factory=dict)
    missing_facts: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class PageRequirement(BaseModel):
    name: str
    slug: str
    purpose: str
    required_sections: list[str] = Field(default_factory=list)


class PageIntent(BaseModel):
    name: str
    slug: str
    purpose: str
    search_intent: str = ""
    primary_cta: str = ""
    primary_cta_url: str = ""
    section_goals: list[str] = Field(default_factory=list)


class ContentTypeSpec(BaseModel):
    name: str
    implementation: Literal["page", "post", "cpt", "woocommerce_product"]
    fields: list[str] = Field(default_factory=list)


class CapabilityRequirement(BaseModel):
    capability: str
    reason: str
    priority: Literal["required", "optional"] = "required"


class CapabilityResolution(BaseModel):
    capability: str
    source: Literal["core", "existing_plugin", "approved_plugin", "unavailable"]
    action: Literal["reuse", "activate", "install", "none"] = "none"
    plugin_slug: str | None = None
    reason: str


class ContentMatrixRow(BaseModel):
    page_slug: str
    page_goal: str
    search_intent: str = ""
    primary_cta: str = ""
    secondary_cta: str = ""
    key_messages: list[str] = Field(default_factory=list)
    internal_links: list[str] = Field(default_factory=list)


class ArchitectureBundle(BaseModel):
    site_title: str
    tagline: str = ""
    theme_slug: str = "hello-elementor"
    pages: list[PageIntent]
    capabilities: list[CapabilityRequirement] = Field(default_factory=list)
    content_types: list[ContentTypeSpec] = Field(default_factory=list)
    content_matrix: list[ContentMatrixRow] = Field(default_factory=list)
    security_requirements: list[str] = Field(default_factory=list)
    performance_requirements: list[str] = Field(default_factory=list)


class PluginPlanItem(BaseModel):
    capability: str
    plugin_slug: str
    reason: str
    approved_catalogue_required: bool = True


# Kept as the normalized runtime/application contract consumed by the compiler
# and by the existing WordPress plugin UI.
class ApplicationSpec(BaseModel):
    site_type: str
    site_title: str
    tagline: str = ""
    language: str = "uk"
    theme_slug: str = "hello-elementor"
    goals: list[str]
    pages: list[PageRequirement]
    features: list[str]
    content_types: list[ContentTypeSpec] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    plugin_plan: list[PluginPlanItem] = Field(default_factory=list)
    security_requirements: list[str] = Field(default_factory=list)
    performance_requirements: list[str] = Field(default_factory=list)


class SeoSpec(BaseModel):
    slug: str
    title: str
    meta_description: str
    h1: str
    internal_link_targets: list[str] = Field(default_factory=list)
    schema_types: list[str] = Field(default_factory=list)


class SectionContentSpec(BaseModel):
    section_type: str
    # component_key selects a deterministic component from the local library.
    # The LLM chooses the semantic component; it never writes raw Elementor JSON.
    component_key: str = "content_basic"
    section_goal: str = ""
    eyebrow: str = ""
    heading: str
    body: str = ""
    items: list[str] = Field(default_factory=list)
    cta_label: str | None = None
    cta_url: str | None = None
    # v0.12: optional quieter second action (e.g. "Як замовити" -> #process).
    secondary_cta_label: str | None = None
    secondary_cta_url: str | None = None
    style_variant: Literal["default", "soft", "accent", "dark"] = "default"


class PageExperienceSpec(BaseModel):
    page_name: str
    page_slug: str = ""
    page_goal: str = ""
    sections: list[str]
    section_specs: list[SectionContentSpec] = Field(default_factory=list)
    content_guidance: list[str] = Field(default_factory=list)
    responsive_notes: list[str] = Field(default_factory=list)
    accessibility_notes: list[str] = Field(default_factory=list)
    seo: SeoSpec


class DesignSystem(BaseModel):
    primary: str = "#1D4ED8"
    accent: str = "#0EA5E9"
    background: str = "#FFFFFF"
    surface: str = "#F8FAFC"
    text: str = "#0F172A"
    muted: str = "#475569"
    heading_font: str = "Manrope"
    body_font: str = "Inter"
    container_width: int = 1180
    section_spacing: int = 88
    radius: int = 18


class CreativeDirection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """One proposed original direction; NOT a pre-authored website template."""
    id: str = Field(min_length=2, max_length=40, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=4, max_length=100)
    narrative: str = Field(min_length=20, max_length=500)
    composition: str = Field(min_length=12, max_length=300)
    typographic_contrast: str = Field(min_length=8, max_length=200)
    visual_motif: str = Field(min_length=8, max_length=200)


class SectionLayoutSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """Bounded Elementor-native geometry, not arbitrary HTML/CSS/JS."""
    section_index: int = Field(ge=0, le=30)
    composition: Literal["split", "stacked", "centered", "offset"] = "split"
    media_position: Literal["start", "end"] = "end"
    text_width_pct: int = Field(default=55, ge=35, le=70)
    max_width: int = Field(default=1200, ge=720, le=1440)
    vertical_space: int = Field(default=88, ge=36, le=168)
    art_ratio: Literal["square", "portrait", "landscape", "wide"] = "portrait"
    motif: Literal["none", "halo", "lines", "frame", "gradient"] = "none"
    card_columns: int = Field(default=3, ge=1, le=4)
    heading_emphasis: Literal["calm", "balanced", "dramatic"] = "balanced"
    # Independent primitives per section, composed by the Creative Director.
    # No fixed site template or LLM-supplied executable CSS is accepted.
    card_presentation: Literal["grid", "bento", "list", "timeline"] = "grid"
    surface_treatment: Literal["canvas", "tinted", "bordered"] = "canvas"
    content_alignment: Literal["start", "center"] = "start"
    visual_treatment: Literal["abstract", "typography", "media"] = "abstract"
    accent_detail: Literal["none", "rule", "index"] = "none"
    # v0.10 visual composition: AI selects semantics, compiler owns CSS.
    hero_scene: Literal["auto", "editorial", "cinematic", "collage", "poster", "typographic"] = "auto"
    hero_motion: Literal["none", "subtle"] = "none"
    hero_height: Literal["standard", "tall", "fullscreen"] = "standard"


class PageLayoutSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_slug: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9_-]+$")
    sections: list[SectionLayoutSpec] = Field(min_length=1, max_length=30)


class GenerativeDesignSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """Produced by the existing Creative Director (third agent), no sixth agent."""
    candidates: list[CreativeDirection] = Field(min_length=2, max_length=3)
    selected_direction_id: str
    selection_reason: str = Field(min_length=12, max_length=500)
    page_layouts: list[PageLayoutSpec] = Field(min_length=1, max_length=15)

    def selected(self) -> CreativeDirection:
        ids = [x.id for x in self.candidates]
        if len(set(ids)) != len(ids) or self.selected_direction_id not in ids:
            raise ValueError("Creative direction IDs must be unique and selected ID must exist")
        return next(item for item in self.candidates if item.id == self.selected_direction_id)


class ExperienceSpec(BaseModel):
    design_direction: str
    design_system: DesignSystem = Field(default_factory=DesignSystem)
    component_rules: list[str] = Field(default_factory=list)
    pages: list[PageExperienceSpec]
    generative_design: GenerativeDesignSpec | None = None
    # Discriminator: older mock/generative artifacts need legacy reconciliation;
    # page-by-page Creative Director artifacts must never receive canned sections.
    generation_contract: Literal["creative_page_v093"] | None = None
    # v0.16: owner edits by words may pin the header/footer style
    # (plain enum values; validated again by ChromeParams).
    chrome_overrides: dict[str, str] = Field(default_factory=dict)
    # v0.18: id of the taste-library art direction this site develops ('' = legacy).
    art_direction: str = ""
    # True once the owner changed colours/fonts by words: the legacy industry
    # preset must then never overwrite the owner's palette again.
    design_locked: bool = False


class BuildAction(BaseModel):
    ability: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    rationale: str


class BuildPlan(BaseModel):
    actions: list[BuildAction]


class PolicyDecision(BaseModel):
    ability: str
    risk: RiskLevel
    outcome: PolicyOutcome
    reason: str


class ActionExecution(BaseModel):
    action: BuildAction
    policy: PolicyDecision
    executed: bool
    result: Any | None = None
    error: str | None = None
    attempt: int = 1


class QualityIssue(BaseModel):
    id: str
    category: Literal["functional", "visual", "seo", "content", "accessibility", "performance", "security"]
    severity: Literal["low", "medium", "high", "critical"]
    description: str
    responsible_agent: AgentRole
    suggested_fix: str


class QualityReport(BaseModel):
    passed: bool
    summary: str
    checks_performed: list[str]
    issues: list[QualityIssue] = Field(default_factory=list)


class AgentCallUsage(BaseModel):
    agent: str
    model: str
    requests: int = 1
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class AgentUsage(BaseModel):
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    calls: list[AgentCallUsage] = Field(default_factory=list)

    def add(self, other: "AgentUsage") -> None:
        self.requests += other.requests
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.total_tokens += other.total_tokens
        self.estimated_cost_usd = round(self.estimated_cost_usd + other.estimated_cost_usd, 6)
        self.calls.extend(other.calls)


class BudgetState(BaseModel):
    max_cost_usd: float
    max_total_tokens: int
    max_llm_calls: int
    used_cost_usd: float = 0.0
    used_total_tokens: int = 0
    used_llm_calls: int = 0
    remaining_cost_usd: float = 0.0
    remaining_tokens: int = 0
    remaining_calls: int = 0


class ProjectRun(BaseModel):
    run_id: str
    user_request: str
    renderer: Renderer = "elementor"
    project_brief: ProjectBrief | None = None
    task_plan: TaskPlan | None = None
    site_snapshot: SiteSnapshot | None = None
    architecture: ArchitectureBundle | None = None
    capability_resolutions: list[CapabilityResolution] = Field(default_factory=list)
    application_spec: ApplicationSpec | None = None
    experience_spec: ExperienceSpec | None = None
    build_plan: BuildPlan | None = None
    executions: list[ActionExecution] = Field(default_factory=list)
    verification_snapshot: SiteSnapshot | None = None
    quality_reports: list[QualityReport] = Field(default_factory=list)
    usage: AgentUsage = Field(default_factory=AgentUsage)
    repair_attempts: int = 0
    status: Literal["created", "inspected", "planned", "specified", "built", "needs_approval", "repairing", "failed", "passed"] = "created"
