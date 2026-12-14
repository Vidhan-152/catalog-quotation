import json
from decimal import Decimal

import pytest

from app.llm import order_parser
from app.llm.ollama import LLMResponseError


def evidence(source, description, count="", **fields):
    return {
        "source": source, "description": description, "quantity_text": count,
        "manufacturer": "", "series": "", "reference": "", "specs": [], **fields,
    }


def model(monkeypatch, *responses):
    calls = []
    replies = iter(responses)

    def chat(system, user, schema):
        calls.append((system, json.loads(user), schema))
        return next(replies)

    monkeypatch.setattr(order_parser, "chat_json", chat)
    return calls


def test_freeform_schema_uses_local_sources_and_keeps_units(monkeypatch):
    text = "Please send 8 nos 10A TP MCB D curve, and 2 boxes of Opale 6AX switches."
    calls = model(monkeypatch, {"items": [
        evidence("8 nos 10A TP MCB D curve", "10A TP MCB D curve", "8 nos"),
        evidence("2 boxes of Opale 6AX switches", "Opale 6AX switches", "2 boxes", series="Opale"),
    ]})
    order = order_parser.parse_order(text)
    assert len(calls) == 1
    assert calls[0][1] == {"order": text}
    assert calls[0][2]["additionalProperties"] is False
    first, second = order.items
    assert first.quantity == Decimal("8") and first.unit == "nos"
    assert first.specs == {"Current": "10A", "Poles": "TP", "Curve": "D curve"}
    assert second.description == "6AX switches" and second.series == "Opale"
    assert second.quantity == 2 and second.unit == "boxes"
    assert all(item.issues for item in order.items)
    assert not order.warnings


def test_cross_item_values_are_rejected_and_retried(monkeypatch):
    source_a = "2 nos 25A contactors with 1NO"
    source_b = "8 nos 10A Schneider MCBs"
    text = f"Need {source_a}, plus {source_b}."
    bad = {"items": [
        evidence(source_a, "25A contactors with 1NO", "8 nos", manufacturer="Schneider",
                 specs=[{"name": "Current", "value": "10A"}]),
        evidence(source_b, "10A Schneider MCBs", "8 nos", manufacturer="Schneider"),
    ]}
    corrected = {"items": [
        evidence(source_a, "25A contactors with 1NO", "2 nos",
                 specs=[{"name": "Contacts", "value": "1NO"}]),
        bad["items"][1],
    ]}
    calls = model(monkeypatch, bad, corrected)
    order = order_parser.parse_order(text)
    assert len(calls) == 2 and "non-overlapping source clause" in calls[1][0]
    first, second = order.items
    assert first.quantity == 2 and first.manufacturer is None
    assert first.specs == {"Current": "25A", "Contacts": "1NO"}
    assert second.quantity == 8 and second.manufacturer == "Schneider"
    assert not order.warnings


def test_quantity_cannot_be_a_rating_or_part_of_a_decimal(monkeypatch):
    for source, name, quantity in (
        ("25 A contactor", "contactor", "25"),
        ("1.5 rolls of copper wire", "copper wire", "5"),
        ("25A contactor with 1NO", "25A contactor", "1"),
    ):
        payload = {"items": [evidence(source, name, quantity)]}
        model(monkeypatch, payload, payload)
        result = order_parser.parse_order("Can you send " + source + "?")
        assert result.items[0].quantity is None
        assert result.questions and result.warnings


def test_recognized_headings_set_scope_in_prose(monkeypatch):
    text = "Manufacturer: Schneider Electric\nSeries: xC60\nALL MCB ARE IN D -curve\nPlease send 8 nos 10A TP."
    calls = model(monkeypatch, {"items": [evidence("8 nos 10A TP", "10A TP", "8 nos")]})
    result = order_parser.parse_order(text)
    assert len(calls) == 1 and not result.warnings
    item = result.items[0]
    assert item.description == "10A TP MCB"
    assert item.specs == {"Current": "10A", "Poles": "TP", "Curve": "D"}
    assert (item.manufacturer, item.series) == ("Schneider Electric", "xC60")


def test_overlapping_clauses_and_missing_item_keep_review_warning(monkeypatch):
    payload = {"items": [
        evidence("2 nos 6A switches", "6A switches", "2 nos"),
        evidence("2 nos 6A switches", "6A switches", "2 nos"),
    ]}
    model(monkeypatch, payload, payload)
    result = order_parser.parse_order("Need 2 nos 6A switches and 4 nos 16A sockets.")
    assert len(result.items) == 1
    assert any("overlapped" in warning for warning in result.warnings)
    assert any("did not capture" in warning for warning in result.warnings)


def test_wrong_shape_retries_then_reports_ollama_error(monkeypatch):
    calls = model(monkeypatch, {"items": [{"description": "switch"}]}, {"items": "switch"})
    with pytest.raises(LLMResponseError):
        order_parser.parse_order("Could you send a 6A switch?")
    assert len(calls) == 2
    assert "required field" in calls[1][0]


def test_uncovered_led_order_keeps_supported_items_when_retry_is_empty(monkeypatch):
    first = {"items": [evidence("2 nos 6A switches", "6A switches", "2 nos")]}
    calls = model(monkeypatch, first, {"items": []})
    result = order_parser.parse_order("Need 2 nos 6A switches and 3 LED bulbs.")
    assert len(calls) == 2
    assert len(result.items) == 1
    assert any("did not capture" in warning for warning in result.warnings)


def test_decimal_quantity_reaches_model_and_parses_through_api(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routers.orders import router

    text = "1.5 rolls of copper wire, please."
    calls = model(monkeypatch, {"items": [evidence("1.5 rolls of copper wire", "copper wire", "1.5 rolls")]})
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        result = client.post("/orders/parse", json={"text": text})
    assert result.status_code == 200 and len(calls) == 1
    assert result.json()["items"][0]["quantity"] == "1.5"



def test_preserves_written_unit_and_single_sku_in_prose(monkeypatch):
    source = "2 boxes of REF-12345 63A RCCBs"
    calls = model(monkeypatch, {"items": [
        evidence(source, "REF-12345 63A RCCBs", "2", reference="REF-12345")
    ]})
    item = order_parser.parse_order("Could you send " + source + "?").items[0]
    assert len(calls) == 1
    assert item.quantity == 2 and item.unit == "boxes"
    assert item.reference == "REF-12345"
    assert item.description == "63A RCCBs"
    assert item.specs["Current"] == "63A"
