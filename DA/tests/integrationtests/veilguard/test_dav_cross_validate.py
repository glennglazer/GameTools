"""
Cross-validation tests: mementos purchasable from merchants should match
location entries in the mementos table and vice-versa.

Spec: pattern-match the merchant name against the memento's location string.
E.g., a memento with location "Can be purchased from the Holden: Rank 2"
matches merchant name "Holden".
"""
import json
import warnings
from pathlib import Path

import pytest

# Items whose Mementos wiki page says "purchased from <merchant>" but whose
# merchant wiki page does not list them in inventory.  These are confirmed
# wiki data gaps, not bugs in our pipeline.  They are excluded from the
# hard-fail assertion and instead emitted as pytest warnings so they remain
# visible without blocking CI.
_KNOWN_WIKI_GAPS: dict[str, str] = {
    "Lost Sketchbook: Horns":  "Holden page (Grey Wardens) does not list this item in its inventory table",
    "Lost Sketchbook: Wings":  "Holden page (Grey Wardens) does not list this item in its inventory table",
}

_REPO   = Path(__file__).parent.parent.parent.parent.parent.resolve()
_MEM_JSON = _REPO / "DA/Veilguard/caretaker/caretaker_json/veilguard_mementos.json"
_INV_JSON = _REPO / "DA/Veilguard/merchants/merchants_json/veilguard_merchant_inventory.json"


def _load(path: Path) -> list[dict]:
    if not path.exists():
        pytest.skip(f"JSON not found (run pipeline first): {path}")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _strip_codex(name: str) -> str:
    """Strip 'Codex entry: ' prefix sometimes used in merchant inventory names."""
    for prefix in ("Codex entry: ", "Codex Entry: ", ":Codex entry: "):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


@pytest.fixture(scope="module")
def mementos() -> dict[str, str]:
    """name → location mapping from veilguard_mementos.json"""
    return {m["name"]: m["location"] for m in _load(_MEM_JSON)}


@pytest.fixture(scope="module")
def inventory() -> list[dict]:
    return _load(_INV_JSON)


def test_merchant_mementos_have_matching_location(mementos, inventory):
    """Every memento sold by a faction merchant must list that merchant in its location."""
    failures = []
    for item in inventory:
        merchant = item["merchant_name"]
        base_name = _strip_codex(item["name"])
        if base_name not in mementos:
            continue
        location = mementos[base_name]
        # Pattern-match merchant name (case-insensitive) against location string
        if merchant.lower() not in location.lower():
            failures.append(
                f"Merchant '{merchant}' sells '{base_name}' but merchant name "
                f"not found in memento location: {location[:100]!r}"
            )
    assert not failures, "\n".join(failures)


def test_faction_merchant_mementos_in_inventory(mementos, inventory):
    """Mementos explicitly purchasable from a faction merchant must appear in that merchant's inventory.

    Only checks locations containing 'purchased from' — rank-up rewards and quest
    milestones that mention a merchant name without 'purchased from' are excluded.
    """
    inv_index: set[tuple[str, str]] = set()
    merchant_names: set[str] = set()
    for item in inventory:
        merchant = item["merchant_name"]
        merchant_names.add(merchant)
        inv_index.add((merchant, _strip_codex(item["name"])))
        inv_index.add((merchant, item["name"]))

    failures = []
    for memento_name, location in mementos.items():
        # Only validate explicit purchase references, not rank-reward mentions
        if "purchased from" not in location.lower():
            continue
        for merchant in merchant_names:
            if merchant.lower() not in location.lower():
                continue
            in_inv = (
                (merchant, memento_name) in inv_index
                or (merchant, f"Codex entry: {memento_name}") in inv_index
            )
            if not in_inv:
                if memento_name in _KNOWN_WIKI_GAPS:
                    warnings.warn(
                        f"Known wiki gap — Memento '{memento_name}' location says "
                        f"purchasable from '{merchant}' but not on that merchant's "
                        f"wiki page: {_KNOWN_WIKI_GAPS[memento_name]}",
                        UserWarning,
                        stacklevel=2,
                    )
                else:
                    failures.append(
                        f"Memento '{memento_name}' location says purchasable from '{merchant}' "
                        f"but item not found in that merchant's inventory"
                    )
    assert not failures, "\n".join(failures)
