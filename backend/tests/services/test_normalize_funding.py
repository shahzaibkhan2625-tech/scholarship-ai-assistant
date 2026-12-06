"""004 T549 (FR-DATA-2, audit P4-NZ-1, P4-NZ-2): `normalize_record` keeps `funding_status`.

The old rule skipped every key ending in `_status` or `_confidence`, which dropped the first-class field `funding_status`
itself. Only a key that is the sidecar of another PRESENT key is skipped; a contradictory explicit sidecar is ignored in
favour of the value rule (absent is always unknown, present is never unknown)."""

from app.services.normalize import normalize_record


def _by_key(raw, **kw):
    return {f.key: f for f in normalize_record(raw, **kw)}


def test_funding_status_is_normalised_like_any_other_field():
    # the sample record of audit P4-NZ-1
    fields = _by_key({"name": "Sample", "funding_status": "fully_funded", "deadline": "2027-01-01"})
    assert fields["funding_status"].value == "fully_funded"
    assert fields["funding_status"].value_status == "known" and fields["funding_status"].confidence == "inferred"


def test_a_sidecar_of_another_present_key_is_skipped_not_normalised():
    fields = _by_key({"deadline": "2027-01-01", "deadline_status": "known", "deadline_confidence": "verified"})
    assert set(fields) == {"deadline"}
    assert fields["deadline"].value_status == "known" and fields["deadline"].confidence == "verified"


def test_a_status_named_key_whose_base_is_absent_is_a_field():
    assert "funding_status" in _by_key({"funding_status": "tuition_only"})
    assert "application_status" in _by_key({"application_status": "open"})  # no `application` key: not a sidecar


def test_the_sidecar_of_funding_status_is_skipped_and_honoured():
    fields = _by_key({"funding_status": "fully_funded", "funding_status_status": "conditional", "funding_status_confidence": "verified"})
    assert set(fields) == {"funding_status"}
    assert fields["funding_status"].value_status == "conditional" and fields["funding_status"].confidence == "verified"


def test_an_empty_value_with_a_known_sidecar_is_unknown():
    fields = _by_key({"deadline": None, "deadline_status": "known", "deadline_confidence": "verified"})
    assert fields["deadline"].value is None
    assert fields["deadline"].value_status == "unknown"  # absent is always unknown


def test_a_set_value_with_an_unknown_sidecar_is_known():
    fields = _by_key({"deadline": "2027-01-01", "deadline_status": "unknown"})
    assert fields["deadline"].value_status == "known"  # the value rule wins


def test_a_non_contradictory_sidecar_is_still_honoured():
    fields = _by_key({"fee": None, "fee_status": "not_applicable"})
    assert fields["fee"].value_status == "not_applicable"
    fields = _by_key({"fee": "none", "fee_status": "conditional"})
    assert fields["fee"].value_status == "conditional"


def test_the_keys_argument_still_restricts_the_fields():
    assert set(_by_key({"a": 1, "funding_status": "x"}, keys=["funding_status"])) == {"funding_status"}
