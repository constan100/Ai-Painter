from painter_pipeline.styles import compose_image_prompt, medium_hint


def test_known_styles_get_concrete_medium_words():
    assert "watercolour" in medium_hint("watercolour wash")
    assert "oil brushstrokes" in medium_hint("expressive painterly oil study")
    assert "film grain" in medium_hint("film noir")
    assert medium_hint("my own weird style") == ""


def test_non_oil_styles_do_not_ask_for_oil_texture():
    for style in ("watercolour wash", "minimalist", "film noir", "soft pastel"):
        assert "impasto" not in medium_hint(style)


def test_style_goes_first_and_trailing_line_is_kept():
    prompt = compose_image_prompt("A fox on a bridge.", "watercolour wash")
    assert prompt.startswith("watercolour wash, transparent watercolour")
    assert "A fox on a bridge." in prompt
    assert prompt.endswith("Artistic style: watercolour wash.")


def test_custom_style_still_leads_the_prompt():
    assert compose_image_prompt("A fox.", "neon ukiyo-e").startswith("neon ukiyo-e. A fox.")
