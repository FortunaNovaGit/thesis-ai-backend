"""v0.18 offline preview: one mock site rendered in different art directions.

Mock copy is the same deterministic fixture for every run (no API); what changes
is the direction chosen from the owner's words: fonts, palette, rhythm, layout.
Usage (QA container, backend root): python qa/taste_preview.py ../evidence/v018
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.runtime import MockAgentRuntime, reconcile_experience  # noqa: E402
from app.visual_review import _page_html  # noqa: E402

REQUESTS = {
    "coffee-warm": "Сайт кав'ярні у Львові: головна, меню, контакти",
    "clinic-calm": "Сайт стоматологічної клініки: головна, послуги, контакти",
    "lawyer-expert": "Сайт адвокатського бюро: головна, практики, контакти",
    "studio-bold": "Портфоліо фотографа. Настрій дизайну: Сміливий і яскравий",
    "shop-night": "Магазин цукерок. Настрій дизайну: Темний розкішний",
}


async def main(out: Path) -> None:
    from playwright.async_api import async_playwright
    out.mkdir(parents=True, exist_ok=True)
    rt = MockAgentRuntime()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--no-sandbox"])
        for name, request in REQUESTS.items():
            brief = await rt.orchestrate(request, "elementor")
            arch = await rt.architect(brief, {})
            exp = reconcile_experience(brief, arch, await rt.design(brief, arch, request_text=request))
            html = _page_html(exp, "home", [], [], {})
            page = await browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=0.5,
                                          reduced_motion="reduce")  # scroll reveal needs real scrolling
            await page.set_content(html, wait_until="networkidle")
            await page.wait_for_timeout(400)
            await page.screenshot(path=str(out / f"{name}.jpg"), type="jpeg", quality=72, full_page=True)
            await page.close()
            print(name, exp.art_direction, exp.design_system.heading_font, exp.design_system.primary)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else "qa/taste-evidence")))
