from impact_engine.api.store import AnalysisStore
from impact_engine.intent_parser.models import ParsedIntent

INTENT = ParsedIntent(
    change_type="rename_column",
    target_asset_text="orders",
    field_name="customer_id",
    new_field_name="cust_uid",
)


def test_append_event_assigns_increasing_seq():
    store = AnalysisStore()
    record = store.create(INTENT)

    first = store.append_event(record.analysis_id, "intent", "Intent parsed")
    second = store.append_event(record.analysis_id, "resolve", "Resolving asset…")

    assert first.seq == 1
    assert second.seq == 2
    assert [e.message for e in record.events] == ["Intent parsed", "Resolving asset…"]


def test_append_event_on_unknown_analysis_id_is_a_noop():
    store = AnalysisStore()

    result = store.append_event("does-not-exist", "intent", "should not raise")

    assert result is None


def test_get_events_since_returns_only_newer_events():
    store = AnalysisStore()
    record = store.create(INTENT)
    store.append_event(record.analysis_id, "intent", "first")
    store.append_event(record.analysis_id, "resolve", "second")
    store.append_event(record.analysis_id, "impact", "third")

    events = store.get_events(record.analysis_id, since=1)

    assert [e.message for e in events] == ["second", "third"]


def test_get_events_unknown_analysis_id_returns_empty_list():
    store = AnalysisStore()

    assert store.get_events("does-not-exist") == []
