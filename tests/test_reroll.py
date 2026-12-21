import json
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

import painter_pipeline.reroll as reroll_module
from painter_pipeline.config import load_settings
from painter_pipeline.reroll import RerollError, reroll_concept


def _striped(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (128, 96), (240, 230, 220))
    draw = ImageDraw.Draw(image)
    for x in range(0, 128, 8):
        draw.rectangle([x, 0, x + 3, 96], fill=(20, 40, 70))
    image.save(path, format="PNG")


def _brief():
    return {
        "title": "The Lantern Quay",
        "subject": "an empty boat and a lantern at a stone quay",
        "setting": "an invented harbor at blue hour",
        "composition": "boat lower left, lantern right of center, open water behind",
        "viewpoint": "low view over the water",
        "lighting": "cool dusk with one warm lantern and reflections",
        "mood": "calm and expectant",
        "palette": ["teal", "amber", "violet"],
        "key_details": ["chipped stone", "silver ripples"],
        "avoid": ["no copied boat silhouette"],
        "aspect": "landscape",
        "style": "moody",
        "image_prompt": "Original expressive oil painting of an empty boat beside a stone quay at blue hour, one warm lantern and liquid reflections on teal water, loose brushwork, readable shapes, textured canvas, no text.",
        "negative_prompt": "text, watermark, signature, logo, border, frame",
    }


def _make_run(tmp_path):
    run_dir = tmp_path / "runs" / "20990101-000000-harbor"
    concept_dir = run_dir / "concepts" / "concept_1"
    concept_dir.mkdir(parents=True)
    thumb = run_dir / "sources" / "met" / "thumbs" / "met-c001.jpg"
    thumb.parent.mkdir(parents=True)
    Image.new("RGB", (256, 192), (120, 140, 160)).save(thumb, format="JPEG")
    brief = _brief()
    brief_record = {
        "schema": "painter_inspiration_brief_v1",
        "model": "fake",
        "attempts": 1,
        "subject": "harbor",
        "provider": "Shared inspiration board",
        "style": "moody",
        "reference_ids": ["met-c001"],
        "reference_urls": ["https://example.test/source"],
        "reference_thumbnails": [str(thumb)],
        "prompt_path": "inspiration_prompt.txt",
        "brief": brief,
    }
    (concept_dir / "brief.json").write_text(json.dumps(brief_record), encoding="utf-8")
    result = {
        "schema": "painter_inspiration_result_v2",
        "flow": "shared_board_inspiration_generation",
        "run_id": run_dir.name,
        "status": "completed",
        "subject": "harbor",
        "theme": "harbor",
        "style": "moody",
        "paint_max_side_requested": 640,
        "concepts": [
            {
                "schema": "painter_inspiration_concept_v1",
                "concept_id": "concept_1",
                "provider_id": "concept_1",
                "display_name": "Concept 1",
                "source_dir": str(concept_dir),
                "status": "completed",
                "brief_record": brief_record,
                "brief": brief,
                "reference_thumbnails": [
                    {"candidate_id": "met-c001", "title": "source", "path": str(thumb)}
                ],
                "inspiration_items": [
                    {
                        "board_id": "ref_01",
                        "candidate_id": "met-c001",
                        "title": "source",
                        "source_url": "https://example.test/source",
                        "provider": "met",
                        "image_path": str(thumb),
                    }
                ],
                "reference_board_ids": ["ref_01"],
                "artifacts": {},
            }
        ],
        "sources": [],
        "paintings": [],
    }
    (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    return run_dir, concept_dir


def test_reroll_uses_new_seeds_and_records_variant(tmp_path, monkeypatch):
    run_dir, concept_dir = _make_run(tmp_path)
    settings = replace(load_settings(workspace=tmp_path), paint_max_side=640)
    generated = []
    paint_args = []
    choose_calls = []

    def fake_generate(_settings, jobs, target_dir, logger):
        generated.append(jobs)
        results = []
        for job in jobs:
            output = Path(job["output"])
            _striped(output)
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
        return {"model": "fake-sdxl", "device": "cpu", "jobs": results}

    def fake_choose(settings_arg, llm, brief_record, candidates, target_dir, logger):
        choose_calls.append(len(candidates))
        return {
            "chosen_id": candidates[0]["id"],
            "reason": "Clean readable shapes and strong tonal separation make this a practical oil study.",
            "scores": {"clarity": 4, "composition": 4, "contrast": 4, "painting_feasibility": 4},
            "attempts": 1,
        }

    def fake_paint(settings_arg, target_dir, reference_path, logger, *, max_side=None):
        paint_args.append((Path(target_dir).name, Path(reference_path), max_side))
        return {"duration_s": 0.25, "outputs": {"oil_png": {"width": 640, "height": 480}}}

    def fake_finalize(target_dir, paint, logger):
        final = Path(target_dir) / "final.png"
        Image.new("RGB", (64, 48), (150, 110, 70)).save(final)
        return {"path": str(final), "width": 640, "height": 480, "sha256": "test-sha"}

    monkeypatch.setattr(reroll_module, "load_settings", lambda workspace=None: settings)
    monkeypatch.setattr(reroll_module, "generate_with_lease", fake_generate)
    monkeypatch.setattr(reroll_module, "choose_generated_candidate", fake_choose)
    monkeypatch.setattr(reroll_module, "paint_with_hydrogen", fake_paint)
    monkeypatch.setattr(reroll_module, "finalize_png_export", fake_finalize)

    summary = reroll_concept(run_dir, "concept_1", workspace=tmp_path)
    assert summary["status"] == "completed"
    assert summary["variant_id"] == "concept_1_v2"
    assert summary["variant_of"] == "concept_1"
    assert summary["seed"] is not None
    assert summary["similarity"] is None
    assert summary["relative_final_png"] == "concepts/concept_1/variants/v2/final.png"
    assert len(generated) == 1 and len(generated[0]) == 1
    assert choose_calls == []
    assert all("Artistic style: moody." in job["prompt"] for job in generated[0])
    assert paint_args == [("v2", Path(summary["reference_png"]), 640)]
    variant_dir = concept_dir / "variants" / "v2"
    assert (variant_dir / "final.png").is_file()
    assert (variant_dir / "download" / "reference.png").is_file()
    assert (variant_dir / "download" / "reference.json").is_file()
    assert (variant_dir / "brief.json").is_file()
    updated = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    parent = updated["concepts"][0]
    assert len(parent["variants"]) == 1
    assert parent["variants"][0]["status"] == "completed"
    assert len(updated["concepts"]) == 1


def test_reroll_generated_only_skips_painting(tmp_path, monkeypatch):
    run_dir, _concept_dir = _make_run(tmp_path)
    result_path = run_dir / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["oil_painting"] = False
    result_path.write_text(json.dumps(result), encoding="utf-8")
    settings = replace(load_settings(workspace=tmp_path), paint_max_side=640)
    paint_calls = []
    choose_calls = []

    def fake_generate(_settings, jobs, _target_dir, _logger):
        results = []
        for job in jobs:
            output = Path(job["output"])
            _striped(output)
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
        return {"model": "fake-sdxl", "device": "cpu", "jobs": results}

    def fake_choose(_settings, _llm, _brief, candidates, _target_dir, _logger):
        choose_calls.append(len(candidates))
        return {
            "chosen_id": candidates[0]["id"],
            "reason": "Clean readable shapes and strong tonal separation make this a practical image.",
            "scores": {"clarity": 4, "composition": 4, "contrast": 4, "painting_feasibility": 4},
            "attempts": 1,
        }

    def fake_paint(*_args, **_kwargs):
        paint_calls.append(True)
        raise AssertionError("oil painting must be skipped")

    monkeypatch.setattr(reroll_module, "load_settings", lambda workspace=None: settings)
    monkeypatch.setattr(reroll_module, "generate_with_lease", fake_generate)
    monkeypatch.setattr(reroll_module, "choose_generated_candidate", fake_choose)
    monkeypatch.setattr(reroll_module, "paint_with_hydrogen", fake_paint)

    summary = reroll_concept(run_dir, "concept_1", workspace=tmp_path)
    assert summary["status"] == "completed"
    assert summary["oil_painting"] is False
    assert summary["painted_ora"] is None
    assert summary["paint_duration_s"] is None
    assert paint_calls == []
    assert choose_calls == []
    variant_dir = Path(summary["final_png"]).parent
    assert (variant_dir / "final.png").is_file()
    assert (variant_dir / "download" / "reference.png").is_file()
    assert not (variant_dir / "hydrogen" / "oil.ora").exists()


def test_reroll_rejects_unknown_concept(tmp_path):
    run_dir, _concept_dir = _make_run(tmp_path)
    try:
        reroll_concept(run_dir, "concept_missing", workspace=tmp_path)
    except RerollError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("unknown concept should fail")
