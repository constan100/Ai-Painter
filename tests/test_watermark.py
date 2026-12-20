import pytest

from painter_pipeline.watermark import WatermarkCheckError, validate_watermark_payload


def test_validate_watermark_payload_accepts_boolean_verdict_and_evidence():
    verdict, evidence = validate_watermark_payload(
        {"watermark_present": True, "evidence": "green cursive signature at bottom right"}
    )
    assert verdict is True
    assert "bottom right" in evidence
    verdict, evidence = validate_watermark_payload(
        {"watermark_present": False, "evidence": "no added marks or overlaid text found"}
    )
    assert verdict is False
    assert "no added marks" in evidence


def test_validate_watermark_payload_rejects_missing_or_non_boolean_fields():
    with pytest.raises(WatermarkCheckError, match="JSON boolean"):
        validate_watermark_payload({"watermark_present": "maybe", "evidence": "unclear"})
    with pytest.raises(WatermarkCheckError, match="JSON boolean"):
        validate_watermark_payload({"evidence": "missing flag"})
    with pytest.raises(WatermarkCheckError, match="lacks evidence"):
        validate_watermark_payload({"watermark_present": False, "evidence": "   "})

