import logging

import pytest
from app.privacy import contains_sensitive, install_log_masking, mask_text, mask_value

OLD_NIC = "199012345V"
NEW_NIC = "199012345678"


@pytest.mark.parametrize("value", [OLD_NIC, "199012345v", "199012345X", NEW_NIC])
def test_nic_formats_are_masked(value):
    out = mask_text(f"NIC {value} given")
    assert value not in out
    assert out.endswith("given")
    assert out.count("*") == len(value) - 2


@pytest.mark.parametrize(
    "value",
    [
        "0771234567",
        "077 123 4567",
        "077-123-4567",
        "+94771234567",
        "+94 77 123 4567",
        "0094771234567",
        "94771234567",
        "0112345678",
    ],
)
def test_phone_formats_are_masked(value):
    out = mask_text(f"call {value} now")
    assert "123" not in out and "345" not in out
    assert out.startswith("call ") and out.endswith(" now")
    assert contains_sensitive(value)


def test_only_last_two_characters_survive():
    assert mask_text("0771234567") == "********67"
    assert mask_text(NEW_NIC) == "**********78"
    assert mask_text("+94 77 123 4567") == "**********67"


def test_value_glued_to_letters_is_still_masked():
    assert NEW_NIC not in mask_text(f"NIC{NEW_NIC}")
    assert "0771234567" not in mask_text("tel0771234567")


def test_both_in_one_sentence():
    out = mask_text(f"my nic is {NEW_NIC} and phone 0771234567.")
    assert NEW_NIC not in out and "0771234567" not in out
    assert out.endswith(".")


@pytest.mark.parametrize(
    "text",
    [
        "52000",
        "45,000.00",
        "Rs. 1,234,567",
        "2026-11",
        "2026-12-07T10:59:53.752376Z",
        "91e68b84-9c5f-4ad1-a015-d65f151d4aeb",
        "123456789",  # 9 digits without V or X is not an old NIC
        "1234567890",  # 10 digits not starting with 0 or 94
        "1234567890123",  # 13 digits is not a NIC
        "12345678901",  # 11 digits not starting with 0 or 94
        "weekly hours 48, overtime 40",
    ],
)
def test_ordinary_numbers_are_left_alone(text):
    assert mask_text(text) == text
    assert not contains_sensitive(text)


def test_masking_is_idempotent():
    once = mask_text(f"{NEW_NIC} 0771234567")
    assert mask_text(once) == once


def test_sinhala_and_tamil_text_is_untouched():
    text = "මගේ දුරකථන අංකය 0771234567 වේ"
    out = mask_text(text)
    assert out.startswith("මගේ දුරකථන අංකය ") and out.endswith(" වේ")
    assert "0771234567" not in out


def test_nested_values_are_masked_and_other_types_pass_through():
    data = {"a": [f"x {NEW_NIC}", 5, None], "b": ("0771234567",), "c": 1.5}
    out = mask_value(data)
    assert NEW_NIC not in str(out) and "0771234567" not in str(out)
    assert out["a"][1:] == [5, None]
    assert out["c"] == 1.5
    assert data["a"][0] == f"x {NEW_NIC}"  # input not mutated


def test_log_records_never_contain_raw_values(caplog):
    install_log_masking()
    logger = logging.getLogger("masking.test")
    with caplog.at_level(logging.INFO):
        logger.info("answer %s from %s", NEW_NIC, "0771234567")
        logger.warning(f"direct {OLD_NIC}")
        try:
            raise ValueError(f"bad value {NEW_NIC}")
        except ValueError:
            logger.exception("failed for 0771234567")
    assert NEW_NIC not in caplog.text
    assert OLD_NIC not in caplog.text
    assert "0771234567" not in caplog.text
    assert "answer" in caplog.text


def test_install_is_safe_to_repeat(caplog):
    install_log_masking()
    install_log_masking()
    with caplog.at_level(logging.INFO):
        logging.getLogger("masking.twice").info("n=%d", 5)
    assert "n=5" in caplog.text


def test_log_record_fields_are_left_intact(caplog):
    """Other formatters (uvicorn access log) read record.args, so it must survive."""
    install_log_masking()
    with caplog.at_level(logging.INFO):
        logging.getLogger("masking.fields").info("%s - %d", "host", 200)
    record = caplog.records[-1]
    assert record.args == ("host", 200)
    assert "host - 200" in caplog.text


def test_uvicorn_access_format_still_works():
    from uvicorn.logging import AccessFormatter

    install_log_masking()
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:5000", "GET", "/api/x", "1.1", 200), None,
    )
    line = AccessFormatter("%(client_addr)s %(request_line)s %(status_code)s").format(record)
    assert "GET /api/x HTTP/1.1" in line and "200" in line
