# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""A difference from exmergo-dex-core's schema-YAML reader kept on purpose,
held where it crosses into exmergo-dex-core's own types.

Under #250's ruling 3.3, a difference the owner rules kept is stated in the
docstring of the code that keeps it, with a case. The case for the versioned
`ref()` (ruling 3.4) needs no engine and sits in `tests/test_project.py`
beside the other relationship targets. This one needs the engine, since
what it holds is the value `to_project_definitions` hands to
exmergo-dex-core's `DeclaredKey`, so the file skips where the `[dex]` extra
is not installed, as `tests/test_executor.py` does.
"""

from __future__ import annotations

import pytest

from dagster_dex import DagsterProject, ProjectModel

pytest.importorskip("exmergo_dex_core", reason="the [dex] extra is not installed")

from dagster_dex.dex import to_project_definitions  # noqa: E402 - needs the engine

#: `dim_date.date` declares `unique` and `not_null`, and `dim_date.day`
#: declares `not_null` alone.
NOT_NULL = """\
models:
  - name: dim_date
    columns:
      - name: date
        data_tests:
          - unique
          - not_null
      - name: day
        data_tests:
          - not_null
"""


def test_a_key_crosses_with_not_null_false_and_not_null_alone_is_no_key():
    """#250's ruling 5.6, case (h) of #131, kept and documented: the docstring
    of `to_project_definitions` says why. exmergo-dex-core's reader reads a
    column's `not_null` into `DeclaredKey.not_null`; this package makes no
    not-null claim, so the key on `date` crosses with `not_null=False` and
    `day`, which declares `not_null` alone, crosses as no key. A change that
    reads `not_null` here goes red on one half or the other."""

    project = DagsterProject(
        (ProjectModel(name="dim_date"),),
        name="demo_project",
        declaration_sources={"d": NOT_NULL},
    )
    definitions = to_project_definitions(project.declarations())
    assert [(k.model, k.column, k.unique, k.not_null) for k in definitions.declared_keys] == [
        ("dim_date", "date", True, False)
    ]
