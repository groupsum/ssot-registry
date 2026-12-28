import pytest
from ssot_contracts.values import array, record, records, string, strings


def test_checked_values_preserve_registry_mutations() -> None:
    row = {"id": "feat:first", "claim_ids": ["clm:first"]}
    features = [row]
    registry = {"features": features}
    rows = records(record(registry)["features"])
    assert rows is features
    assert array(features) is features
    assert string(rows[0]["id"]) == "feat:first"
    strings(rows[0]["claim_ids"]).append("clm:second")
    assert row["claim_ids"] == ["clm:first", "clm:second"]


def test_checked_values_reject_invalid_nested_shapes() -> None:
    with pytest.raises(TypeError):
        array({})
    with pytest.raises(TypeError):
        record({1: "value"})
    with pytest.raises(TypeError):
        records([{"id": "feat:first"}, {"id": 2, 3: None}])
    with pytest.raises(TypeError):
        strings(["clm:first", 1])
    with pytest.raises(TypeError):
        strings("clm:first")
    with pytest.raises(TypeError):
        string(None)
