import pytest

from painter_pipeline.paint_plan import BASE_LONG_EDGE, scaled_passes


def test_scaled_passes_at_900_match_upstream_stages_exactly():
    passes = scaled_passes(BASE_LONG_EDGE)
    assert [item.diameter for item in passes] == [70.0, 34.0, 17.0, 9.0, 5.0, 3.0]
    assert [item.budget for item in passes] == [300, 800, 1650, 3600, 5200, 6200]
    assert [item.rounds for item in passes] == [3, 3, 3, 3, 3, 3]
    assert [item.filename for item in passes] == ["pass_70.png", "pass_34.png", "pass_17.png", "pass_9.png", "pass_5.png", "pass_3.png"]
    assert passes[0].brush == "oil_flat" and passes[-1].brush == "oil_impasto"


def test_scaled_passes_grow_brushes_and_budgets_for_1600():
    passes = scaled_passes(1600)
    assert passes[0].diameter > 70.0 and passes[0].budget > 300
    assert passes[-1].diameter > 3.0 and passes[-1].budget > 6200
    assert len(passes) == 6
    assert passes[0].rounds == 3
    assert passes[0].filename == f"pass_{passes[0].diameter:g}.png"
    # Both multiply by sqrt(1600/900), so work grows while brushes get finer
    # relative to the larger canvas.
    assert passes[-1].budget == round(6200 * (1600 / 900) ** 0.5)


def test_too_small_resolution_is_rejected():
    with pytest.raises(ValueError, match="at least 256"):
        scaled_passes(200)

