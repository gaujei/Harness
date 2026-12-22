from harness2.cli.observation_state_format import format_observation_states


def test_states_order_and_invalid_sides():
    counts = {"delivered": 2, "not_delivered": 1, "failed": 0, "missing": 3}
    data = {"observation_counts": {
        "agg": {"baseline": counts, "candidates": counts},
        "bad": {"baseline": counts, "candidates": {**counts, "failed": True}},
    }}
    text = format_observation_states(data, ["bad", "agg"])
    assert text.splitlines() == [
        "Observations agg baseline: delivered=2, not_delivered=1, failed=0, missing=3",
        "Observations agg candidates: delivered=2, not_delivered=1, failed=0, missing=3",
    ]
    assert format_observation_states(None, []) == ""


def test_incomplete_and_negative_skipped():
    for bad in ({}, {"delivered": -1}):
        assert format_observation_states(
            {"observation_counts": {"agg": {"baseline": bad, "candidates": bad}}}, ["agg"]
        ) == ""
