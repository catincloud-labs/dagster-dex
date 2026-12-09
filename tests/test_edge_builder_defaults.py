# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Edge case for #253, not merged: each builder's default output is unchanged.

Loads `src/dagster_dex/conformance.py` as it stood at `e96d38f`, before the
builders gained `data_tests` and `arguments`, and compares what each builder
writes there with what it writes here, byte for byte: with no arguments, with
other values for every positional argument, and with the new keyword
arguments passed as their defaults. A reading for the pull request, removed
by a later commit on its branch.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from dagster_dex import conformance

BASE = "e96d38f"
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    text = subprocess.run(
        ["git", "show", f"{BASE}:src/dagster_dex/conformance.py"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    path = tmp_path_factory.mktemp("before") / "conformance_before.py"
    path.write_bytes(text)
    spec = importlib.util.spec_from_file_location("dagster_dex._conformance_before", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CALLS = [
    ("a_single_key_declaration", (), {}),
    ("a_single_key_declaration", ("dim_customer", "customer_id"), {}),
    ("a_composite_key_declaration", (), {}),
    ("a_composite_key_declaration", ("m", ("a", "b")), {}),
    ("a_join_declaration", (), {}),
    ("a_join_declaration", ("f", "c", "t", "d"), {}),
]

DEFAULTS = {
    "a_single_key_declaration": {"data_tests": False},
    "a_composite_key_declaration": {"data_tests": False, "arguments": False},
    "a_join_declaration": {"data_tests": False, "arguments": False},
}


@pytest.mark.parametrize(("name", "args", "kwargs"), CALLS)
def test_a_builder_default_is_unchanged_byte_for_byte(before, name, args, kwargs):
    old = getattr(before, name)(*args, **kwargs)
    assert getattr(conformance, name)(*args, **kwargs) == old
    assert getattr(conformance, name)(*args, **DEFAULTS[name]) == old
