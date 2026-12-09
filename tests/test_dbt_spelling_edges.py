# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Edge cases for #255, run on its branch and removed before the merge.

None of these is a kind `AGENTS.md` keeps on `main`; each is recorded in the
pull request body with the commit that held it.
"""

from __future__ import annotations

import json

import pytest

from test_dbt_spelling import REGISTRY, dbt_spelling


def test_a_default_holding_commas_is_one_parameter():
    text = "{% test t(model, cols=['a', 'b'], f=g(1, 2), quote=True) %}{% endtest %}"
    assert dbt_spelling.test_definitions(text) == {"t": ["model", "cols", "f", "quote"]}


def test_a_dash_trimmed_definition_is_read():
    assert dbt_spelling.test_definitions("{%- test t(model, x) -%}") == {"t": ["model", "x"]}


def test_a_fetch_is_retried_before_its_failure_is_the_runs(monkeypatch):
    calls = []

    def refuse(url, timeout):
        calls.append(url)
        raise OSError("refused")

    monkeypatch.setattr(dbt_spelling.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(dbt_spelling.time, "sleep", lambda seconds: None)
    with pytest.raises(OSError):
        dbt_spelling.fetch_url("https://example.invalid/x")
    assert len(calls) == dbt_spelling.ATTEMPTS


def test_the_schemas_read_at_the_newest_head_through_the_same_fetch():
    """What #257 will do: the same fetch at another revision, unchecked."""

    schemas = {
        pin["name"]: json.loads(dbt_spelling.fetch(pin, "main"))
        for pin in REGISTRY["pins"] if pin["holds"] == "schema"
    }
    print(dbt_spelling.read_side(REGISTRY, schemas))
    assert set(schemas) == {"latest", "latest_fusion"}
