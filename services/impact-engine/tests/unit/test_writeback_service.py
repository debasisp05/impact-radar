from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.impact_engine.models import DownstreamAsset, Graph, ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.risk_engine.models import RiskResult
from impact_engine.writeback_service.service import compose_note, write_back

RESOLVED = ResolvedAsset(
    urn="urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
    name="orders",
    entity_type="dataset",
    match_confidence=0.97,
    owners=[],
)
INTENT = ParsedIntent(
    change_type="rename_column",
    target_asset_text="orders",
    field_name="customer_id",
    new_field_name="cust_uid",
)
RISK = RiskResult(tier="High", reasons=["2 downstream business-facing asset(s): revenue_dashboard"])
IMPACT = ImpactResult(
    total_downstream_count=1,
    downstream_assets=[
        DownstreamAsset(
            urn="urn:li:dashboard:revenue",
            name="revenue_dashboard",
            entity_type="dashboard",
            hop_distance=2,
            is_business_facing=True,
        )
    ],
    graph=Graph(nodes=[], edges=[]),
)


class FakeClient:
    """Hand-written stub, matching this repo's no-mock-library test
    convention (see tests/unit/test_impact_compiler.py's FakeClient).

    Only exposes update_description — writeback_service no longer attempts
    add_tags/add_structured_properties (live-verified against the seeded
    instance: DataHub rejects tag/structured-property URNs that aren't
    already defined, and none of the seeded ones fit — see
    writeback_service/service.py's module-level note)."""

    def __init__(self, fail_description: bool = False):
        self.fail_description = fail_description
        self.description_calls: list[dict] = []

    async def update_description(self, entity_urn, description, operation="replace", column_path=None):
        self.description_calls.append(
            {"entity_urn": entity_urn, "description": description, "operation": operation}
        )
        if self.fail_description:
            raise RuntimeError("simulated update_description failure")
        return {"success": True}


def test_compose_note_mentions_asset_change_and_risk_tier():
    note = compose_note(INTENT, RESOLVED, RISK, IMPACT)

    assert "orders" in note
    assert "customer_id" in note and "cust_uid" in note
    assert "High" in note
    assert "revenue_dashboard" in note


async def test_write_back_success_persists_via_description():
    client = FakeClient()

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is True
    assert result.urn == RESOLVED.urn
    assert result.applied_as == "description"
    assert result.error is None
    # AC2: summary mentions the specific asset, change, and risk tier.
    assert "orders" in result.summary
    assert "High" in result.summary
    assert len(client.description_calls) == 1
    assert client.description_calls[0]["operation"] == "append"


async def test_write_back_failure_surfaces_success_false_and_error():
    """AC3 (docs/specs/06-writeback-service.md): a simulated DataHub write
    failure surfaces success=False with a meaningful error."""
    client = FakeClient(fail_description=True)

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is False
    assert result.applied_as == ""
    assert result.error
    assert "update_description" in result.error
