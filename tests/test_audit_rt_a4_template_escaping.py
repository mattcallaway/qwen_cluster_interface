"""RT-A4 / AUD-0038: values interpolated into innerHTML templates must be HTML-escaped (static template check)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

TEMPLATES = {
    "chat.html": Path("app/templates/chat.html"),
    "observatory.html": Path("app/templates/observatory.html"),
}

# Fields that can carry text from workers, models, knowledge/research content, alerts or uploaded files.
UNSAFE_FIELDS = (
    "model", "worker_id", "title", "description", "observation", "likely_explanation", "recommended_action",
    "name", "category", "metric_name", "operator", "severity", "preview", "trust_level",
    "rendered_prompt_preview", "project_name",
)
RAW_INTERPOLATION = re.compile(r"\$\{\s*[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*\.(?:%s)\s*(?:\|\|[^}]*)?\}" % "|".join(UNSAFE_FIELDS))


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_templates_define_escape_helper(name):
    assert "function esc(" in TEMPLATES[name].read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_no_raw_untrusted_field_interpolation(name):
    text = TEMPLATES[name].read_text(encoding="utf-8")
    offenders = [m.group(0) for m in RAW_INTERPOLATION.finditer(text)]
    assert offenders == [], f"{name}: unescaped interpolations: {offenders}"


def test_acknowledge_button_does_not_inline_ids_into_js():
    text = TEMPLATES["observatory.html"].read_text(encoding="utf-8")
    assert "acknowledgeAlert('${" not in text
    assert "this.dataset.alertId" in text


def test_chat_error_branch_escapes_exception_text():
    text = TEMPLATES["chat.html"].read_text(encoding="utf-8")
    assert "' + err + '" not in text
