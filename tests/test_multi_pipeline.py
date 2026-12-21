import json
import threading
from pathlib import Path

from PIL import Image

import painter_pipeline.multi_pipeline as multi_module
from painter_pipeline.download import DownloadOutcome
from painter_pipeline.models import Candidate, LicenseAssessment
from painter_pipeline.multi_pipeline import run_multi_source_pipeline
from painter_pipeline.providers import DISPLAY_NAMES, ProviderOutcome
from painter_pipeline.selection import SelectionOutcome


def _candidate(provider, index, source_url=None, image_url=None):
    return Candidate(
        id=f"{provider}-c{index:03d}",
        title=f"{provider} lighthouse {index}",
        source_page_url=source_url or f"https://example.test/{provider}/{index}",
        image_url=image_url or f"https://example.test/{provider}/{index}.jpg",
        thumbnail_url=f"https://example.test/{provider}/{index}-thumb.jpg",
        mime="image/jpeg",
        width=1600,
        height=1200,
        sha1=None,
        description=f"{provider} coastal lighthouse",
        categories=[],
        license=LicenseAssessment(
            allowed=True,
            reason="allowed: CC0",
            license_id="cc0",
            license_name="CC0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            attribution_required=False,
            artist="Test Artist",
            credit="Test Source",
            attribution_line="Test Artist - lighthouse - CC0",
            usage_terms="CC0",
            copyrighted=False,
        ),
        search_provenance=["unit test"],
        first_seen_order=index,
        provider=provider,
        provider_item_id=f"{provider}-{index}",
        inspection_url=f"https://example.test/{provider}/{index}-large.jpg",
    )


def test_multi_source_flow_shortlists_each_source_and_paints_winners_concurrently(tmp_path, monkeypatch):
    # Avoid starting a Fetch MCP process; orchestration is the behavior under test.
    monkeypatch.setenv("PAINTER_FETCH_SOURCE_PAGE", "false")
    monkeypatch.setenv("PAINTER_WATERMARK_CHECK", "false")
    openverse_candidates = [_candidate("openverse", i) for i in range(1, 8)]
    met_candidates = [_candidate("met", i) for i in range(1, 8)]
    # One duplicate from another source must not consume a Met shortlist slot or be painted twice.
    duplicate = _candidate(
        "met",
        0,
        source_url=openverse_candidates[0].source_page_url,
        image_url=openverse_candidates[0].image_url,
    )
    met_candidates.insert(0, duplicate)
    search_calls = []
    shortlist_sizes = {}
    selection_candidates = {}

    def fake_search_provider(provider_id, query, settings, logger, client=None):
        search_calls.append((provider_id, query))
        return ProviderOutcome(
            provider_id=provider_id,
            display_name=DISPLAY_NAMES[provider_id],
            candidates=openverse_candidates if provider_id == "openverse" else met_candidates,
            requests=[{"provider": provider_id, "label": "unit-test", "record_count": 8}],
        )

    def fake_choose_candidate(settings, theme, approved, llm, run_dir, logger, mode, verify_chosen=None):
        provider = Path(run_dir).name
        shortlist_sizes[provider] = len(approved)
        assert len(approved) == 5
        assert len({item.id for item in approved}) == 5
        chosen = approved[0]
        selection_candidates[provider] = chosen.id
        outcome = SelectionOutcome(
            candidate=chosen,
            reason="Clear lighthouse subject with strong contrast and manageable shapes for an oil study.",
            scores={"clarity": 5, "composition": 4, "contrast": 4, "painting_feasibility": 5},
            raw_choice={},
            mode=mode,
            model="fake-vlm",
            prompt_path="selection_prompt.txt",
            attached_images=[],
            attempts=1,
        )
        (Path(run_dir) / "selection.json").write_text(
            json.dumps(outcome.to_dict(), ensure_ascii=False), encoding="utf-8"
        )
        return outcome

    downloads = []

    def fake_download_selected(settings, theme, run_dir, candidate, selection, logger):
        downloads.append((Path(run_dir).name, candidate.id))
        download_dir = Path(run_dir) / "download"
        download_dir.mkdir(parents=True, exist_ok=True)
        reference = download_dir / "reference.png"
        Image.new("RGB", (24, 18), (80, 110, 140)).save(reference)
        return DownloadOutcome(
            reference_path=reference,
            sidecar_path=download_dir / "reference.json",
            source_path=download_dir / "source.jpg",
            metadata={"test": True},
        )

    active = 0
    max_active = 0
    active_lock = threading.Lock()
    both_started = threading.Barrier(2)
    paint_calls = []

    def fake_paint(settings, run_dir, reference_path, logger, *, max_side=None):
        nonlocal active, max_active
        with active_lock:
            active += 1
            max_active = max(max_active, active)
            paint_calls.append((Path(run_dir).name, max_side, Path(reference_path).is_file()))
        try:
            both_started.wait(timeout=10)
            return {
                "duration_s": 0.01,
                "outputs": {"oil_png": {"width": 1600, "height": 1200}},
            }
        finally:
            with active_lock:
                active -= 1

    def fake_finalize(run_dir, paint, logger):
        final_path = Path(run_dir) / "final.png"
        Image.new("RGB", (32, 24), (120, 90, 70)).save(final_path)
        return {
            "path": str(final_path),
            "relative_path": "final.png",
            "width": 1600,
            "height": 1200,
            "sha256": "unit-test",
        }

    gallery_instances = []

    class FakeGallery:
        def __init__(self, run_dir, theme, cards, logger, **kwargs):
            self.run_dir = Path(run_dir)
            self.theme = theme
            self.cards = cards
            self.kwargs = kwargs
            self.url = "http://127.0.0.1:test/"
            self.statuses = {card["slug"]: "queued" for card in cards}
            self.finished = False
            gallery_instances.append(self)

        def start(self):
            self.started = True

        def set_worker_status(self, slug, status, **kwargs):
            self.statuses[slug] = status

        def finish(self, *, result=None, error=None):
            self.finished = True
            self.final_result = result
            self.final_error = error

    monkeypatch.setattr(multi_module, "search_provider", fake_search_provider)
    monkeypatch.setattr(multi_module, "choose_candidate", fake_choose_candidate)
    monkeypatch.setattr(multi_module, "download_selected", fake_download_selected)
    monkeypatch.setattr(multi_module, "paint_with_hydrogen", fake_paint)
    monkeypatch.setattr(multi_module, "finalize_png_export", fake_finalize)
    monkeypatch.setattr(multi_module, "GalleryPaintingView", FakeGallery)

    result = run_multi_source_pipeline(
        "lighthouse",
        workspace=tmp_path,
        echo=False,
        open_viewer=False,
        concurrency=2,
        source_ids=["openverse", "met"],
    )
    assert result["status"] == "completed"
    assert result["summary"]["completed_paintings"] == 2
    assert result["summary"]["parallel_workers"] == 2
    assert result["summary"]["failed_sources"] == []
    assert len(result["paintings"]) == 2
    assert {item["source"] for item in result["paintings"]} == {"openverse", "met"}
    assert search_calls == [("openverse", "lighthouse"), ("met", "lighthouse")]
    assert shortlist_sizes == {"openverse": 5, "met": 5}
    assert downloads == [("openverse", "openverse-c001"), ("met", "met-c001")]
    assert len(paint_calls) == 2 and all(item[1] == 1600 for item in paint_calls)
    assert all(item[2] for item in paint_calls)
    assert max_active == 2, "both winning sources should paint at the same time"
    met_state = next(state for state in result["sources"] if state["provider_id"] == "met")
    assert met_state["duplicate_count"] >= 1
    assert all(state["status"] == "completed" for state in result["sources"])
    run_dir = Path(result["artifacts"]["run_dir"])
    assert (run_dir / "sources" / "openverse" / "result.json").is_file()
    assert (run_dir / "sources" / "met" / "result.json").is_file()
    assert (run_dir / "sources" / "met" / "final.png").is_file()
    assert (run_dir / "result.json").is_file()
    saved = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    assert saved["schema"] == "painter_multi_source_result_v1"
    assert saved["status"] == "completed"
    assert len(gallery_instances) == 1
    gallery = gallery_instances[0]
    assert gallery.started is True and gallery.finished is True
    assert {card["slug"] for card in gallery.cards} == {"openverse", "met"}
    assert gallery.statuses == {"openverse": "completed", "met": "completed"}
    assert gallery.kwargs["open_browser"] is False


def test_source_failure_does_not_stop_other_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("PAINTER_FETCH_SOURCE_PAGE", "false")
    monkeypatch.setenv("PAINTER_WATERMARK_CHECK", "false")
    good = _candidate("openverse", 1)

    def fake_search(provider_id, query, settings, logger, client=None):
        if provider_id == "met":
            raise RuntimeError("source API unavailable")
        return ProviderOutcome(provider_id=provider_id, display_name=DISPLAY_NAMES[provider_id], candidates=[good])

    def fake_choose(settings, theme, approved, llm, run_dir, logger, mode, verify_chosen=None):
        return SelectionOutcome(
            candidate=approved[0],
            reason="Clear subject and strong contrast make a practical oil study for this test.",
            scores={"clarity": 4, "composition": 4, "contrast": 4, "painting_feasibility": 4},
            raw_choice={},
            mode=mode,
            model="fake",
            prompt_path="selection_prompt.txt",
            attached_images=[],
            attempts=1,
        )

    def fake_download(settings, theme, run_dir, candidate, selection, logger):
        download_dir = Path(run_dir) / "download"
        download_dir.mkdir(parents=True, exist_ok=True)
        ref = download_dir / "reference.png"
        Image.new("RGB", (8, 8)).save(ref)
        return DownloadOutcome(ref, download_dir / "reference.json", download_dir / "source.jpg", {})

    def fake_paint(settings, run_dir, reference_path, logger, *, max_side=None):
        return {"duration_s": 0.01, "outputs": {"oil_png": {"width": 1600, "height": 1200}}}

    def fake_finalize(run_dir, paint, logger):
        final = Path(run_dir) / "final.png"
        Image.new("RGB", (8, 8)).save(final)
        return {"path": str(final), "width": 1600, "height": 1200, "sha256": "x"}

    class QuietGallery:
        def __init__(self, *args, **kwargs):
            self.statuses = {}

        def start(self):
            pass

        def set_worker_status(self, slug, status, **kwargs):
            self.statuses[slug] = status

        def finish(self, **kwargs):
            pass

    monkeypatch.setattr(multi_module, "search_provider", fake_search)
    monkeypatch.setattr(multi_module, "choose_candidate", fake_choose)
    monkeypatch.setattr(multi_module, "download_selected", fake_download)
    monkeypatch.setattr(multi_module, "paint_with_hydrogen", fake_paint)
    monkeypatch.setattr(multi_module, "finalize_png_export", fake_finalize)
    monkeypatch.setattr(multi_module, "GalleryPaintingView", QuietGallery)

    result = run_multi_source_pipeline(
        "lighthouse",
        workspace=tmp_path,
        echo=False,
        open_viewer=False,
        concurrency=2,
        source_ids=["met", "openverse"],
    )
    assert result["status"] == "partial"
    assert result["summary"]["failed_sources"] == ["met"]
    assert result["summary"]["completed_paintings"] == 1
    assert result["summary"]["skipped_sources"] == []
    by_source = {state["provider_id"]: state for state in result["sources"]}
    assert by_source["met"]["status"] == "failed"
    assert "source API unavailable" in by_source["met"]["error"]["message"]
    assert by_source["openverse"]["status"] == "completed"
