"""Live integration test: the full HTTP app against the real seeded DataHub
instance. This is the standing acceptance test per root CLAUDE.md ("the
canonical demo scenario... is the standing integration test. Run it
end-to-end, against the real MCP connection, after any change that touches
more than one component."). Requires services/impact-engine/.env. Run:
uv run pytest tests/integration -v
"""

from fastapi.testclient import TestClient

from impact_engine.api.app import create_app
from impact_engine.config import Settings

CANONICAL_TEXT = "Rename customer_id to cust_uid in the orders table."


def test_canonical_demo_scenario_end_to_end_via_http(settings: Settings):
    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.post("/api/change-request", json={"text": CANONICAL_TEXT})
        assert resp.status_code == 200
        body = resp.json()

        assert body["resolved_asset"]["name"] == "orders"
        assert body["risk"]["tier"] == "High"
        assert body["risk"]["reasons"]
        assert body["recommendations"]
        assert body["impact"]["total_downstream_count"] > 0
        assert "column_level_confirmed" not in body["impact"]["downstream_assets"][0]

        analysis_id = body["analysis_id"]
        wb = client.post(f"/api/change-request/{analysis_id}/write-back")
        assert wb.status_code == 200
        wb_body = wb.json()
        assert wb_body["success"] is True
        assert "orders" in wb_body["summary"]
        assert "High" in wb_body["summary"]


def test_disambiguation_case_via_http(settings: Settings):
    """A real ambiguous seeded name ("order_details" — see
    tests/integration/test_asset_resolver_live.py) returns 300 with visible
    candidates through the actual HTTP layer, not just the component."""
    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.post(
            "/api/change-request", json={"text": "Deprecate the order_details table."}
        )
        assert resp.status_code == 300
        body = resp.json()
        assert body["analysis_id"]
        assert len(body["candidates"]) >= 2
