import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import painter_pipeline.inspiration_pipeline as inspiration_module
from painter_pipeline.image_generation import (
    compare_generated_to_references,
    deterministic_seed,
    hamming_distance,
    setup_generation_size,
)
from painter_pipeline.inspiration import BriefValidationError, validate_brief
from painter_pipeline.models import Candidate, LicenseAssessment
from painter_pipeline.providers import DISPLAY_NAMES, ProviderOutcome


def _valid_brief():
    return {
        "title": "Lanterns Beyond the Breakwater",
        "subject": "a small wooden boat drifting near a lantern-marked breakwater at dusk",
        "setting": "an invented rocky harbor at blue hour with a low mist",
        "composition": "boat in the lower left, curving breakwater leading to three warm lanterns, open sea at right",
        "viewpoint": "low eye-level view from beside the harbor wall",
        "lighting": "cool ambient dusk with warm pools of lantern light and a pale sky reflection",
        "palette": ["deep teal", "warm amber", "slate violet", "foam white"],
        "mood": "quiet, expectant, slightly mysterious",
        "key_details": ["three weathered wooden lantern posts", "a single loose rope curl", "silver ripples around the hull"],
        "avoid": ["do not copy a supplied boat silhouette", "no lettering or logos"],
        "aspect": "landscape",
        "image_prompt": (
            "Original expressive oil painting of a small empty wooden boat drifting beside a curved stone "
            "breakwater at blue-hour dusk, three warm lanterns reflecting in silver ripples, low mist, "
            "deep teal and slate violet sea with amber highlights, broad visible brushstrokes, loose but "
            "readable shapes, strong focal point, moody quiet harbor atmosphere, textured canvas, no text."
        ),
        "negative_prompt": "text, watermark, signature, logo, border, frame, extra limbs, distorted boat",
    }


def test_validate_brief_requires_original_scene_fields():
    brief = validate_brief(_valid_brief())
    assert brief["aspect"] == "landscape"
    assert brief["_word_count"] >= 30
    assert len(brief["palette"]) == 4
    broken = dict(_valid_brief(), aspect="panorama")
    with pytest.raises(BriefValidationError, match="aspect"):
        validate_brief(broken)
    broken = dict(_valid_brief(), image_prompt="too short")
    with pytest.raises(BriefValidationError, match="image_prompt"):
        validate_brief(broken)
    broken = dict(_valid_brief(), palette=[])
    with pytest.raises(BriefValidationError, match="palette"):
        validate_brief(broken)
    broken = dict(_valid_brief(), title="")
    with pytest.raises(BriefValidationError, match="title"):
        validate_brief(broken)


def test_generation_dimensions_and_seed_are_deterministic():
    assert setup_generation_size("landscape", 896) == (896, 672)
    assert setup_generation_size("portrait", 896) == (672, 896)
    assert setup_generation_size("square", 896) == (896, 896)
    assert deterministic_seed("run", "openverse", 1) == deterministic_seed("run", "openverse", 1)
    assert deterministic_seed("run", "openverse", 1) != deterministic_seed("run", "openverse", 2)


def test_perceptual_hash_flags_exact_copy_and_accepts_different_patterns(tmp_path):
    reference = tmp_path / "reference.png"
    Image.new("RGB", (256, 192), (120, 140, 160)).save(reference)
    copy = tmp_path / "copy.png"
    Image.open(reference).save(copy)
    stripes = tmp_path / "stripes.png"
    image = Image.new("RGB", (256, 192), (240, 230, 220))
    draw = ImageDraw.Draw(image)
    for x in range(0, 256, 16):
        draw.rectangle([x, 0, x + 7, 192], fill=(20, 40, 70))
    image.save(stripes)
    refs = [{"candidate_id": "c001", "title": "reference", "path": str(reference)}]
    exact = compare_generated_to_references(copy, refs, threshold=10)
    assert exact["hamming_distance"] == 0
    assert exact["near_copy"] is True
    different = compare_generated_to_references(stripes, refs, threshold=10)
    assert different["hamming_distance"] == hamming_distance(
        int(different["generated_hash"], 16),
        int(exact["generated_hash"], 16),
    )
    assert different["hamming_distance"] > 10
    assert different["near_copy"] is False


def _candidate(provider, index):
    return Candidate(
        id=f"{provider}-c{index:03d}",
        title=f"{provider} harbor {index}",
        source_page_url=f"https://example.test/{provider}/{index}",
        image_url=f"https://example.test/{provider}/{index}.jpg",
        thumbnail_url=f"https://example.test/{provider}/{index}-thumb.jpg",
        mime="image/jpeg",
        width=1600,
        height=1200,
        sha1=None,
        description="harbor references for the inspiration test",
        categories=[],
        license=LicenseAssessment(
            allowed=True,
            reason="not evaluated: test placeholder",
            license_id="not-evaluated",
            license_name="Not evaluated",
            license_url=None,
            attribution_required=False,
            artist="",
            credit="test",
            attribution_line="test",
        ),
        search_provenance=["test"],
        first_seen_order=index,
        provider=provider,
        provider_item_id=f"{provider}-{index}",
    )


@pytest.mark.parametrize("inspiration", [True, False])
def test_inspiration_pipeline_generates_new_references_before_parallel_painting(tmp_path, monkeypatch, inspiration):
    monkeypatch.setenv("PAINTER_INSPIRATION", "1" if inspiration else "0")
    refs = 2 if inspiration else 0
    monkeypatch.setenv("PAINTER_FETCH_SOURCE_PAGE", "false")
    monkeypatch.setenv("PAINTER_LICENSE_GATE", "false")
    providers = ["openverse", "met"]
    provider_candidates = {provider: [_candidate(provider, 1), _candidate(provider, 2)] for provider in providers}
    brief_calls = []
    generation_calls = []
    selection_calls = []
    paint_calls = []

    def fake_search(provider_id, query, settings, logger, client=None):
        return ProviderOutcome(
            provider_id=provider_id,
            display_name=DISPLAY_NAMES[provider_id],
            candidates=provider_candidates[provider_id],
            requests=[{"provider": provider_id, "label": "unit-test", "record_count": 2}],
        )

    def fake_fetch_thumbnails(settings, candidates, run_dir, logger):
        output = []
        thumbs = Path(run_dir) / "thumbs"
        thumbs.mkdir(exist_ok=True)
        for candidate in candidates:
            path = thumbs / f"{candidate.id}.jpg"
            Image.new("RGB", (256, 192), (125, 145, 165)).save(path, format="JPEG")
            output.append((candidate, path))
        return output

    def fake_brief(
        settings, llm, subject, source_label, references, prepared_images, run_dir, logger,
        *, style="expressive painterly oil study", aspect="auto", variation_note="",
    ):
        provider = Path(run_dir).name
        brief_calls.append((provider, len(references), len(prepared_images), style, aspect))
        brief = _valid_brief()
        brief["title"] = f"New {provider} harbor concept"
        brief["style"] = style
        if aspect in {"landscape", "portrait", "square"}:
            brief["aspect"] = aspect
        record = {
            "schema": "painter_inspiration_brief_v1",
            "model": "fake-vlm",
            "attempts": 1,
            "subject": subject,
            "provider": source_label,
            "style": style,
            "variation": variation_note,
            "reference_ids": [item.id for item in references],
            "reference_urls": [item.source_page_url for item in references],
            "reference_thumbnails": [
                str(path.resolve().relative_to(Path(run_dir).resolve()))
                if path.resolve().is_relative_to(Path(run_dir).resolve())
                else str(path.resolve())
                for _candidate, path in prepared_images
            ],
            "prompt_path": "inspiration_prompt.txt",
            "brief": brief,
        }
        (Path(run_dir) / "brief.json").write_text(json.dumps(record), encoding="utf-8")
        return record

    def fake_generate(settings, jobs, run_dir, logger):
        generation_calls.append(jobs)
        results = []
        for job in jobs:
            output = Path(job["output"])
            output.parent.mkdir(parents=True, exist_ok=True)
            image = Image.new("RGB", (128, 96), (240, 230, 220))
            draw = ImageDraw.Draw(image)
            for x in range(0, 128, 8):
                draw.rectangle([x, 0, x + 3, 96], fill=(20, 40, 70))
            image.save(output, format="PNG")
            results.append(
                {
                    "job_id": job["job_id"],
                    "ok": True,
                    "output": str(output),
                    "seed": job["seed"],
                    "width": job["width"],
                    "height": job["height"],
                    "elapsed_s": 0.01,
                }
            )
        payload = {
            "model": "fake-sdxl",
            "backend": "diffusers",
            "device": "cpu",
            "dtype": "float32",
            "jobs": results,
        }
        (Path(run_dir) / "imagegen_results.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        return payload

    def fake_choose_generated(settings, llm, brief_record, candidates, run_dir, logger):
        selection_calls.append((Path(run_dir).name, len(candidates)))
        return {
            "schema": "painter_generated_selection_v1",
            "model": "fake-vlm",
            "attempts": 1,
            "chosen_id": candidates[0]["id"],
            "reason": "Clear harbor composition with readable shapes and strong tonal separation for an oil study.",
            "scores": {"clarity": 4, "composition": 4, "contrast": 4, "painting_feasibility": 4},
            "problems": [],
        }

    gallery_instances = []

    class FakeGallery:
        def __init__(self, run_dir, theme, cards, logger, **kwargs):
            self.cards = cards
            self.statuses = {card["slug"]: "queued" for card in cards}
            self.finished = False
            self.started = False
            gallery_instances.append(self)

        def start(self):
            self.started = True

        def set_worker_status(self, slug, status, **kwargs):
            self.statuses[slug] = status

        def finish(self, **kwargs):
            self.finished = True

    def fake_paint_source(state, settings, logger, viewer, max_side):
        paint_calls.append((state["provider_id"], state.get("painting_reference_path"), max_side))
        viewer.set_worker_status(state["provider_id"], "painting")
        source_dir = Path(state["source_dir"])
        final = source_dir / "final.png"
        Image.new("RGB", (64, 48), (170, 120, 80)).save(final)
        state["status"] = "completed"
        state["paint"] = {"duration_s": 0.01}
        state["final_export"] = {
            "path": str(final),
            "width": 1600,
            "height": 1200,
            "sha256": "test",
        }
        viewer.set_worker_status(state["provider_id"], "completed")

    monkeypatch.setattr(inspiration_module, "search_provider", fake_search)
    monkeypatch.setattr(inspiration_module, "fetch_vlm_thumbnails", fake_fetch_thumbnails)
    monkeypatch.setattr(inspiration_module, "create_inspiration_brief", fake_brief)
    monkeypatch.setattr(inspiration_module, "generate_with_lease", fake_generate)
    monkeypatch.setattr(inspiration_module, "choose_generated_candidate", fake_choose_generated)
    monkeypatch.setattr(inspiration_module, "GalleryPaintingView", FakeGallery)
    monkeypatch.setattr(inspiration_module, "_paint_source", fake_paint_source)

    result = inspiration_module.run_inspiration_pipeline(
        "a lantern-lit harbor at dusk",
        workspace=tmp_path,
        echo=False,
        open_viewer=False,
        concurrency=2,
        source_ids=providers,
        style="cinematic",
        aspect="landscape",
        concept_count=2,
        oil_painting=True,
    )
    assert result["schema"] == "painter_inspiration_result_v2"
    assert result["status"] == "completed"
    assert result["style"] == "cinematic"
    assert result["summary"]["completed_paintings"] == 2
    assert result["summary"]["concepts_planned"] == 2
    assert result["summary"]["board_references"] == (4 if inspiration else 0)
    assert len(brief_calls) == 2 and all(item[1:] == (refs, refs, "cinematic", "landscape") for item in brief_calls)
    assert len(generation_calls) == 1
    jobs = generation_calls[0]
    assert len(jobs) == 2
    assert all("image" not in job and "reference" not in job and "source_image" not in job for job in jobs)
    assert all(job["prompt"].startswith("cinematic, ") and _valid_brief()["image_prompt"] in job["prompt"] for job in jobs)
    assert all("Artistic style: cinematic." in job["prompt"] for job in jobs)
    assert selection_calls == []
    assert len(paint_calls) == 2
    assert {provider for provider, _reference, _side in paint_calls} == {"concept_1", "concept_2"}
    assert all("concepts" in str(reference) and "download" in str(reference) for _provider, reference, _side in paint_calls)
    assert all(Path(reference).is_file() for _provider, reference, _side in paint_calls)
    for state in result["sources"]:
        assert state["status"] in {"board_used", "board_reserve"}
        assert len(state["reference_thumbnails"]) == 2
    if not inspiration:
        assert result["sources"] == []
    for state in result["concepts"]:
        assert state["status"] == "completed"
        assert len(state["generated_candidates"]) == 1
        assert state["generated_selection"]["chosen_id"] == "generated_1"
        assert state["generated_selection"]["mode"] == "single_candidate"
        assert state["concept_id"] in {"concept_1", "concept_2"}
        assert len(state["source_providers"]) == refs
        reference = Path(state["painting_reference_path"])
        assert reference == Path(state["source_dir"]) / "download" / "reference.png"
        assert reference.read_bytes() != b""
        sidecar = json.loads((reference.parent / "reference.json").read_text(encoding="utf-8"))
        assert sidecar["origin"] == "ai_generated_from_text_brief"
        assert sidecar["candidate_policy"] == "single_generated_reference"
        assert sidecar["originality_check"] is None
        assert sidecar["source_pixels_used_by_generator"] is False
        assert sidecar["source_pixels_used_by_painter"] is False
        assert state["brief"]["title"].startswith("New ")
    assert len(gallery_instances) == 1 and gallery_instances[0].finished
    assert {card["slug"] for card in gallery_instances[0].cards} == {"concept_1", "concept_2"}
    assert all(card["style"] == "cinematic" for card in gallery_instances[0].cards)
    assert all(card["license_text"].startswith("Style: cinematic") for card in gallery_instances[0].cards)
    assert all(len(card["inspiration_items"]) == refs for card in gallery_instances[0].cards)
    run_dir = Path(result["artifacts"]["run_dir"])
    assert (run_dir / "imagegen_results.json").is_file()
    assert (run_dir / "concepts" / "concept_1" / "brief.json").is_file()
    assert (run_dir / "concepts" / "concept_1" / "generated" / "candidate_1.png").is_file()
    assert (run_dir / "inspiration_board.json").is_file()
    assert (run_dir / "inspiration_board.html").is_file()
    board = json.loads((run_dir / "inspiration_board.json").read_text(encoding="utf-8"))
    assert board["reference_count"] == (4 if inspiration else 0) and board["concept_count"] == 2
    assert all(len(concept["reference_board_ids"]) == refs for concept in board["concepts"])
    assert result["artifacts"]["contact_sheet"] and Path(result["artifacts"]["contact_sheet"]).is_file()
    assert result["artifacts"]["output_zip"] and Path(result["artifacts"]["output_zip"]).is_file()
    with __import__("zipfile").ZipFile(result["artifacts"]["output_zip"]) as archive:
        names = archive.namelist()
        assert "contact-sheet.jpg" in names
        assert "inspiration_board.json" in names
        assert "concepts/concept_1/final.png" in names
    saved = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    assert saved["status"] == "completed" and len(saved["paintings"]) == 2

    # Generated-only run: the chosen AI references become final images, with no
    # gallery viewer and no Hydrogen Brush paint calls.
    galleries_before = len(gallery_instances)
    paints_before = len(paint_calls)
    generated_result = inspiration_module.run_inspiration_pipeline(
        "a lantern-lit harbor at dusk",
        workspace=tmp_path,
        echo=False,
        open_viewer=False,
        concurrency=2,
        source_ids=providers,
        style="cinematic",
        aspect="landscape",
        concept_count=2,
        oil_painting=False,
    )
    assert generated_result["oil_painting"] is False
    assert generated_result["status"] == "completed"
    assert generated_result["summary"]["completed_images"] == 2
    assert generated_result["summary"]["oil_painting"] is False
    assert generated_result["live_view"]["mode"] == "generated_images_only"
    assert generated_result["imagegen_requested"]["candidates_per_concept"] == 1
    assert generated_result["imagegen_requested"]["candidate_policy"] == "single_generated_reference"
    assert generated_result["imagegen_requested"]["similarity_threshold"] is None
    assert selection_calls == []
    assert len(gallery_instances) == galleries_before
    assert len(paint_calls) == paints_before
    for concept in generated_result["concepts"]:
        assert concept["status"] == "completed"
        assert concept["paint"]["mode"] == "generated_image_only"
        assert Path(concept["final_export"]["path"]).is_file()
        assert not (Path(concept["source_dir"]) / "hydrogen" / "oil.ora").exists()
    generated_zip = Path(generated_result["artifacts"]["output_zip"])
    with __import__("zipfile").ZipFile(generated_zip) as archive:
        names = archive.namelist()
        assert "concepts/concept_1/final.png" in names
        assert not any(name.endswith("hydrogen/oil.ora") for name in names)
