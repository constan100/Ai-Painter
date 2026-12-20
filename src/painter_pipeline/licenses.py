from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from .models import LicenseAssessment
from .util import parse_bool


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"br", "p", "div", "li"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"p", "div", "li"}:
            self.parts.append(" ")


def plain_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    extractor = _TextExtractor()
    try:
        extractor.feed(text)
        text = "".join(extractor.parts)
    except Exception:
        pass
    return re.sub(r"\s+", " ", text).strip()


def _meta(extmetadata: dict, key: str) -> str:
    item = extmetadata.get(key)
    if isinstance(item, dict):
        return plain_text(item.get("value", ""))
    return plain_text(item)


def _short_reason(text: str) -> str:
    return " ".join(text.split())


def assess_license(
    extmetadata: dict,
    *,
    title: str,
    source_page_url: str,
    allow_sharealike: bool = False,
) -> LicenseAssessment:
    """Conservatively accept only explicit CC0, public-domain, and CC-BY metadata."""
    license_id_raw = _meta(extmetadata, "License")
    license_name = _meta(extmetadata, "LicenseShortName")
    license_url = _meta(extmetadata, "LicenseUrl")
    artist = _meta(extmetadata, "Artist")
    credit = _meta(extmetadata, "Credit")
    usage_terms = _meta(extmetadata, "UsageTerms")
    restrictions = _meta(extmetadata, "Restrictions")
    copyrighted = parse_bool(_meta(extmetadata, "Copyrighted"))
    attr_required_meta = parse_bool(_meta(extmetadata, "AttributionRequired"))

    license_id = license_id_raw.strip().lower() or None
    id_norm = license_id or ""
    short_norm = " ".join(license_name.lower().split())
    url_l = license_url.strip().lower()
    named = artist or credit or "Unknown creator"
    attribution_line = f"{named} - {title} - {license_name or license_id_raw or 'license unknown'} - {source_page_url}"

    def result(allowed: bool, reason: str, *, attribution_required: bool = False) -> LicenseAssessment:
        return LicenseAssessment(
            allowed=allowed,
            reason=_short_reason(reason),
            license_id=license_id,
            license_name=license_name or None,
            license_url=license_url or None,
            attribution_required=attribution_required,
            artist=artist,
            credit=credit,
            attribution_line=attribution_line,
            usage_terms=usage_terms,
            copyrighted=copyrighted,
            restrictions=restrictions,
        )

    if not id_norm and not short_norm:
        return result(False, "rejected: missing license identifier and name")

    if restrictions:
        return result(False, f"rejected: source metadata lists restrictions: {restrictions}")

    if re.search(r"(^|[-_ ])(nc|nd)([-_ ]|$)", id_norm) or re.search(r"\b(noncommercial|no derivative|no derivatives|non-commercial|noncommercial|nd|nc)\b", short_norm):
        return result(False, f"rejected: noncommercial or no-derivatives license ({license_name or license_id_raw})")

    def valid_cc_url(fragment: str) -> bool:
        parsed = urlparse(url_l)
        if parsed.scheme not in {"http", "https"} or parsed.netloc != "creativecommons.org":
            return False
        if fragment == "publicdomain/zero":
            return parsed.path.startswith("/publicdomain/zero/")
        return parsed.path.startswith(f"/licenses/{fragment}/")

    # CC0 public-domain dedication.
    if id_norm.startswith("cc0"):
        if url_l and not valid_cc_url("publicdomain/zero"):
            return result(False, f"rejected: CC0 name but unrecognized license URL ({license_url})")
        return result(True, "allowed: CC0 public-domain dedication", attribution_required=bool(attr_required_meta))

    # Wikimedia public-domain tags carry ids such as pd, pd-old-100, pd-usgov.
    pd_id = id_norm == "pd" or id_norm.startswith(("pd-", "pd_"))
    pd_name = short_norm == "public domain" or short_norm.startswith("public domain ")
    if pd_id:
        if not pd_name:
            return result(False, f"rejected: public-domain license id without a matching short name ({license_name or 'missing'})")
        if copyrighted is not False:
            return result(False, "rejected: public-domain tag lacks Copyrighted=false evidence")
        if (pd_id and id_norm.startswith(("pd-", "pd_"))) and any(
            token in id_norm for token in ("claim", "disputed", "self", "doubt")
        ):
            return result(False, f"rejected: ambiguous public-domain tag ({license_id_raw})")
        return result(True, "allowed: public-domain status confirmed by source metadata", attribution_required=bool(attr_required_meta))

    # CC BY, optionally CC BY-SA only when explicitly enabled.
    sharealike = bool(re.match(r"^cc-by-sa-[0-9]", id_norm)) or "cc by-sa" in short_norm
    cc_by_plain = bool(re.match(r"^cc-by-[0-9]", id_norm))
    if sharealike and re.match(r"^cc-by-sa-[0-9]", id_norm):
        if not allow_sharealike:
            return result(False, f"rejected: share-alike license disabled by policy ({license_name or license_id_raw})")
        if not valid_cc_url("by-sa"):
            return result(False, f"rejected: CC BY-SA name but unrecognized or missing license URL ({license_url or 'none'})")
        if not (artist or credit):
            return result(False, "rejected: CC BY-SA attribution information is missing")
        return result(True, "allowed: CC BY-SA (share-alike explicitly enabled)", attribution_required=True)
    if cc_by_plain:
        # Reject mixed variants even if their id is unusual.
        if "-sa" in id_norm or "-nc" in id_norm or "-nd" in id_norm or re.search(r"\b(sa|nc|nd)\b", short_norm):
            return result(False, f"rejected: unsupported CC variant ({license_name or license_id_raw})")
        if not valid_cc_url("by"):
            return result(False, f"rejected: CC BY name but unrecognized or missing license URL ({license_url or 'none'})")
        if not (artist or credit):
            return result(False, "rejected: CC BY attribution information is missing")
        return result(True, "allowed: CC BY requires attribution", attribution_required=True)

    return result(False, f"rejected: license is outside the allowlist or not machine-verifiable ({license_name or license_id_raw or 'unknown'})")
