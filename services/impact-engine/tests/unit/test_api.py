from fastapi.testclient import TestClient

from impact_engine.api.app import create_app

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
        return [
            {"ownership": {"owners": []}, "schemaMetadata": {"fields": [{"fieldPath": "customer_id"}]}}
            for _ in urns
        ]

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


def test_full_disambiguation_to_write_back_flow():
    fake = FakeClient(ambiguous=True)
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

    assert len(fake.description_calls) == 1


def test_write_back_only_fires_on_its_own_call_not_during_change_request():
    """Never automatic — a plain /change-request call must not touch the
    mutation tools at all."""
    fake = FakeClient()
    app = create_app(client=fake)
    with TestClient(app) as client:
        client.post("/api/change-request", json={"text": CANONICAL_TEXT})

    assert fake.description_calls == []
    assert fake.tag_calls == []
