import pytest
from dataclasses import replace

from painter_pipeline.config import load_settings
from painter_pipeline.llm import ChatResult
from painter_pipeline.models import Candidate, LicenseAssessment
from painter_pipeline.runlog import RunLogger
from painter_pipeline.selection import (
    SelectionRefused,
    SelectionValidationError,
    _validate_choice,
    build_selection_prompts,
    choose_candidate,
)


def make_candidate():
    return Candidate(
        id="c001",
        title="File:Sunset Light on Lighthouse.jpg",
        source_page_url="https://commons.wikimedia.org/wiki/File:Sunset_Light_on_Lighthouse.jpg",
        image_url="https://upload.wikimedia.org/example.jpg",
        thumbnail_url="https://upload.wikimedia.org/example-thumb.jpg",
        mime="image/jpeg",
        width=1800,
        height=1196,
        sha1="a" * 40,
        description="A lighthouse at sunset.",
        categories=["Lighthouses at sunset"],
        license=LicenseAssessment(
            allowed=True,
            reason="allowed: CC BY",
            license_id="cc-by-2.0",
            license_name="CC BY 2.0",
            license_url="https://creativecommons.org/licenses/by/2.0/",
            attribution_required=True,
            artist="Jerry Kirkhart",
            credit="Flickr",
            attribution_line="Jerry Kirkhart - Example - CC BY 2.0 - source",
        ),
        search_provenance=["MCP"],
        first_seen_order=1,
    )


def good_choice():
    return {
        "chosen_id": "c001",
        "chosen_url": "https://commons.wikimedia.org/wiki/File:Sunset_Light_on_Lighthouse.jpg",
        "license": {"id": "cc-by-2.0", "name": "CC BY 2.0"},
        "reason": "The lighthouse silhouette is clear, the warm sky gives strong contrast, and the simple coast shapes should be practical to paint.",
        "scores": {"clarity": 5, "composition": 4, "contrast": 5, "painting_feasibility": 4},
        "watermark_or_overlay_risk": False,
        "rejected": [],
    }


def test_valid_choice_returns_candidate_and_scores():
    candidate, reason, scores = _validate_choice(good_choice(), [make_candidate()])
    assert candidate.id == "c001"
    assert "silhouette" in reason
    assert scores["clarity"] == 5


def test_choice_must_match_url_license_id_and_name():
    candidate = [make_candidate()]
    choice = good_choice()
    choice["chosen_url"] = "https://example.test/other.jpg"
    with pytest.raises(SelectionValidationError, match="chosen_url"):
        _validate_choice(choice, candidate)
    choice = good_choice()
    choice["license"]["id"] = "cc-by-4.0"
    with pytest.raises(SelectionValidationError, match="license.id"):
        _validate_choice(choice, candidate)
    choice = good_choice()
    choice["license"]["name"] = "CC BY-SA 4.0"
    with pytest.raises(SelectionValidationError, match="license.name"):
        _validate_choice(choice, candidate)


def test_watermark_flag_must_be_false_and_scores_must_be_valid():
    choice = good_choice()
    choice["watermark_or_overlay_risk"] = True
    with pytest.raises(SelectionValidationError, match="watermark"):
        _validate_choice(choice, [make_candidate()])
    choice = good_choice()
    choice["scores"]["clarity"] = 6
    with pytest.raises(SelectionValidationError, match="outside 1..5"):
        _validate_choice(choice, [make_candidate()])


def test_refusal_is_distinct_from_invalid_json():
    with pytest.raises(SelectionRefused):
        _validate_choice({"chosen_id": None, "reason": "All images have watermarks."}, [make_candidate()])


def test_prompts_include_candidate_data_and_mode_instruction():
    candidate = make_candidate()
    settings = load_settings()
    system, user_text = build_selection_prompts("lighthouse", [candidate], "text")
    assert "chosen_id" in system and "watermark" in system
    assert candidate.id in user_text
    assert candidate.source_page_url in user_text
    assert "text-only" in user_text
    _system, user_vlm = build_selection_prompts("lighthouse", [candidate], "vlm")
    assert "Matching thumbnails follow" in user_vlm


def test_watermark_flagged_choice_is_excluded_and_model_selects_again(tmp_path, monkeypatch):
    settings = load_settings()
    first = make_candidate()
    second = replace(
        first,
        id="c002",
        title="File:Second candidate.jpg",
        source_page_url="https://commons.wikimedia.org/wiki/File:Second_candidate.jpg",
        image_url="https://upload.wikimedia.org/second.jpg",
        thumbnail_url="https://upload.wikimedia.org/second-thumb.jpg",
        first_seen_order=2,
    )
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    logger = RunLogger(run_dir, echo=False)

    def fake_thumbnails(settings_arg, candidates, run_dir_arg, logger_arg):
        thumb_dir = run_dir_arg / "thumbs"
        thumb_dir.mkdir()
        output = []
        for candidate in candidates:
            path = thumb_dir / f"{candidate.id}.jpg"
            path.write_bytes(b"fake image bytes for prompt attachment")
            output.append((candidate, path))
        return output

    monkeypatch.setattr("painter_pipeline.selection.fetch_vlm_thumbnails", fake_thumbnails)
    calls = []

    class FakeLLM:
        def chat(self, messages, **kwargs):
            calls.append(messages)
            chosen = first if len(calls) == 1 else second
            payload = {
                "chosen_id": chosen.id,
                "chosen_url": chosen.source_page_url,
                "license": {"id": "cc-by-2.0", "name": "CC BY 2.0"},
                "reason": "Clear subject, strong contrast, and practical shapes for an oil painting study.",
                "scores": {"clarity": 4, "composition": 4, "contrast": 4, "painting_feasibility": 4},
                "watermark_or_overlay_risk": False,
                "rejected": [],
            }
            return ChatResult(
                content=__import__("json").dumps(payload),
                reasoning="",
                finish_reason="stop",
                usage={},
                model="fake",
                raw={"choices": []},
                elapsed_s=0.0,
            )

    checks = []

    def verifier(candidate):
        record = {
            "candidate_id": candidate.id,
            "watermark_present": candidate.id == "c001",
            "evidence": "green cursive signature at bottom right" if candidate.id == "c001" else "clean",
        }
        checks.append(record)
        return record

    outcome = choose_candidate(
        settings,
        "lighthouse theme",
        [first, second],
        FakeLLM(),
        run_dir,
        logger,
        "vlm",
        verify_chosen=verifier,
    )
    assert outcome.candidate.id == "c002"
    assert outcome.attempts == 2
    assert outcome.watermark_check["watermark_present"] is False
    assert [record["candidate_id"] for record in checks] == ["c001", "c002"]
    retry_prompt = (run_dir / "selection_prompt_attempt2.txt").read_text(encoding="utf-8")
    assert '"id": "c002"' in retry_prompt
    assert '"id": "c001"' not in retry_prompt
    assert "watermark inspection" in retry_prompt
