"""Layer consensus and disagreements use synthetic labels, never the reserved cases."""
from copy import deepcopy

import pytest

from validate_cases import SAMPLE, blind_sheet, compare_yongshen, read_decision
from review_layers import LAYERS


def sample():
    f = blind_sheet([dict(pillars=SAMPLE[4])])
    f["reviewer"] = dict(kind="rule", id="rule-one")
    f["cases"][0].update(decision="select",primary="water",layers=dict(
        strength="strong",pattern="正官",climate="丁",pressure="authority",actor="day.branch",reach="limited"))
    return f


def test_agreed_final_choice_can_hide_earlier_differences():
    f = sample()
    g = deepcopy(f)
    g["reviewer"]["id"] = "rule-two"
    g["cases"][0]["layers"]["climate"] = "甲"
    del g["cases"][0]["layers"]["actor"]
    report = compare_yongshen([f,g])
    assert report["matched"][0]["differences"] == ["strength"]
    assert report["layer_summary"]["climate"] == {"compared":0,"reviewer_conflict":1}
    assert report["layer_summary"]["actor"] == {"compared":0,"incomplete":1}
    assert report["layer_summary"]["reach"] == {"compared":1,"matched":1}
    assert not report["credentials_verified"]


def test_final_disagreement_does_not_discard_stage_consensus():
    f = sample()
    g = deepcopy(f)
    g["reviewer"]["id"] = "rule-two"
    g["cases"][0]["primary"] = "earth"
    report = compare_yongshen([f,g])
    assert report["coverage"]["compared"] == 0
    assert report["layer_summary"]["pattern"]["matched"] == 1
    assert report["attention"][0]["status"] == "primary_conflict"


@pytest.mark.parametrize("layers", [{"email":"private"},{"pressure":"x"},{"actor":"day.stem"},
                                    {"actor":[]},None,{"climate":False},{"strength":"weak","notes":"name"}])
def test_no_unstructured_identity_or_invalid_layer_values(layers):
    f = sample()
    f["cases"][0]["layers"] = layers
    with pytest.raises(ValueError):
        compare_yongshen([f])


def test_all_emitted_layers_are_importable():
    for text in SAMPLE:
        result = read_decision(text)["layers"]
        assert result.keys() == LAYERS.keys()
        assert all(value in LAYERS[k] for k, value in result.items())
