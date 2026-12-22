from PIL import Image, ImageDraw

from painter_pipeline.assets import (
    asset_prompt,
    atlas_json,
    cut_out,
    fit_to_box,
    pack_atlases,
    parse_objects,
    pick_best,
)


def _object(size=200, margin=40, touch=False):
    image = Image.new("RGB", (size, size), "white")
    draw = ImageDraw.Draw(image)
    box = (0, margin, size - 1, size - margin) if touch else (margin, margin, size - margin, size - margin)
    draw.ellipse(box, fill=(210, 60, 50), outline=(70, 30, 20), width=4)
    cx = size // 2
    draw.ellipse((cx - 12, cx - 12, cx + 12, cx + 12), fill="white")  # a white part inside the outline
    return image


def test_parse_objects_sizes_comments_and_duplicates():
    found = parse_objects(["toaster", "  ", "# note", "red kettle @128", "toaster"], 256)
    assert [(r.name, r.size) for r in found] == [("toaster", 256), ("red kettle", 128), ("toaster 2", 256)]
    assert [r.slug for r in found] == ["toaster", "red-kettle", "toaster-2"]


def test_prompt_names_the_object_and_the_style():
    prompt = asset_prompt("pumpkin")
    assert prompt.startswith("cartoon game item, ")
    assert "only one pumpkin alone" in prompt and "plain flat pure white background" in prompt


def test_cut_out_clears_background_but_keeps_white_inside_the_outline():
    out = cut_out(_object())
    assert out.getpixel((3, 3))[3] == 0
    assert out.getpixel((100, 100))[3] > 200  # white spot inside the outlined object stays opaque
    assert out.getpixel((60, 100))[3] > 200


def test_pick_best_prefers_the_complete_object():
    whole = cut_out(_object())
    cropped = cut_out(_object(touch=True))
    assert pick_best([cropped, whole]) == 1


def test_fit_to_box_crops_and_keeps_aspect():
    item = fit_to_box(cut_out(_object()), 64)
    assert max(item.size) <= 64 and item.getchannel("A").getbbox() is not None
    assert item.getpixel((0, 0))[3] == 0


def test_atlas_pages_do_not_overlap_and_index_matches():
    items = [(f"i{n}", Image.new("RGBA", (60 + n, 50 + n), (n * 10, 0, 0, 255))) for n in range(12)]
    pages = pack_atlases(items, max_side=128)
    assert len(pages) >= 2
    seen = set()
    for sheet, frames in pages:
        assert sheet.width <= 128 and sheet.height <= 128
        boxes = list(frames.values())
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                assert a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]
        seen.update(frames)
        data = atlas_json("atlas.png", sheet, frames)
        assert data["meta"]["size"] == {"w": sheet.width, "h": sheet.height}
    assert seen == {name for name, _ in items}


def test_pick_best_rejects_a_sheet_of_many_objects():
    single = cut_out(_object())
    sheet = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(sheet)
    for row in range(4):
        for col in range(4):
            draw.ellipse((10 + col * 48, 10 + row * 48, 40 + col * 48, 40 + row * 48), fill=(60, 90, 200), outline=(20, 20, 60), width=3)
    assert pick_best([cut_out(sheet), single]) == 1
