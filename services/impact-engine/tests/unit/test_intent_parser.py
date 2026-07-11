import pytest

from impact_engine.intent_parser import ParsedIntent, extract_platform_hint, parse_intent
from impact_engine.intent_parser.models import UnsupportedChangeTypeError


# --- Acceptance criteria (docs/specs/01-intent-parser.md) ---

def test_ac1_rename_column_demo_scenario():
    result = parse_intent("Rename customer_id to cust_uid in the orders table.")
    assert result.change_type == "rename_column"
    assert result.field_name == "customer_id"
    assert result.new_field_name == "cust_uid"
    assert result.target_asset_text == "orders"


def test_ac2_drop_column():
    result = parse_intent("Drop the loyalty_status column from customer_profile.")
    assert result.change_type == "drop_column"
    assert result.field_name == "loyalty_status"
    assert result.target_asset_text == "customer_profile"
    assert result.new_field_name is None


def test_ac3_deprecate_dataset():
    result = parse_intent("Deprecate the customer_features table.")
    assert result.change_type == "deprecate_dataset"
    assert result.target_asset_text == "customer_features"
    assert result.field_name is None
    assert result.new_field_name is None


def test_ac4_unsupported_change_type():
    with pytest.raises(UnsupportedChangeTypeError) as exc_info:
        parse_intent("Replace the pipeline logic for X")
    assert set(exc_info.value.supported) == {"rename_column", "drop_column", "deprecate_dataset"}


# --- Phrasing variants ---

def test_rename_with_column_keyword_no_the_no_table_suffix():
    result = parse_intent("rename column customer_id to cust_uid in orders")
    assert result.change_type == "rename_column"
    assert result.field_name == "customer_id"
    assert result.new_field_name == "cust_uid"
    assert result.target_asset_text == "orders"


def test_rename_uppercase():
    result = parse_intent("RENAME customer_id TO cust_uid in the orders table")
    assert result.change_type == "rename_column"
    assert result.target_asset_text == "orders"


def test_drop_column_with_in_preposition():
    result = parse_intent("Drop loyalty_status column in customer_profile")
    assert result.change_type == "drop_column"
    assert result.field_name == "loyalty_status"
    assert result.target_asset_text == "customer_profile"


def test_deprecate_no_table_suffix():
    result = parse_intent("Deprecate customer_features")
    assert result.change_type == "deprecate_dataset"
    assert result.target_asset_text == "customer_features"


def test_rename_multi_word_asset_with_platform_qualifier():
    result = parse_intent("Rename category_id to categoryid in the order details table of dbt")
    assert result.change_type == "rename_column"
    assert result.field_name == "category_id"
    assert result.new_field_name == "categoryid"
    assert result.target_asset_text == "order details"


# --- Question-phrased variants ---


def test_drop_column_question_phrasing():
    result = parse_intent("Is it safe to drop the loyalty_status column from customer_profile?")
    assert result.change_type == "drop_column"
    assert result.field_name == "loyalty_status"
    assert result.target_asset_text == "customer_profile"


def test_rename_question_phrasing():
    result = parse_intent("Is it safe to rename customer_id to cust_uid in the orders table?")
    assert result.change_type == "rename_column"
    assert result.field_name == "customer_id"
    assert result.new_field_name == "cust_uid"
    assert result.target_asset_text == "orders"


def test_deprecate_question_phrasing():
    result = parse_intent("Should we deprecate the customer_features table?")
    assert result.change_type == "deprecate_dataset"
    assert result.target_asset_text == "customer_features"


def test_what_happens_if_question_phrasing():
    result = parse_intent(
        "What happens if I drop the loyalty_status column from customer_profile?"
    )
    assert result.change_type == "drop_column"
    assert result.field_name == "loyalty_status"
    assert result.target_asset_text == "customer_profile"


def test_unsupported_verb_still_errors_when_question_phrased():
    with pytest.raises(UnsupportedChangeTypeError) as exc_info:
        parse_intent("Is it safe to replace the pipeline logic for X?")
    assert set(exc_info.value.supported) == {"rename_column", "drop_column", "deprecate_dataset"}


# --- Platform hint extraction ---


def test_extract_platform_hint_present():
    assert extract_platform_hint(
        "Rename category_id to categoryid in the order details table of dbt"
    ) == "dbt"


def test_extract_platform_hint_absent():
    assert extract_platform_hint("Rename customer_id to cust_uid in the orders table.") is None


def test_extract_platform_hint_case_insensitive():
    assert extract_platform_hint("Deprecate the customer_features table of Snowflake") == "snowflake"


# --- Return type ---

def test_returns_parsed_intent_instance():
    result = parse_intent("Rename customer_id to cust_uid in the orders table.")
    assert isinstance(result, ParsedIntent)
