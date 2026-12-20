from painter_pipeline.licenses import assess_license, plain_text


def meta(**fields):
    return {key: {"value": value} for key, value in fields.items()}


def cc_by_meta(**overrides):
    values = {
        "License": "cc-by-2.0",
        "LicenseShortName": "CC BY 2.0",
        "LicenseUrl": "https://creativecommons.org/licenses/by/2.0/",
        "AttributionRequired": "true",
        "Copyrighted": "True",
        "Artist": '<a href="https://example.test">Jerry Kirkhart</a>',
        "Credit": "Flickr",
        "Restrictions": "",
    }
    values.update(overrides)
    return meta(**values)


def assess(data, **kwargs):
    return assess_license(
        data,
        title="File:Test.jpg",
        source_page_url="https://commons.wikimedia.org/wiki/File:Test.jpg",
        **kwargs,
    )


def test_cc_by_is_allowed_and_attribution_is_clean():
    result = assess(cc_by_meta())
    assert result.allowed
    assert result.license_id == "cc-by-2.0"
    assert result.attribution_required is True
    assert "Jerry Kirkhart" in result.attribution_line
    assert "<a" not in result.attribution_line
    assert plain_text("<b>A &amp; B</b>") == "A & B"


def test_cc0_and_public_domain_are_allowed():
    cc0 = assess(meta(License="cc0", LicenseShortName="CC0", LicenseUrl="https://creativecommons.org/publicdomain/zero/1.0/", Copyrighted="False", Artist="A"))
    assert cc0.allowed
    assert cc0.attribution_required is False
    pd = assess(meta(License="pd-old-100", LicenseShortName="Public domain", LicenseUrl="", Copyrighted="False", Artist="Old master"))
    assert pd.allowed
    assert "public-domain" in pd.reason


def test_public_domain_requires_false_copyright_or_recognized_id():
    assert not assess(meta(License="pd-old-100", LicenseShortName="Public domain", LicenseUrl="", Copyrighted="True", Artist="A")).allowed
    assert not assess(meta(License="unknown", LicenseShortName="Public domain", LicenseUrl="", Copyrighted="False", Artist="A")).allowed


def test_sharealike_is_rejected_by_default_and_can_be_enabled():
    data = cc_by_meta(License="cc-by-sa-4.0", LicenseShortName="CC BY-SA 4.0", LicenseUrl="https://creativecommons.org/licenses/by-sa/4.0/")
    rejected = assess(data)
    assert not rejected.allowed
    assert "share-alike" in rejected.reason
    allowed = assess(data, allow_sharealike=True)
    assert allowed.allowed
    assert allowed.attribution_required is True


def test_noncommercial_and_noderivatives_are_rejected_even_with_sharealike_enabled():
    for license_id, name, url in [
        ("cc-by-nc-4.0", "CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
        ("cc-by-nd-4.0", "CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0/"),
        ("cc-by-nc-sa-4.0", "CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
    ]:
        result = assess(cc_by_meta(License=license_id, LicenseShortName=name, LicenseUrl=url), allow_sharealike=True)
        assert not result.allowed


def test_unknown_or_restricted_or_incomplete_licenses_are_rejected():
    assert not assess(cc_by_meta(License="gfdl", LicenseShortName="GFDL", LicenseUrl="https://www.gnu.org/licenses/fdl.html")).allowed
    assert not assess(cc_by_meta(Restrictions="Trademarked")).allowed
    assert not assess(cc_by_meta(Artist="", Credit="")).allowed
    assert not assess(meta(LicenseShortName="CC BY 4.0", LicenseUrl="https://creativecommons.org/licenses/by/4.0/", Artist="A")).allowed
    assert not assess(cc_by_meta(LicenseUrl="https://example.test/by/4.0/")).allowed
    assert not assess(meta()).allowed

