from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LicenseAssessment:
    allowed: bool
    reason: str
    license_id: str | None
    license_name: str | None
    license_url: str | None
    attribution_required: bool
    artist: str
    credit: str
    attribution_line: str
    usage_terms: str = ""
    copyrighted: bool | None = None
    restrictions: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Candidate:
    id: str
    title: str
    source_page_url: str
    image_url: str
    thumbnail_url: str | None
    mime: str
    width: int
    height: int
    sha1: str | None
    description: str
    categories: list[str]
    license: LicenseAssessment
    search_provenance: list[str]
    first_seen_order: int
    heuristic_score: float = 0.0
    heuristic_notes: list[str] = field(default_factory=list)
    approved: bool = False
    filter_reasons: list[str] = field(default_factory=list)
    provider: str = "wikimedia_commons"
    provider_item_id: str = ""
    inspection_url: str | None = None
    allow_artwork: bool = False
    request_headers: dict[str, str] = field(default_factory=dict)

    @property
    def aspect_ratio(self) -> float:
        return round(self.width / self.height, 4) if self.height else 0.0

    def to_dict(self, *, include_assessment: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "source_page_url": self.source_page_url,
            "image_url": self.image_url,
            "thumbnail_url": self.thumbnail_url,
            "mime": self.mime,
            "width": self.width,
            "height": self.height,
            "aspect_ratio": self.aspect_ratio,
            "sha1": self.sha1,
            "description": self.description,
            "categories": self.categories,
            "license": self.license.to_dict(),
            "search_provenance": self.search_provenance,
            "first_seen_order": self.first_seen_order,
            "heuristic_score": self.heuristic_score,
            "heuristic_notes": self.heuristic_notes,
            "provider": self.provider,
            "provider_item_id": self.provider_item_id,
            "inspection_url": self.inspection_url,
            "allow_artwork": self.allow_artwork,
            "request_headers": self.request_headers,
        }
        if include_assessment:
            data["approved"] = self.approved
            data["filter_reasons"] = self.filter_reasons
        return data

    def for_llm(self, max_description: int = 650, max_categories: int = 18) -> dict[str, Any]:
        description = self.description
        if len(description) > max_description:
            description = description[: max_description - 3].rstrip() + "..."
        payload = {
            "id": self.id,
            "title": self.title,
            "source_page_url": self.source_page_url,
            "license": {
                "id": self.license.license_id,
                "name": self.license.license_name,
                "url": self.license.license_url,
                "attribution_required": self.license.attribution_required,
                "artist": self.license.artist,
            },
            "width": self.width,
            "height": self.height,
            "aspect_ratio": self.aspect_ratio,
            "mime": self.mime,
            "description": description,
            "categories": self.categories[:max_categories],
            "metadata_heuristic_score": self.heuristic_score,
            "provider": self.provider,
        }
        return payload
