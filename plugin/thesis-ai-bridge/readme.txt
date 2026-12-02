=== Thesis AI Bridge ===
Contributors: thesis-prototype
Tags: ai, elementor, abilities-api, automation, wordpress
Requires at least: 6.6
Requires PHP: 8.0
Stable tag: 0.18.1
License: GPLv2 or later

Controlled local WordPress execution layer for a five-agent master's thesis prototype.

== Description ==

Version 0.11.0 adds safe generative Elementor section geometry and responsive artwork while retaining the v0.8.5 WordPress Pull executor:

* Five-role artifact pipeline: Orchestrator, Architect/Capability, Design/Content/SEO, deterministic WordPress Implementation, Quality/Security.
* WordPress background worker continues builds even if the admin tab is refreshed, backgrounded or closed.
* Browser polling is an observer with a stale-worker fallback for hosts where loopback cron is delayed.
* Richer Elementor component library and site-wide DesignSystem application.
* Actual Elementor headings, buttons, shortcodes and text signals are returned to QA.
* Draft-first is expected and does not count as a QA defect.
* Approved plugin/theme execution, SEO, menu, homepage, forms, WooCommerce/ACF foundations remain policy-controlled.
* No SSH, raw SQL, shell or arbitrary filesystem abilities are exposed to the LLM.

== Installation ==

1. Upload and activate the plugin.
2. Open AI Website Builder.
3. Connect the Render backend once.
4. Ensure Render has OPENAI_API_KEY and AGENT_MODE=auto for real agents.
5. Describe the website and start the build.
6. Keep the builder page open or return later; build state is persisted in WordPress.
7. Review generated drafts in Elementor.
8. Publish only after explicit administrator confirmation.

== v0.18.1 Shop design & working contact form ==
* The AI's Shop design is shown around the WooCommerce product archive as two editable Elementor templates (Templates → Saved Templates); the Shop page itself is never overwritten. Templates go live when the site is published.
* An empty catalogue shows a designed, honest "catalogue coming" block with a link to contacts.
* The Contacts page always gets a real contact form when Contact Form 7 is active or installable.
* Every form submission is saved privately under AI Website Builder → Заявки before e-mail is sent; if the host cannot send mail, the visitor still sees a success message and the owner sees a warning.

== v0.18.0 Taste library ==
* The AI designer now works from a reviewed library of 10 art directions (type pairs, palettes, rhythm, a signature move, anti-patterns), matched to the business niche and the chosen design mood.
* Layout-only rhythm fixes stop template repetition; generic phrases are reported to the AI art director.
* The site card in the admin shows the chosen style.
* Default per-build AI budget raised (80k tokens, 16 calls, $1.00) so the art director has room to run.

== v0.17.0 Product admin & design polish ==

* Owner journey (connect → describe → build → review & publish → edit by words), state-based dashboard, "Your site" card with preview/Elementor/publish, example prompts and design moods, plain-language progress; technical details folded away.
* Site design: editorial numerals for photo-less product cards, scroll reveal (progressive enhancement, reduced-motion safe), grain/light on dark bands, hover depth, balanced headings, visible focus.

== v0.16.0 Edits by words ==

* Requires backend 0.16.0. New "Правки словами" card: type "зроби Hero темнішим", "FAQ по центру", "прибери секцію з командою", "акцентний колір зелений", "темний підвал".
* The backend turns the request into bounded operations (tone, layout, order, owner-written texts, colours, fonts, radius, header/footer styles) — never HTML/CSS/JS — and re-checks the editorial gate and the rendered page.
* Only changed AI pages are updated in place (published pages stay published); pages you edited by hand in Elementor are not overwritten unless you allow it; one-click undo restores the pages and the design.

== v0.15.0 Designer's eyes ==
* Shows the backend visual review in "Останній результат": design score before/after, automatic fixes, remaining remarks.
* Requires backend 0.15.0 (renders the Home draft in Chromium and lets an art-director model apply bounded fixes before anything reaches WordPress).

== v0.14.0 Site chrome ==
* Designed header (4 styles) and footer (3 styles) rendered by the Bridge on AI pages and WooCommerce pages, with Hello Elementor.
* Style follows the home composition; text comes only from the validated plan. Editable in Thesis AI → "Шапка і підвал".
* Requires backend 0.14.0 to receive header/footer settings.

== v0.13.0 Auto Imagery ==
* AI images are generated automatically for every page opening and image-friendly section (up to 10 per build) unless the owner chooses "existing photos only".
* Owner-selected photos always take priority; generated images are native, replaceable Elementor Image widgets labelled as AI concepts.
* If image generation is not enabled on the backend, or a batch fails, the site is built without AI images instead of failing.
* Requires backend 0.13.0.

== v0.12.0 Rich Visual System ==
* New scoped stylesheet assets/rich-sections.css (only AI-owned pages, only sections compiled by backend 0.12).
* Sanitizer accepts native responsive font sizes, widget CSS classes (_css_classes) and in-page anchors (_element_id).
* Site design prints --tai-heading-font / --tai-body-font tokens.
* Requires backend 0.12.0 for the new look; older plans keep their previous look.

== v0.11.0 Hero Visual Composer ==

The WordPress Bridge now loads a scoped visual-composer.css stylesheet on AI-owned pages. It supports native Elementor editable Hero scenes selected by the Creative Director and an optional second WordPress attachment for owner-supplied collages. No arbitrary AI-generated HTML, CSS or JavaScript is executed. This is a staging preview; production quality must be verified in the actual editor.
