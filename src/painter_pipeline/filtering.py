from __future__ import annotations

import re
from typing import Iterable

from .config import Settings
from .models import Candidate


ALLOWED_MIME_TYPES = {"image/jpeg", "image/png"}

# These tags describe non-photographic or text-heavy material that is a poor fit
# for this physical oil-painting path. Matching is on title + Commons categories.
NON_PAINTING_TERMS = (
    "logo",
    "logos",
    "map",
    "maps",
    "diagram",
    "diagrams",
    "chart",
    "charts",
    "graph",
    "graphs",
    "screenshot",
    "screenshots",
    "poster",
    "posters",
    "banner",
    "banners",
    "flyer",
    "flyers",
    "document",
    "documents",
    "scan",
    "scans",
    "newspaper",
    "newspapers",
    "manuscript",
    "manuscripts",
    "coin",
    "coins",
    "banknote",
    "banknotes",
    "stamp",
    "stamps",
    "coat of arms",
    "flag",
    "flags",
    "icon",
    "icons",
    "emoji",
    "drawing",
    "drawings",
    "illustration",
    "illustrations",
    "engraving",
    "engravings",
    "etching",
    "etchings",
    "lithograph",
    "lithographs",
    "painting",
    "paintings",
    "watercolor",
    "watercolour",
    "woodcut",
    "woodcuts",
    "cartoon",
    "cartoons",
    "comics",
    "sketch",
    "sketches",
    "blueprint",
    "blueprints",
    "collage",
    "collages",
    "lettering",
    "typography",
    "text",
    "calligraphy",
)
_NON_PAINTING_RE = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in NON_PAINTING_TERMS) + r")\b", re.I)
ARTWORK_REFERENCE_TERMS = frozenset(
    {
        "drawing",
        "drawings",
        "illustration",
        "illustrations",
        "engraving",
        "engravings",
        "etching",
        "etchings",
        "lithograph",
        "lithographs",
        "painting",
        "paintings",
        "watercolor",
        "watercolour",
        "woodcut",
        "woodcuts",
        "cartoon",
        "cartoons",
        "comics",
        "sketch",
        "sketches",
        "collage",
        "collages",
        "calligraphy",
    }
)
_WATERMARK_RE = re.compile(r"\bwatermark(?:ed|s)?\b", re.I)
_SOFT_NEGATIVE_RE = re.compile(
    r"\b(blurry|out of focus|underexposed|overexposed|noisy|low quality|motion blur|washed out|degraded|bad quality)\b",
    re.I,
)

_QUALITY_BONUSES: tuple[tuple[re.Pattern[str], float, str], ...] = (
    (re.compile(r"\bfeatured pictures?\b", re.I), 0.8, "Commons featured-picture category"),
    (re.compile(r"\bquality images?\b", re.I), 0.6, "Commons quality-image category"),
    (re.compile(r"\bvalued images?\b", re.I), 0.5, "Commons valued-image category"),
    (re.compile(r"\bpicture of the day\b", re.I), 0.3, "Commons picture-of-the-day category"),
    (re.compile(r"\bflickr images reviewed\b", re.I), 0.1, "Flickr license reviewed on Commons"),
)


def _matches(patterns: Iterable[str], blob: str) -> list[str]:
    return [
        term
        for term in patterns
        if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", blob, flags=re.IGNORECASE)
    ]


def evaluate_suitability(
    candidate: Candidate, settings: Settings, *, enforce_license: bool = True
) -> Candidate:
    reasons: list[str] = []
    flags: list[str] = []
    if enforce_license and not candidate.license.allowed:
        reasons.append(f"license: {candidate.license.reason}")

    mime = (candidate.mime or "").lower()
    if mime not in ALLOWED_MIME_TYPES:
        reasons.append(f"unsupported MIME type: {mime or 'missing'}")

    short_edge = min(candidate.width, candidate.height)
    if short_edge < settings.min_short_edge:
        reasons.append(f"short edge {short_edge}px is below {settings.min_short_edge}px")
    pixels = candidate.width * candidate.height
    if pixels < settings.min_pixels:
        reasons.append(f"image has {pixels:,} pixels; minimum is {settings.min_pixels:,}")
    aspect = candidate.aspect_ratio
    if aspect < settings.min_aspect or aspect > settings.max_aspect:
        reasons.append(f"aspect ratio {aspect:.3f} is outside {settings.min_aspect:.2f}..{settings.max_aspect:.2f}")

    title_and_categories = " ".join([candidate.title, *candidate.categories])
    bad_matches = sorted(set(m.lower() for m in _matches(NON_PAINTING_TERMS, title_and_categories)))
    if candidate.allow_artwork:
        bad_matches = [term for term in bad_matches if term not in ARTWORK_REFERENCE_TERMS]
    if bad_matches:
        reasons.append("non-photographic or text-heavy tag: " + ", ".join(bad_matches))
    watermark_matches = sorted(set(m.lower() for m in _WATERMARK_RE.findall(title_and_categories + " " + candidate.description)))
    if watermark_matches:
        reasons.append("metadata mentions a watermark")

    score = 0.0
    notes: list[str] = []
    if short_edge:
        score += 0.6 * min(1.0, short_edge / 1200.0)
        score += 0.4 * min(1.0, max(candidate.width, candidate.height) / 1800.0)
        notes.append(f"resolution {candidate.width}x{candidate.height}")
    score += 0.4 * min(1.0, len(candidate.description) / 500.0)
    score += 0.3 * min(1.0, len(candidate.categories) / 8.0)
    if len(candidate.categories) >= 3:
        notes.append(f"{len(candidate.categories)} Commons categories")
    if 0.75 <= aspect <= 1.5:
        score += 0.2
        notes.append("painting-friendly aspect ratio")
    for pattern, bonus, note in _QUALITY_BONUSES:
        if pattern.search(title_and_categories):
            score += bonus
            notes.append(note)
    soft_hits = sorted(set(hit.lower() for hit in _SOFT_NEGATIVE_RE.findall(title_and_categories + " " + candidate.description)))
    if soft_hits:
        score -= 0.4 * len(soft_hits)
        notes.append("quality-warning terms: " + ", ".join(soft_hits))

    candidate.approved = not reasons
    candidate.filter_reasons = reasons
    candidate.heuristic_score = round(score, 4)
    candidate.heuristic_notes = notes
    return candidate


def filter_candidates(
    candidates: list[Candidate],
    settings: Settings,
    *,
    enforce_license: bool = True,
) -> tuple[list[Candidate], list[Candidate]]:
    assessed = [
        evaluate_suitability(candidate, settings, enforce_license=enforce_license)
        for candidate in candidates
    ]
    approved = [candidate for candidate in assessed if candidate.approved]
    rejected = [candidate for candidate in assessed if not candidate.approved]
    approved.sort(key=lambda c: (-c.heuristic_score, c.first_seen_order))
    rejected.sort(key=lambda c: c.first_seen_order)
    return approved, rejected
