import json
from pathlib import Path

import pytest

from impact_engine.asset_resolver.scoring import (
    COLLAPSIBLE_PLATFORMS,
    collapse_by_platform_priority,
    platform_of,
    score_candidates,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"
PLATFORM_PRIORITY = ["postgres", "snowflake", "s3"]


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_platform_of_parses_urn():
    urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,b2fd91.order_entry_db.order_entry.orders,PROD)"
    assert platform_of(urn) == "postgres"


def test_score_candidates_exact_match_scores_highest():
    results = load_fixture("search_orders.json")
    candidates = score_candidates(results, "orders")

    exact = [c for c in candidates if c.match_confidence == 1.0]
    exact_names = {c.name.lower() for c in exact}
    assert exact_names == {"orders"}
    # dbt, postgres, s3, snowflake all named "orders"/"ORDERS"
    assert len(exact) == 4

    tableau = next(c for c in candidates if "day" in c.name.lower())
    assert tableau.match_confidence < 1.0


def test_demo_scenario_orders_collapses_to_postgres():
    results = load_fixture("search_orders.json")
    candidates = score_candidates(results, "orders")
    winner, all_candidates = collapse_by_platform_priority(candidates, PLATFORM_PRIORITY)

    assert winner is not None
    assert platform_of(winner.urn) == "postgres"
    assert winner.match_confidence == 1.0
    assert len(all_candidates) == len(candidates)


def test_space_phrased_target_matches_underscored_name_exactly():
    """A human phrasing of a multi-word asset ("order details") must
    normalize the same as its warehouse name ("order_details") — otherwise
    a BI tool's space-cased display name ("Order Details") wins a false
    1.0-confidence exact match while the actual warehouse table only scores
    a 0.4 partial match, silently auto-resolving to the wrong platform.
    Same fixture as test_order_details_is_genuinely_ambiguous, queried the
    way a parsed natural-language request actually spells it."""
    results = load_fixture("search_order_details.json")
    candidates = score_candidates(results, "order details")

    exact = [c for c in candidates if c.match_confidence == 1.0]
    platforms = {platform_of(c.urn) for c in exact}
    assert "looker" in platforms
    assert "powerbi" in platforms
    assert any(p in COLLAPSIBLE_PLATFORMS for p in platforms)


def test_order_details_is_genuinely_ambiguous():
    """Real seeded ambiguous case (not fabricated): searching "order_details"
    returns the Snowflake/dbt warehouse table (siblings, collapsible), a
    distinct PowerBI dataset, and a distinct Looker view — all named
    "order_details". A naive resolver that just picked the first search
    result or blindly collapsed all same-named platforms would silently
    hide this. Captured live 2026-07-08 via search("/q order_details",
    filter="entity_type = dataset") -> tests/fixtures/search_order_details.json.
    """
    results = load_fixture("search_order_details.json")
    candidates = score_candidates(results, "order_details")
    winner, all_candidates = collapse_by_platform_priority(candidates, PLATFORM_PRIORITY)

    assert winner is None
    exact = [c for c in all_candidates if c.match_confidence == 1.0]
    assert len(exact) >= 2

    platforms = {platform_of(c.urn) for c in exact}
    assert "powerbi" in platforms
    assert "looker" in platforms


def test_collapse_returns_none_for_ambiguous_group_with_no_priority_platform():
    from impact_engine.asset_resolver.models import Candidate

    candidates = [
        Candidate(urn="urn:li:dataset:(urn:li:dataPlatform:tableau,x,PROD)", name="widgets", entity_type="dataset", match_confidence=1.0),
        Candidate(urn="urn:li:dataset:(urn:li:dataPlatform:looker,y,PROD)", name="widgets", entity_type="dataset", match_confidence=1.0),
    ]
    winner, all_candidates = collapse_by_platform_priority(candidates, PLATFORM_PRIORITY)
    assert winner is None
    assert len(all_candidates) == 2


def test_collapse_single_low_confidence_result_does_not_auto_resolve():
    from impact_engine.asset_resolver.models import Candidate

    candidates = [
        Candidate(urn="urn:li:dataset:(urn:li:dataPlatform:postgres,x,PROD)", name="widgetsish", entity_type="dataset", match_confidence=0.4),
    ]
    winner, _ = collapse_by_platform_priority(candidates, PLATFORM_PRIORITY)
    assert winner is None
