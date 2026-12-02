"""Test defaults: the v0.15 visual review launches Chromium, so it is opt-in
inside the suite (tests/test_v015_visual_review.py enables it explicitly)."""
import os

os.environ.setdefault("ENABLE_VISUAL_QA", "false")
