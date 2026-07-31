import impact_engine.writeback_service.service as service_module
from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.config import Settings
from impact_engine.impact_engine.models import DownstreamAsset, Graph, ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.risk_engine.models import RiskResult
from impact_engine.writeback_service.agent import WriteBackAgentError
from impact_engine.writeback_service.service import (
    _detect_applied_mechanisms,
    _report_title,
    _top_downstream_targets,
    _verify_document_persisted,
    _verify_downstream_links,
    compose_note,
    compose_report,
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
DOWNSTREAM_URN = "urn:li:dashboard:revenue"
IMPACT = ImpactResult(
    total_downstream_count=1,
    downstream_assets=[
        DownstreamAsset(
            urn=DOWNSTREAM_URN,
            name="revenue_dashboard",
            entity_type="dashboard",
            hop_distance=2,
            is_business_facing=True,
        )
    ],
    graph=Graph(nodes=[], edges=[]),
)


def _entity(
    urn: str = RESOLVED.urn,
    description: str = "",
    tags: list[str] | None = None,
    structured=None,
    related_documents: list[dict] | None = None,
) -> dict:
    return {
        "urn": urn,
        "editableProperties": {"description": description},
        "tags": {"tags": [{"tag": {"urn": u}} for u in (tags or [])]},
        "structuredProperties": structured,
        "relatedDocuments": {"documents": related_documents or []},
    }


class FakeClient:
    """Hand-written stub (repo's no-mock-library convention). Stateful:
    exposes a mutable, per-urn `descriptions` dict that get_entities
    reflects, so a (mocked) agent run that appends a note is visible to
    write_back's before/after diff on the source asset. Also exposes a
    per-urn `related_documents` dict so a (mocked) agent run that relates
    the analysis document to downstream targets is visible to
    _verify_downstream_links. Exposes `settings` since write_back reads it
    to spawn the agent.

    `documents_found` defaults to False so existing tests (written before the
    save_document mechanism existed) keep exercising the description-only
    path unless a test opts in."""

    def __init__(self, documents_found: bool = False):
        self.settings = Settings()
        self.descriptions: dict[str, str] = {}
        self.related_documents: dict[str, list[dict]] = {}
        self.documents_found = documents_found
        self.get_entities_calls: list[list[str]] = []
        self.search_documents_calls: list[str] = []

    async def get_entities(self, urns):
        self.get_entities_calls.append(urns)
        return [
            _entity(
                urn=u,
                description=self.descriptions.get(u, ""),
                related_documents=self.related_documents.get(u),
            )
            for u in urns
        ]

    async def search_documents(self, query, num_results=10):
        self.search_documents_calls.append(query)
        return {"total": 1 if self.documents_found else 0, "searchResults": []}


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
    summary names the asset, change, and risk tier. The agent here only
    touches the source asset (not the downstream target's related document),
    simulating a run where the downstream link didn't land — applied_as must
    not mention it."""

    async def fake_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        # Simulate the real agent appending the note it was handed — to the
        # source asset only, and not relating the document to any downstream
        # target.
        client.descriptions[urn] = "Existing description.\n" + note
        return "appended note via update_description"

    monkeypatch.setattr(service_module, "run_enrich_agent", fake_agent)

    client = FakeClient()  # documents_found=False: only the description mechanism verifies
    client.descriptions[RESOLVED.urn] = "Existing description."

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is True
    assert result.urn == RESOLVED.urn
    assert result.applied_as == "description"
    assert result.error is None
    assert "orders" in result.summary
    assert "High" in result.summary
    # before-snapshot + after-snapshot on the source asset, plus one or more
    # get_entities calls for the downstream-link check (it retries a few
    # times since this FakeClient never populates a matching related
    # document — see _verify_downstream_links's retry behavior).
    assert client.get_entities_calls[:2] == [[RESOLVED.urn], [RESOLVED.urn]]
    assert all(call == [DOWNSTREAM_URN] for call in client.get_entities_calls[2:])
    assert len(client.get_entities_calls) >= 3


async def test_write_back_reports_document_mechanism_when_verified(monkeypatch):
    """The save_document mechanism is verified independently of the
    description note — when search_documents confirms it landed, applied_as
    reports both mechanisms."""

    async def fake_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        client.descriptions[urn] = "Existing description.\n" + note
        return "appended note and saved document"

    monkeypatch.setattr(service_module, "run_enrich_agent", fake_agent)

    client = FakeClient(documents_found=True)
    client.descriptions[RESOLVED.urn] = "Existing description."

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is True
    assert result.applied_as == "description, document"
    assert client.search_documents_calls  # verified via a real (fake) search, not trusted blindly


async def test_write_back_reports_downstream_link_when_verified(monkeypatch):
    """When the agent relates the analysis document to the downstream target
    it was given, write_back's independent check (via that target's own
    relatedDocuments) picks it up and reports it separately from the source
    asset's own mechanisms."""

    async def fake_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        client.descriptions[urn] = "Existing description.\n" + note
        for target_urn in downstream_urns:
            client.related_documents[target_urn] = [{"info": {"title": report_title}}]
        return "appended note, saved document related to source + downstream"

    monkeypatch.setattr(service_module, "run_enrich_agent", fake_agent)

    client = FakeClient()
    client.descriptions[RESOLVED.urn] = "Existing description."

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is True
    assert result.applied_as == "description, downstream document link (1/1 asset(s))"


async def test_write_back_agent_failure_surfaces_success_false(monkeypatch):
    """AC3: a failed agent run surfaces success=False with a meaningful error."""

    async def failing_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        raise WriteBackAgentError("datahub-enrich agent timed out after 240s")

    monkeypatch.setattr(service_module, "run_enrich_agent", failing_agent)

    client = FakeClient()
    client.descriptions[RESOLVED.urn] = "d"

    result = await write_back(INTENT, RESOLVED, RISK, IMPACT, client)

    assert result.success is False
    assert result.applied_as == ""
    assert result.error
    assert "timed out" in result.error


async def test_write_back_reports_failure_when_nothing_actually_changed(monkeypatch):
    """AC1/AC3: the agent 'completes' but the entity is unchanged — the service
    must NOT report success on the agent's word alone."""

    async def noop_agent(urn, note, report_title, report_content, downstream_urns, settings, on_event=None):
        return "claims success but did nothing"

    monkeypatch.setattr(service_module, "run_enrich_agent", noop_agent)

    client = FakeClient()
    client.descriptions[RESOLVED.urn] = "Existing description."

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


def test_report_title_carries_ref_asset_and_change():
    title = _report_title(INTENT, RESOLVED, "abc12345")

    assert "orders" in title
    assert "customer_id" in title and "cust_uid" in title
    assert "ref:abc12345" in title


def test_compose_report_includes_risk_and_downstream_table():
    report = compose_report(INTENT, RESOLVED, RISK, IMPACT, "abc12345")

    assert "ref:abc12345" in report
    assert "High" in report
    assert "revenue_dashboard" in report
    assert "2 downstream business-facing asset(s): revenue_dashboard" in report
    # downstream footprint rendered as a table, one row per asset
    assert "| revenue_dashboard | dashboard | 2 | yes |" in report


def test_compose_report_handles_no_downstream_assets():
    empty_impact = ImpactResult(total_downstream_count=0, downstream_assets=[], graph=Graph(nodes=[], edges=[]))
    report = compose_report(INTENT, RESOLVED, RISK, empty_impact, "abc12345")

    assert "0 downstream asset(s) total." in report
    assert "|" not in report  # no table when there's nothing to list


async def test_verify_document_persisted_true_when_search_finds_it():
    client = FakeClient(documents_found=True)
    assert await _verify_document_persisted(client, "abc12345") is True
    assert client.search_documents_calls == ["abc12345"]


async def test_verify_document_persisted_false_when_search_finds_nothing():
    client = FakeClient(documents_found=False)
    assert await _verify_document_persisted(client, "abc12345", attempts=1) is False


def test_top_downstream_targets_picks_business_facing_closest_first():
    far_dashboard = DownstreamAsset(
        urn="urn:li:dashboard:far", name="far_dashboard", entity_type="dashboard", hop_distance=5, is_business_facing=True
    )
    near_chart = DownstreamAsset(
        urn="urn:li:chart:near", name="near_chart", entity_type="chart", hop_distance=1, is_business_facing=True
    )
    non_business = DownstreamAsset(
        urn="urn:li:dataset:x", name="x", entity_type="dataset", hop_distance=1, is_business_facing=False
    )
    impact = ImpactResult(
        total_downstream_count=3, downstream_assets=[far_dashboard, near_chart, non_business], graph=Graph(nodes=[], edges=[])
    )

    targets = _top_downstream_targets(impact, limit=2)

    assert [t.urn for t in targets] == ["urn:li:chart:near", "urn:li:dashboard:far"]  # closest first, non-business excluded


def test_top_downstream_targets_respects_limit():
    business_facing = [
        DownstreamAsset(urn=f"urn:li:chart:{i}", name=f"c{i}", entity_type="chart", hop_distance=i, is_business_facing=True)
        for i in range(5)
    ]
    impact = ImpactResult(total_downstream_count=5, downstream_assets=business_facing, graph=Graph(nodes=[], edges=[]))

    assert len(_top_downstream_targets(impact, limit=3)) == 3


def test_top_downstream_targets_empty_when_no_business_facing_assets():
    impact = ImpactResult(
        total_downstream_count=1,
        downstream_assets=[
            DownstreamAsset(urn="urn:li:dataset:x", name="x", entity_type="dataset", hop_distance=1, is_business_facing=False)
        ],
        graph=Graph(nodes=[], edges=[]),
    )

    assert _top_downstream_targets(impact) == []


async def test_verify_downstream_links_counts_matching_titles():
    client = FakeClient()
    client.related_documents["urn:li:chart:a"] = [{"info": {"title": "Impact Radar: ... (ref:abc12345)"}}]
    client.related_documents["urn:li:chart:b"] = [{"info": {"title": "Some unrelated document"}}]
    # urn:li:chart:c has no related documents at all (missing from the dict)

    # attempts=1: this FakeClient's data is static (never "settles" to the
    # full count), so without pinning attempts the retry loop would sleep
    # through its full budget for no reason — see test_verify_downstream_
    # links_retries_until_count_settles below for the retry behavior itself.
    count = await _verify_downstream_links(
        client, ["urn:li:chart:a", "urn:li:chart:b", "urn:li:chart:c"], "abc12345", attempts=1
    )

    assert count == 1
    assert client.get_entities_calls == [["urn:li:chart:a", "urn:li:chart:b", "urn:li:chart:c"]]


async def test_verify_downstream_links_retries_until_count_settles():
    """Live-observed: get_entities can serve a stale (pre-mutation)
    relatedDocuments read immediately after save_document (the MCP server's
    5-minute view cache). This simulates that: the first read undercounts,
    a later read reflects the real state — the retry loop must pick that up
    rather than returning the first (stale) count."""
    client = FakeClient()
    call_count = 0
    real_get_entities = client.get_entities

    async def flaky_get_entities(urns):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return await real_get_entities(urns)  # first read: nothing populated yet
        client.related_documents["urn:li:chart:a"] = [{"info": {"title": "ref:abc12345"}}]
        return await real_get_entities(urns)

    client.get_entities = flaky_get_entities

    count = await _verify_downstream_links(client, ["urn:li:chart:a"], "abc12345", attempts=3, delay_seconds=0)

    assert count == 1
    assert call_count == 2  # settled on the second attempt, didn't need the third


async def test_verify_downstream_links_empty_list_short_circuits():
    client = FakeClient()
    assert await _verify_downstream_links(client, [], "abc12345") == 0
    assert client.get_entities_calls == []  # no call made — nothing to check
