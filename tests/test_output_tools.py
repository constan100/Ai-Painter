import json
import zipfile

from PIL import Image

from painter_pipeline.output_tools import (
    build_contact_sheet,
    build_output_bundle,
    write_inspiration_board_html,
)


def test_contact_sheet_board_html_and_zip_bundle(tmp_path):
    run_dir = tmp_path / "run"
    concept_dir = run_dir / "concepts" / "concept_1"
    concept_dir.mkdir(parents=True)
    (run_dir / "sources" / "met" / "thumbs").mkdir(parents=True)
    Image.new("RGB", (320, 240), (140, 100, 70)).save(concept_dir / "final.png")
    (concept_dir / "download").mkdir()
    Image.new("RGB", (320, 240), (60, 100, 140)).save(concept_dir / "download" / "reference.png")
    (concept_dir / "brief.json").write_text("{}", encoding="utf-8")
    Image.new("RGB", (160, 120), (120, 120, 120)).save(
        run_dir / "sources" / "met" / "thumbs" / "met-c001.jpg"
    )
    entries = [
        {
            "provider": "Concept 1",
            "title": "Harbor in Blue",
            "final_png": str(concept_dir / "final.png"),
            "seed": 42,
            "width": 320,
            "height": 240,
        }
    ]
    sheet = build_contact_sheet(entries, run_dir / "contact-sheet.jpg", subject="harbor", style="moody")
    assert sheet and sheet.is_file()
    with Image.open(sheet) as image:
        assert image.format == "JPEG" and image.width > 320 and image.height > 240
    board = {
        "subject": "harbor",
        "style": "moody",
        "references": [
            {
                "board_id": "ref_01",
                "provider": "met",
                "provider_label": "The Met",
                "title": "Source idea",
                "source_page_url": "https://example.test/source",
                "thumbnail": "sources/met/thumbs/met-c001.jpg",
            }
        ],
        "concepts": [
            {
                "concept_id": "concept_1",
                "title": "Harbor in Blue",
                "reference_board_ids": ["ref_01"],
            }
        ],
    }
    board_path = write_inspiration_board_html(run_dir, board, run_dir / "inspiration_board.html")
    board_html = board_path.read_text(encoding="utf-8")
    assert "Shared inspiration board" in board_html
    assert "Source idea" in board_html and "Harbor in Blue" in board_html
    result = {
        "subject": "harbor",
        "style": "moody",
        "concepts": [
            {
                "concept_id": "concept_1",
                "status": "completed",
                "source_dir": str(concept_dir),
                "brief": {"title": "Harbor in Blue"},
            }
        ],
        "paintings": [entries[0]],
    }
    (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (run_dir / "run.log").write_text("log\n", encoding="utf-8")
    (run_dir / "inspiration_board.json").write_text("{}", encoding="utf-8")
    (run_dir / "inspiration_board.html").write_text(board_html, encoding="utf-8")
    bundle = build_output_bundle(run_dir, result, run_dir / "paintings.zip", contact_sheet=sheet)
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        assert "README.txt" in names
        assert "contact-sheet.jpg" in names
        assert "concepts/concept_1/final.png" in names
        assert "concepts/concept_1/download/reference.png" in names
        assert "concepts/concept_1/brief.json" in names
        assert "result.json" in names
