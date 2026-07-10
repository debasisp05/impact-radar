import impact_engine.writeback_service.service as service_module
from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.config import Settings
from impact_engine.impact_engine.models import DownstreamAsset, Graph, ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.risk_engine.models import RiskResult
from impact_engine.writeback_service.agent import WriteBackAgentError
from impact_engine.writeback_service.service import (
    _detect_applied_mechanisms,
    compose_note,
    new_change_ref,
    write_back,
)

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


def _entity(description: str = "", tags: list[str] | None = None, structured=None) -> dict:
    return {
        "urn": RESOLVED.urn,
        "editableProperties": {"description": description},
        "tags": {"tags": [{"tag": {"urn": u}} for u in (tags or [])]},
        "structuredProperties": structured,
    }


class FakeClient:
    """Hand-written stub (repo's no-mock-library convention). Stateful: exposes
    a mutable `description` that get_entities reflects, so a (mocked) agent run
    that appends the note is visible to write_back's before/after diff. Exposes
    `settings` since write_back reads it to spawn the agent."""

    def __init__(self):
        self.settings = Settings()
        self.description = ""
        self.get_entities_calls: list[list[str]] = []

    async def get_entities(self, urns):
        self.get_entities_calls.append(urns)
        return [_entity(description=self.description) for _ in urns]


def test_compose_note_mentions_asset_change_and_risk_tier():
    note = compose_note(INTENT, RESOLVED, RISK, IMPACT, "abc12345")

    assert "orders" in note
    assert "customer_id" in note and "cust_uid" in note
    assert "High" in note
    assert "revenue_dashboard" in note
    assert note.startswith("[Impact Radar]")
    assert "ref:abc12345" in note


async def test_write_back_success_detected_via_description_diff(monkeypatch):
    """AC1 + AC2: after the agent runs, an independent before/after get_entities
    diff finds this run's uniquely-referenced note in the description, and the
    summary names the asset, change, and risk tier."""

    async def fake_agent(urn, note, settings, on_event=None):
        # Simulate the real agent appending the note it was handed.
        client.description = "Existing description.\n" + note
        return "appended note via update_description"

    monkeypatch.setattr(service_module, "run_enrich_agent", fake_agent)

    client = FakeClient()
    client.description = "Existing description."

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is True
    assert result.urn == RESOLVED.urn
    assert result.applied_as == "description"
    assert result.error is None
    assert "orders" in result.summary
    assert "High" in result.summary
    # before-snapshot + after-snapshot = two independent verification reads.
    assert client.get_entities_calls == [[RESOLVED.urn], [RESOLVED.urn]]


async def test_write_back_agent_failure_surfaces_success_false(monkeypatch):
    """AC3: a failed agent run surfaces success=False with a meaningful error."""

    async def failing_agent(urn, note, settings, on_event=None):
        raise WriteBackAgentError("datahub-enrich agent timed out after 240s")

    monkeypatch.setattr(service_module, "run_enrich_agent", failing_agent)

    client = FakeClient()
    client.description = "d"

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is False
    assert result.applied_as == ""
    assert result.error
    assert "timed out" in result.error


async def test_write_back_reports_failure_when_nothing_actually_changed(monkeypatch):
    """AC1/AC3: the agent 'completes' but the entity is unchanged — the service
    must NOT report success on the agent's word alone."""

    async def noop_agent(urn, note, settings, on_event=None):
        return "claims success but did nothing"

    monkeypatch.setattr(service_module, "run_enrich_agent", noop_agent)

    client = FakeClient()
    client.description = "Existing description."

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is False
    assert "no metadata change" in result.error


REF = "abc12345"


def test_detect_applied_mechanisms_description_tag_and_structured():
    before = _entity(description="base", tags=["urn:li:tag:existing"], structured=None)

    only_desc_after = _entity(
        description=f"base\n[Impact Radar] note (ref:{REF})", tags=["urn:li:tag:existing"]
    )
    assert _detect_applied_mechanisms(before, only_desc_after, REF) == ["description"]

    only_tag_after = _entity(
        description="base", tags=["urn:li:tag:existing", "urn:li:tag:planned-change"]
    )
    assert _detect_applied_mechanisms(before, only_tag_after, REF) == ["tag"]

    only_struct_after = _entity(
        description="base", tags=["urn:li:tag:existing"], structured={"properties": ["x"]}
    )
    assert _detect_applied_mechanisms(before, only_struct_after, REF) == ["structured property"]


def test_detect_applied_mechanisms_none_when_unchanged():
    before = _entity(description=f"[Impact Radar] old note (ref:{REF})", tags=["urn:li:tag:x"])
    after = _entity(description=f"[Impact Radar] old note (ref:{REF})", tags=["urn:li:tag:x"])
    assert _detect_applied_mechanisms(before, after, "newref00") == []


def test_detect_keys_on_this_runs_ref_not_just_marker_presence():
    """Detection must find THIS run's ref, not merely that some Impact Radar
    note exists — a prior run's note (different ref) must not read as success,
    and must be robust to the description being truncated in the payload."""
    prior = "[Impact Radar] note from a previous run (ref:oldref99)"
    before = _entity(description=prior)
    after = _entity(description=prior + "\n[Impact Radar] new note (ref:newref11)")

    assert _detect_applied_mechanisms(before, after, "newref11") == ["description"]
    # a run whose ref never appears in `after` is NOT a success
    assert _detect_applied_mechanisms(before, after, "missing00") == []


def test_new_change_ref_is_unique():
    assert new_change_ref() != new_change_ref()
