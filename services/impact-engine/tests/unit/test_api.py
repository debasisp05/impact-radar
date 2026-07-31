import impact_engine.writeback_service.service as writeback_service_module
from fastapi.testclient import TestClient

from impact_engine.api.app import create_app
from impact_engine.config import Settings

CANONICAL_TEXT = "Rename customer_id to cust_uid in the orders table."


class FakeClient:
    """Hand-written stub matching this repo's no-mock-library test
    convention. Shapes mirror the real MCP tool payloads closely enough to
    exercise asset_resolver/impact_engine's parsing (see
    tests/fixtures/*.json for the real recorded shapes this mirrors)."""

    def __init__(self, ambiguous: bool = False):
        self.ambiguous = ambiguous
        self.description_calls: list[dict] = []
        self.tag_calls: list[dict] = []
        # write_back now reads client.settings to spawn the enrich agent, and
        # verifies the result by diffing get_entities before/after. `description`
        # is the mutable state a (mocked) agent run appends to.
        self.settings = Settings()
        self.description = ""

    async def search(self, query, filter=None, num_results=10):
        if self.ambiguous:
            return {
                "searchResults": [
                    {
                        "entity": {
                            "urn": "urn:li:dataset:(urn:li:dataPlatform:powerbi,order_details,PROD)",
                            "properties": {"name": "order_details"},
                        }
                    },
                    {
                        "entity": {
                            "urn": "urn:li:dataset:(urn:li:dataPlatform:looker,order_details,PROD)",
                            "properties": {"name": "order_details"},
                        }
                    },
                ]
            }
        return {
            "searchResults": [
                {
                    "entity": {
                        "urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,orders,PROD)",
                        "properties": {"name": "orders"},
                    }
                }
            ]
        }

    async def get_entities(self, urns):
        # One shape serves both resolution (ownership/schemaMetadata) and
        # write-back verification (editableProperties.description diff).
        return [
            {
                "ownership": {"owners": []},
                "schemaMetadata": {"fields": [{"fieldPath": "customer_id"}]},
                "editableProperties": {"description": self.description},
                "tags": {"tags": []},
                "structuredProperties": None,
            }
            for _ in urns
        ]

    async def search_documents(self, query, num_results=10):
        # Not asserted on by these API-level tests (that's covered in
        # test_writeback_service.py); returning "found" keeps the write-back
        # path's document-verification step a no-op success here.
        return {"total": 1, "searchResults": []}

    async def list_schema_fields(self, urn, keywords=None):
        return {"matchingCount": 1}

    async def get_lineage(self, urn, max_hops=3, column=None, max_results=100, offset=0):
        return {
            "downstreams": {
                "searchResults": [
                    {
                        "entity": {
                            "urn": "urn:li:dashboard:revenue",
                            "type": "DASHBOARD",
                            "name": None,
                            "properties": {"name": "revenue_dashboard"},
                        },
                        "degree": 1,
                    }
                ],
                "hasMore": False,
            }
        }

    async def update_description(self, entity_urn, description, operation="replace", column_path=None):
        self.description_calls.append({"entity_urn": entity_urn, "operation": operation})
        return {"success": True}

    async def add_tags(self, entity_urns, tag_urns, column_paths=None):
        self.tag_calls.append({"entity_urns": entity_urns, "tag_urns": tag_urns})
        return {"success": True}


def test_happy_path_canonical_rename_matches_contract_shape():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.post("/api/change-request", json={"text": CANONICAL_TEXT})

    assert resp.status_code == 200
    body = resp.json()
    assert set(body) >= {
        "analysis_id",
        "intent",
        "resolved_asset",
        "impact",
        "risk",
        "recommendations",
    }
    assert body["intent"]["change_type"] == "rename_column"
    assert body["resolved_asset"]["name"] == "orders"
    assert body["risk"]["tier"] in ("Low", "Medium", "High")
    assert body["risk"]["reasons"]
    assert body["recommendations"]
    # Internal-only field must not leak into the API response.
    assert "column_level_confirmed" not in body["impact"]["downstream_assets"][0]


def test_unsupported_change_type_returns_422():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.post("/api/change-request", json={"text": "Do something entirely unrelated to data."})

    assert resp.status_code == 422
    body = resp.json()
    assert body["message"]
    assert set(body["supported_change_types"]) == {"rename_column", "drop_column", "deprecate_dataset"}


def test_ambiguous_asset_returns_300_with_candidates_not_a_silent_pick():
    app = create_app(client=FakeClient(ambiguous=True))
    with TestClient(app) as client:
        resp = client.post("/api/change-request", json={"text": "Deprecate the order_details table."})

    assert resp.status_code == 300
    body = resp.json()
    assert body["analysis_id"]
    assert len(body["candidates"]) == 2


def test_write_back_unknown_analysis_id_returns_404():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.post("/api/change-request/does-not-exist/write-back")

    assert resp.status_code == 404


def test_resolve_candidate_unknown_analysis_id_returns_404():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.post(
            "/api/change-request/does-not-exist/resolve-candidate", json={"urn": "urn:li:dataset:x"}
        )

    assert resp.status_code == 404


def test_full_disambiguation_to_write_back_flow(monkeypatch):
    fake = FakeClient(ambiguous=True)

    # write_back drives an external LLM agent (writeback_service/agent.py) for
    # the real mutation; that's exercised live in tests/integration. Here we
    # mock the agent to simulate a successful append so this offline test can
    # verify the API/orchestration wiring and the before/after-diff result path.
    async def fake_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        fake.description += "\n" + note
        return "mocked: appended via update_description"

    monkeypatch.setattr(writeback_service_module, "run_enrich_agent", fake_agent)

    app = create_app(client=fake)
    with TestClient(app) as client:
        disambig = client.post("/api/change-request", json={"text": "Deprecate the order_details table."})
        assert disambig.status_code == 300
        analysis_id = disambig.json()["analysis_id"]
        chosen_urn = disambig.json()["candidates"][0]["urn"]

        resolved = client.post(
            f"/api/change-request/{analysis_id}/resolve-candidate", json={"urn": chosen_urn}
        )
        assert resolved.status_code == 200
        assert resolved.json()["analysis_id"] == analysis_id
        assert resolved.json()["resolved_asset"]["urn"] == chosen_urn

        write_back = client.post(f"/api/change-request/{analysis_id}/write-back")
        assert write_back.status_code == 200
        result = write_back.json()
        assert result["success"] is True
        assert result["urn"] == chosen_urn
        # "document" is also reported here: this FakeClient's search_documents
        # always reports found=True. The downstream-link mechanism is NOT
        # reported: this FakeClient's get_entities doesn't simulate a
        # relatedDocuments aspect, so _verify_downstream_links always finds
        # nothing here — that mechanism's own logic is unit-tested in
        # test_writeback_service.py; this is only re-checking API wiring.
        assert result["applied_as"] == "description, document"


def test_list_assets_groups_by_platform():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.get("/api/assets", params={"query": "orders"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "orders"
    platforms = {g["platform"] for g in body["groups"]}
    assert "postgres" in platforms
    postgres = next(g for g in body["groups"] if g["platform"] == "postgres")
    assert postgres["assets"][0]["name"] == "orders"
    assert postgres["assets"][0]["entity_type"] == "dataset"


def test_asset_detail_returns_columns():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.get(
            "/api/assets/detail",
            params={"urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,orders,PROD)"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["platform"] == "postgres"
    field_paths = {c["field_path"] for c in body["columns"]}
    assert "customer_id" in field_paths


def test_asset_detail_unknown_urn_returns_404():
    class EmptyClient(FakeClient):
        async def get_entities(self, urns):
            return []

    app = create_app(client=EmptyClient())
    with TestClient(app) as client:
        resp = client.get("/api/assets/detail", params={"urn": "urn:li:dataset:nope"})

    assert resp.status_code == 404


def test_write_back_only_fires_on_its_own_call_not_during_change_request():
    """Never automatic — a plain /change-request call must not touch the
    mutation tools at all."""
    fake = FakeClient()
    app = create_app(client=fake)
    with TestClient(app) as client:
        client.post("/api/change-request", json={"text": CANONICAL_TEXT})

    assert fake.description_calls == []
    assert fake.tag_calls == []


def test_events_endpoint_returns_pipeline_stage_lines_after_analysis():
    """The real-time log pane's data source: after a plain analysis call,
    polling events for that analysis_id returns the pipeline-stage lines
    orchestration.py emitted, in order, each carrying a monotonic seq."""
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        analysis = client.post("/api/change-request", json={"text": CANONICAL_TEXT}).json()
        analysis_id = analysis["analysis_id"]

        resp = client.get(f"/api/change-request/{analysis_id}/events")

    assert resp.status_code == 200
    body = resp.json()
    assert body["events"]
    assert [e["seq"] for e in body["events"]] == list(range(1, len(body["events"]) + 1))
    stages = {e["stage"] for e in body["events"]}
    assert stages == {"intent", "resolve", "impact", "risk", "recommendations"}
    assert body["next_since"] == body["events"][-1]["seq"]


def test_events_endpoint_since_returns_only_new_events():
    """Incremental polling: `since=<last seq>` must not re-return events
    already seen, matching the frontend's poll-with-cursor usage."""
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        analysis = client.post("/api/change-request", json={"text": CANONICAL_TEXT}).json()
        analysis_id = analysis["analysis_id"]

        first = client.get(f"/api/change-request/{analysis_id}/events").json()
        again = client.get(f"/api/change-request/{analysis_id}/events?since={first['next_since']}")

    assert again.status_code == 200
    assert again.json()["events"] == []
    assert again.json()["next_since"] == first["next_since"]


def test_events_endpoint_unknown_analysis_id_returns_404():
    app = create_app(client=FakeClient())
    with TestClient(app) as client:
        resp = client.get("/api/change-request/does-not-exist/events")

    assert resp.status_code == 404


def test_write_back_emits_agent_tool_call_events(monkeypatch):
    """The write-back agent's live tool-call activity (the highest-value part
    of the log pane, per the plan) must show up in the polled events, not
    just the before/after snapshot lines."""

    async def fake_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        if on_event:
            on_event("Agent → calling update_description")
            on_event("Agent finished in 3 turn(s)")
        fake.description += "\n" + note
        return "mocked"

    monkeypatch.setattr(writeback_service_module, "run_enrich_agent", fake_agent)

    fake = FakeClient()
    app = create_app(client=fake)
    with TestClient(app) as client:
        analysis = client.post("/api/change-request", json={"text": CANONICAL_TEXT}).json()
        analysis_id = analysis["analysis_id"]
        client.post(f"/api/change-request/{analysis_id}/write-back")

        events = client.get(f"/api/change-request/{analysis_id}/events").json()["events"]

    messages = [e["message"] for e in events]
    assert any("calling update_description" in m for m in messages)
    assert any("finished in 3 turn" in m for m in messages)
    assert all(e["stage"] == "write-back" for e in events if "Agent" in e["message"])
