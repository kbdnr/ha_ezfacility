"""Shared fixtures."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
BASE_URL = "https://mtparkhoa.ezfacility.com"
JSON_HEADERS = {"Content-Type": "application/json; charset=utf-8"}

SESSIONS_HTML = """
<div class="radio form-align ">
    <div>
        <label>
            <input name="LocationId"
                   type="radio"
                   checked=checked
                   value="16204"
                   >
            <i class="input-helper"></i>
            Mountain Park Homeowners Association
        </label>
    </div>
</div>
"""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def filter_results() -> list[dict]:
    """Live-captured FilterResults payload (2026-12-07 morning).

    The 09:15 Lane 1 and Lane 2 entries are emptied so there are lanes a
    pair can share; as captured, no lane had both spots free.
    """
    payload = json.loads((FIXTURES / "filter_results.json").read_text())
    for item in payload:
        if item["start"].startswith("2026-12-07T09:15") and item["resourceName"] in ("Lane 1", "Lane 2"):
            item["currentClassSize"] = 0
    return payload
