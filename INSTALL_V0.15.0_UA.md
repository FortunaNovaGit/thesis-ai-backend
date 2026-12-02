# Thesis AI v0.15.0 — оновлення та тест

1. Backend: розпакуй `thesis-ai-backend-v0.15.0.zip` поверх репозиторію. **Переконайся, що папка `plugin/thesis-ai-bridge/assets` є в репозиторії** (Dockerfile її копіює). Commit/push.
2. Render зробить Docker-збірку довше, ніж зазвичай (ставиться Chromium).
3. Render → Environment (рекомендовано): `MAX_TOTAL_LLM_TOKENS=45000`. Секрети не змінюй.
4. `/health`: `version=0.15.0`, `features.visual_review=art_director_v1`.
5. WordPress: Upload `thesis-ai-bridge-v0.15.0.zip` → Replace current with uploaded.
6. Запусти build. У журналі має з'явитися етап «Art director is reviewing rendered screenshots…».
7. Після завершення: Thesis AI → «Останній результат» → блок «Перевірка дизайну по скриншотах»: оцінка, виправлення, зауваження.
8. Якщо там «Не виконано: Chromium could not start» — подивись логи Render (пам'ять). Тимчасово можна `ENABLE_VISUAL_QA=false`.
