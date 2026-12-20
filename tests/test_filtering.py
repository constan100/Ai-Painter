from painter_pipeline.config import load_settings
from painter_pipeline.filtering import filter_candidates
from painter_pipeline.models import Candidate, LicenseAssessment


SETTINGS = load_settings()


def make_candidate(**overrides):
    license_info = LicenseAssessment(
        allowed=True,
        reason="allowed: CC BY",
        license_id="cc-by-4.0",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution_required=True,
        artist="Example Photographer",
        credit="Example",
        attribution_line="Example Photographer - Example - CC BY 4.0 - https://commons.wikimedia.org/wiki/File:Example.jpg",
    )
    values = dict(
        id="c001",
        title="File:Lighthouse at sunset.jpg",
        source_page_url="https://commons.wikimedia.org/wiki/File:Lighthouse_at_sunset.jpg",
        image_url="https://upload.wikimedia.org/example.jpg",
        thumbnail_url="https://upload.wikimedia.org/example-thumb.jpg",
        mime="image/jpeg",
        width=1800,
        height=1200,
        sha1="a" * 40,
        description="A white lighthouse stands on a rocky coast under a warm evening sky.",
        categories=["Quality images", "Lighthouses at sunset", "Rocky coasts"],
        license=license_info,
        search_provenance=["MCP search 1 rank 1"],
        first_seen_order=1,
    )
    values.update(overrides)
    return Candidate(**values)


def test_good_candidate_passes_and_receives_quality_bonus():
    candidate = make_candidate()
    approved, rejected = filter_candidates([candidate], SETTINGS)
    assert approved == [candidate]
    assert not rejected
    assert candidate.approved
    assert candidate.heuristic_score > 1.5
    assert any("quality-image" in note for note in candidate.heuristic_notes)


def test_small_low_resolution_and_bad_mime_are_rejected():
    small = make_candidate(id="c001", width=640, height=480)
    gif = make_candidate(id="c002", mime="image/gif")
    approved, rejected = filter_candidates([small, gif], SETTINGS)
    assert not approved
    assert any("short edge" in reason for reason in small.filter_reasons)
    assert any("unsupported MIME" in reason for reason in gif.filter_reasons)
    assert len(rejected) == 2


def test_extreme_aspect_ratio_and_non_photographic_tags_are_rejected():
    wide = make_candidate(id="c001", width=4000, height=1000)
    poster = make_candidate(id="c002", title="File:Poster of a lighthouse.jpg")
    painting = make_candidate(id="c003", categories=["Oil paintings of lighthouses", "Lighthouses at sunset"])
    approved, _ = filter_candidates([wide, poster, painting], SETTINGS)
    assert not approved
    assert any("aspect ratio" in reason for reason in wide.filter_reasons)
    assert any("poster" in reason for reason in poster.filter_reasons)
    assert any("paintings" in reason for reason in painting.filter_reasons)


def test_watermark_or_bad_license_is_rejected():
    watermark = make_candidate(id="c001", description="A lighthouse with a visible watermark in the corner.")
    bad_license = make_candidate(
        id="c002",
        license=LicenseAssessment(
            allowed=False,
            reason="rejected: unknown",
            license_id=None,
            license_name=None,
            license_url=None,
            attribution_required=False,
            artist="",
            credit="",
            attribution_line="",
        ),
    )
    approved, rejected = filter_candidates([watermark, bad_license], SETTINGS)
    assert not approved
    assert any("watermark" in reason for reason in watermark.filter_reasons)
    assert any("license:" in reason for reason in bad_license.filter_reasons)


def test_approved_candidates_sort_by_heuristic_score():
    low = make_candidate(id="c001", width=1200, height=900, categories=["Lighthouse"], description="Lighthouse.")
    high = make_candidate(id="c002", first_seen_order=2, categories=["Featured pictures", "Lighthouses at sunset", "Quality images"])
    approved, _ = filter_candidates([low, high], SETTINGS)
    assert [candidate.id for candidate in approved] == ["c002", "c001"]

