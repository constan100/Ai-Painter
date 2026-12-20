import json

import pytest

from painter_pipeline.llm import extract_json_object
from painter_pipeline.search import (
    classify_commons_url,
    parse_search_text,
    records_from_mcp_result,
)


SAMPLE_TEXT = """Title: Category:Lighthouses at sunset - Wikimedia Commons
Description: A category of photographs.
URL: https://commons.wikimedia.org/wiki/Category:Lighthouses_at_sunset
Relevance Score: 1.000
Engines: duckduckgo
Category: general

Title: File:Sunset Light on Lighthouse.jpg - Wikimedia Commons
Description: CC-BY-2.0 photograph of a lighthouse.
URL: https://commons.wikimedia.org/wiki/File:Sunset_Light_on_Lighthouse.jpg
Relevance Score: 0.500
Engines: duckduckgo
Category: general
"""


def test_parse_search_text():
    records = parse_search_text(SAMPLE_TEXT)
    assert len(records) == 2
    assert records[0]["url"].endswith("Category:Lighthouses_at_sunset")
    assert records[1]["title"].startswith("File:Sunset Light")
    assert records[1]["relevance_score"] == 0.5


def test_records_from_structured_content():
    result = {
        "structuredContent": {"results": [{"title": "A", "url": "https://commons.wikimedia.org/wiki/File:A.jpg", "score": 0.9}]},
        "content": [{"type": "text", "text": "ignored in favor of structured results"}],
    }
    records, _text = records_from_mcp_result(result)
    assert len(records) == 1
    assert records[0]["relevance_score"] == 0.9
    assert records[0]["url"].endswith("File:A.jpg")


def test_classify_commons_urls():
    assert classify_commons_url("https://commons.wikimedia.org/wiki/File:Sunset_Light.jpg") == (
        "file",
        "File:Sunset Light.jpg",
    )
    assert classify_commons_url("https://commons.wikimedia.org/wiki/Category:Lighthouses_at_sunset")[0] == "category"
    assert classify_commons_url("https://upload.wikimedia.org/wikipedia/commons/a/ab/Test.jpg") is None
    assert classify_commons_url("https://example.com/wiki/File:Test.jpg") is None
    assert classify_commons_url("https://commons.wikimedia.org/w/index.php?title=File%3ATest.jpg") == ("file", "File:Test.jpg")


def test_extract_json_object_accepts_fence_and_preamble():
    assert extract_json_object('```json\n{"chosen_id":"c001"}\n```') == {"chosen_id": "c001"}
    assert extract_json_object('Here is the choice: {"a": 1} trailing') == {"a": 1}
    with pytest.raises(Exception):
        extract_json_object("no json here")


def test_extract_json_object_repairs_observed_double_quote_key_typo():
    broken = '{"chosen_id":"c001","reason":"clear subject",""scores":{"clarity":5}}'
    value = extract_json_object(broken)
    assert value["chosen_id"] == "c001"
    assert value["scores"] == {"clarity": 5}
    assert value["_json_repair_notes"]
