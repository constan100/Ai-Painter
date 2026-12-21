import io
from dataclasses import replace

import httpx
import pytest
from PIL import Image

from painter_pipeline.config import load_settings
from painter_pipeline.filtering import filter_candidates
from painter_pipeline.models import Candidate, LicenseAssessment
from painter_pipeline.providers import (
    _openverse_license,
    ProviderError,
    _commons_title_from_openverse,
    parse_source_ids,
    search_artic,
    search_cleveland,
    search_met,
    search_openverse,
)
from painter_pipeline.runlog import RunLogger


def _json_response(request, payload):
    return httpx.Response(200, json=payload, request=request)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_parse_source_ids_accepts_aliases_and_rejects_unknown():
    assert parse_source_ids("commons,aic,cma,openverse") == [
        "wikimedia_commons",
        "artic",
        "cleveland",
        "openverse",
    ]
    assert parse_source_ids("met,met,artic") == ["met", "artic"]
    try:
        parse_source_ids("google-images")
    except ValueError as exc:
        assert "unknown source" in str(exc)
    else:
        raise AssertionError("unknown source should be rejected")


def test_openverse_license_requires_real_cc_url_and_creator_for_by():
    by = {
        "license": "by",
        "license_version": "4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "creator": "A Photographer",
        "source": "flickr",
    }
    ok = _openverse_license(by, load_settings(), title="Test", source_page="https://example.test/a")
    assert ok.allowed is True
    assert ok.license_id == "cc-by-4.0"
    assert ok.attribution_required is True
    assert ok.artist == "A Photographer"

    missing_creator = dict(by, creator="")
    assert _openverse_license(missing_creator, load_settings(), title="Test", source_page="https://example.test/a").allowed is False
    bad_url = dict(by, license_url="https://example.test/licenses/by/4.0/")
    assert _openverse_license(bad_url, load_settings(), title="Test", source_page="https://example.test/a").allowed is False
    by_sa = dict(by, license="by-sa")
    assert _openverse_license(by_sa, load_settings(), title="Test", source_page="https://example.test/a").allowed is False


def test_openverse_maps_allowed_public_domain_to_candidate(tmp_path):
    settings = replace(load_settings(), provider_scan_limit=10, license_gate=True)

    def handler(request):
        assert request.url.host == "api.openverse.org"
        return _json_response(
            request,
            {
                "result_count": 1,
                "results": [
                    {
                        "id": "ov-1",
                        "title": "<b>Lighthouse</b> at dusk",
                        "url": "https://images.example.test/lighthouse.jpg",
                        "thumbnail": "https://api.openverse.org/v1/images/ov-1/thumb/",
                        "foreign_landing_url": "https://source.example.test/lighthouse",
                        "creator": "A Photographer",
                        "license": "cc0",
                        "license_version": "1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "source": "flickr",
                        "width": 1800,
                        "height": 1200,
                        "tags": [{"name": "lighthouse"}, {"name": "coast"}],
                    }
                ],
            },
        )

    logger = RunLogger(tmp_path, echo=False)
    with _client(handler) as client:
        outcome = search_openverse("lighthouse", settings, logger, client)
    assert len(outcome.candidates) == 1
    candidate = outcome.candidates[0]
    assert candidate.id == "openverse-c001"
    assert candidate.provider == "openverse"
    assert candidate.title == "Lighthouse at dusk"
    assert candidate.license.allowed is True
    assert candidate.license.license_id == "cc0"
    assert candidate.width == 1800 and candidate.height == 1200
    assert candidate.description
    assert outcome.requests and outcome.requests[0]["record_count"] == 1


def test_openverse_429_fails_fast_instead_of_hammering_anonymous_quota(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(
            429,
            headers={"retry-after": "3600"},
            json={"detail": "Request was throttled. Please register."},
            request=request,
        )

    logger = RunLogger(tmp_path, echo=False)
    with _client(handler) as client:
        with pytest.raises(ProviderError, match="rate limited"):
            search_openverse("lighthouse", load_settings(), logger, client)
    assert len(calls) == 1


def test_openverse_wikimedia_index_title_can_come_from_original_image_url():
    item = {
        "foreign_landing_url": "https://commons.wikimedia.org/w/index.php?curid=123",
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Fleetwood_lighthouse_%28333%29.jpg",
    }
    assert _commons_title_from_openverse(item) == "File:Fleetwood lighthouse (333).jpg"


def test_artic_api_uses_no_key_but_sends_requested_user_agent_header(tmp_path):
    settings = replace(load_settings(), provider_scan_limit=10, license_gate=True)
    seen_header = {}

    def handler(request):
        if request.url.host == "api.artic.edu":
            seen_header["value"] = request.headers.get("AIC-User-Agent")
            return _json_response(
                request,
                {
                    "config": {"iiif_url": "https://www.artic.edu/iiif/2"},
                    "data": [
                        {
                            "id": 42,
                            "title": "Rocky Coast",
                            "image_id": "image-abc",
                            "is_public_domain": True,
                            "thumbnail": {"width": 6000, "height": 4000},
                            "artist_display": "An Artist",
                            "medium_display": "Oil on canvas",
                            "classification_title": "painting",
                            "date_display": "1900",
                        }
                    ],
                },
            )
        return httpx.Response(404, request=request)

    logger = RunLogger(tmp_path, echo=False)
    with httpx.Client(
        transport=httpx.MockTransport(handler),
        headers={"AIC-User-Agent": settings.user_agent},
    ) as client:
        outcome = search_artic("lighthouse", settings, logger, client)
    assert seen_header["value"] == settings.user_agent
    assert len(outcome.candidates) == 1
    candidate = outcome.candidates[0]
    assert candidate.provider == "artic"
    assert candidate.id == "artic-c001"
    assert candidate.license.license_id == "cc0"
    assert candidate.allow_artwork is True
    assert candidate.request_headers == {"AIC-User-Agent": settings.user_agent}
    assert candidate.width == 2400 and candidate.height == 1600
    assert "/full/2400,/0/default.jpg" in candidate.image_url
    assert "/full/1686,/0/default.jpg" in candidate.inspection_url
    approved, _rejected = filter_candidates([candidate], settings)
    assert [item.id for item in approved] == ["artic-c001"]


def test_cleveland_maps_cc0_print_and_rejects_non_cc0(tmp_path):
    settings = replace(load_settings(), provider_scan_limit=10, license_gate=True)

    def handler(request):
        assert request.url.host == "openaccess-api.clevelandart.org"
        return _json_response(
            request,
            {
                "data": [
                    {
                        "id": 7,
                        "title": "A Painting",
                        "share_license_status": "CC0",
                        "url": "https://clevelandart.org/art/7",
                        "type": "Painting",
                        "creation_date": "1900",
                        "creators": [{"description": "Artist Name"}],
                        "images": {
                            "web": {"url": "https://cdn.example.test/web.jpg", "width": "900", "height": "600"},
                            "print": {"url": "https://cdn.example.test/print.jpg", "width": "3400", "height": "2267"},
                        },
                    },
                    {
                        "id": 8,
                        "title": "Copyrighted",
                        "share_license_status": "Copyrighted",
                        "images": {"web": {"url": "https://cdn.example.test/no.jpg"}},
                    },
                ],
            },
        )

    with _client(handler) as client:
        outcome = search_cleveland("painting", settings, RunLogger(tmp_path, echo=False), client)
    assert len(outcome.candidates) == 1
    candidate = outcome.candidates[0]
    assert candidate.id == "cleveland-c001"
    assert candidate.license.license_id == "cc0"
    assert candidate.image_url == "https://cdn.example.test/print.jpg"
    assert candidate.width == 3400 and candidate.height == 2267
    assert candidate.allow_artwork is True


def test_met_v1_1_search_reads_dimensions_without_an_api_key(tmp_path):
    settings = replace(load_settings(), provider_scan_limit=3, license_gate=True)
    buffer = io.BytesIO()
    Image.new("RGB", (900, 1200), (120, 90, 60)).save(buffer, format="JPEG")
    jpeg = buffer.getvalue()
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path.endswith("/v1.1/search"):
            assert "api_key" not in request.url.params
            return _json_response(request, {"total": 2, "objectIDs": [1, 2]})
        if request.url.path.endswith("/objects/1"):
            return _json_response(
                request,
                {
                    "objectID": 1,
                    "title": "Sea Sketch",
                    "isPublicDomain": True,
                    "primaryImage": "https://images.metmuseum.org/original.jpg",
                    "primaryImageSmall": "https://images.metmuseum.org/small.jpg",
                    "objectURL": "https://www.metmuseum.org/art/collection/search/1",
                    "artistDisplayName": "An Artist",
                    "classification": "Paintings",
                    "objectName": "Painting",
                },
            )
        if request.url.path.endswith("/objects/2"):
            return _json_response(
                request,
                {"objectID": 2, "title": "Not public", "isPublicDomain": False},
            )
        if request.url.host == "images.metmuseum.org":
            return httpx.Response(200, content=jpeg, headers={"content-type": "image/jpeg"}, request=request)
        return httpx.Response(404, request=request)

    with _client(handler) as client:
        outcome = search_met("sea", settings, RunLogger(tmp_path, echo=False), client)
    assert any("/v1.1/search" in call for call in calls)
    assert any("/objects/1" in call for call in calls)
    assert len(outcome.candidates) == 1
    candidate = outcome.candidates[0]
    assert candidate.id == "met-c001"
    assert candidate.provider == "met"
    assert candidate.width == 900 and candidate.height == 1200
    assert candidate.license.license_id == "cc0"
    assert candidate.allow_artwork is True


def test_filtering_allows_museum_artwork_only_when_flagged():
    settings = load_settings()
    license_assessment = LicenseAssessment(
        allowed=True,
        reason="allowed: CC0",
        license_id="cc0",
        license_name="CC0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        attribution_required=False,
        artist="Artist",
        credit="Museum",
        attribution_line="Artist - painting - CC0",
    )
    common = dict(
        id="x",
        title="Lighthouse painting",
        source_page_url="https://example.test/object",
        image_url="https://example.test/image.jpg",
        thumbnail_url="https://example.test/thumb.jpg",
        mime="image/jpeg",
        width=1800,
        height=1200,
        sha1=None,
        description="",
        categories=["paintings"],
        license=license_assessment,
        search_provenance=["test"],
        first_seen_order=1,
    )
    ordinary = Candidate(**common)
    artwork = Candidate(**common, allow_artwork=True)
    approved, _ = filter_candidates([ordinary, artwork], settings)
    assert [item.id for item in approved] == ["x"]
    assert ordinary.approved is False
    assert any("painting" in reason for reason in ordinary.filter_reasons)
    assert artwork.approved is True
