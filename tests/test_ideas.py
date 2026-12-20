import io

import pytest

from painter_pipeline.ideas import (
    IdeaSelectionCancelled,
    IdeaValidationError,
    build_idea_prompts,
    format_ideas_for_console,
    prompt_for_idea,
    validate_ideas,
)


def idea_payload(count=2):
    return {
        "ideas": [
            {
                "title": f"Test painting idea {index}",
                "description": f"A clear photographable scene with a strong focal subject, number {index}.",
                "why_paintable": "Simple shapes, strong contrast, and a clear direction of light.",
                "difficulty": index,
                "search_query": f"red boat quiet harbor number {index}",
            }
            for index in range(1, count + 1)
        ]
    }


def test_validate_ideas_numbers_and_returns_required_fields():
    ideas = validate_ideas(idea_payload(2), 2)
    assert [idea["number"] for idea in ideas] == [1, 2]
    assert ideas[1]["title"] == "Test painting idea 2"
    assert ideas[1]["difficulty"] == 2
    assert ideas[1]["search_query"].startswith("red boat")


def test_validate_ideas_rejects_bad_count_operator_duplicate_and_difficulty():
    with pytest.raises(IdeaValidationError, match="only 1"):
        validate_ideas(idea_payload(1), 2)
    payload = idea_payload()
    payload["ideas"][0]["search_query"] = "site:example.com lighthouse"
    with pytest.raises(IdeaValidationError, match="forbidden search operator"):
        validate_ideas(payload, 2)
    payload = idea_payload()
    payload["ideas"][1]["search_query"] = payload["ideas"][0]["search_query"]
    with pytest.raises(IdeaValidationError, match="repeats an earlier search_query"):
        validate_ideas(payload, 2)
    payload = idea_payload()
    payload["ideas"][0]["difficulty"] = 6
    with pytest.raises(IdeaValidationError, match="from 1 to 5"):
        validate_ideas(payload, 2)


def test_ideas_prompt_and_console_display_include_numbered_fields():
    system, user = build_idea_prompts(5)
    assert "exactly the requested number" in system
    assert "search_query" in system
    assert "exactly 5" in user
    text = format_ideas_for_console(validate_ideas(idea_payload(2), 2))
    assert " 1. Test painting idea 1" in text
    assert " 2. Test painting idea 2" in text
    assert "Search query:" in text


def test_prompt_for_idea_reprompts_until_a_valid_number():
    ideas = validate_ideas(idea_payload(3), 3)
    answers = iter(["nonsense", "0", "99", "2"])
    output = io.StringIO()
    chosen = prompt_for_idea(ideas, input_func=lambda: next(answers), output=output)
    assert chosen["number"] == 2
    assert output.getvalue().count("Please enter a whole number") == 3


def test_prompt_for_idea_can_be_cancelled():
    ideas = validate_ideas(idea_payload(1), 1)

    def raise_eof():
        raise EOFError

    with pytest.raises(IdeaSelectionCancelled):
        prompt_for_idea(ideas, input_func=raise_eof, output=io.StringIO())

