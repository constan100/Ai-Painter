# Painter Loop — implementation and verification report

## Result

The local pipeline now has an interactive default: the text model proposes five
numbered photo ideas, one number is typed, and search -> license filter -> local
VLM choice -> high-resolution watermark gate -> download -> live stroke-preview
painting -> final PNG export runs automatically. The default output is 1600 px.
The current verified run is copied to
[runs/hd-live-sample](../runs/hd-live-sample).

The previous [interactive sample](../runs/interactive-sample) and original
[theme-mode sample](../runs/sample) remain as history. Sample directories are
byte-for-byte copies of their completed runs; their `result.json` files retain the
original absolute artifact paths while links here use the preserved copies.

## Hydrogen Brush findings

**Checkout:** `COVID-19godie/hydrogen-brush-public`, commit
`df505643b4f69a1bb475aa829e673706a04aea34`.

**Documented upstream painting CLI (baseline, still unchanged and runnable):**

```text
python -m examples.oil_from_blank <reference> <new-output-directory> [--push 0.28] [--elasticity 0.75] [--regions <regions.json>]
```

- `reference`: path to a Pillow-readable image; Hydrogen Brush converts it to RGB
  and thumbnails it to fit within 900 x 900.
- `out`: mandatory fresh output directory (`mkdir(exist_ok=False)`).
- `--push`: float, default `0.0`; the README example uses `0.28`.
- `--elasticity`: float, default `0.0`; the README example uses `0.75`.
- `--regions`: optional FastSAM/vision extra; not needed for the basic loop.
- Outputs: `oil.png`, `flat.png`, `reverse.png`, `pass_*.png`, `stats.json`, and
  layered `oil.ora`.
- A basic run uses **no model weights or API key**.

There is also an agent-facing `brush_cli.py` and a reviewed-region command:

```text
python -m examples.oil_techniques <reference> <reviewed-run> <new-output> [--region <name> --goal balanced|contours|texture]
```

**Art-director configuration:** none exists in the current public checkout. The
README/paper describe a JSON Art Director experiment, but the shipped Python code
has no LLM client, model endpoint, API-key variable, or art-director CLI option.
`oil_from_blank` is deterministic. The local LLM is therefore used by the added
orchestrator for **photo-idea generation and image selection**, and the unmodified
deterministic executor does the painting.

**Windows dependency note:** upstream targets macOS. `engine/mypaint_bridge.py`
hard-codes `/opt/homebrew/.../libmypaint.dylib` and `engine/_mypaint_bridge.so`;
`engine/ink_brush.py` loads `engine/_ink_brush.so`. The orchestrator runs the
checkout in a local Docker image with Debian's `libmypaint-dev` 1.6.0 and
`mypaint-brushes` 2.0.2, compatibility symlinks for the Homebrew paths, and `.so`
files compiled from the untouched upstream `_mypaint_bridge.c` and `_ink_brush.cpp`.
No tracked Hydrogen Brush file was changed (`git status` is clean).

## Search and fetch MCP

- **Search MCP:** `ihor-sokoliuk/mcp-searxng` 2.14.0 over stdio, launched locally
  from `.tools/mcp-searxng/node_modules/mcp-searxng/dist/cli.js` (Bionic's saved
  entry uses the equivalent `npx -y mcp-searxng`).
- **Search tool used:** `searxng_web_search`.
- **Search backend:** existing SearXNG at `http://localhost:8080`.
- **Fetch MCP:** Bionic's Fetch entry is `uvx mcp-server-fetch`; probed server
  `mcp-fetch` 2026.12.18, tool `fetch`. The pipeline uses this for source-page
  evidence. `mcp-searxng`'s `web_url_read` remains a fallback.
- **Bionic endpoint:** `http://localhost:1235/v1`, model
  `gemma4-12b-qat-uncensored-hauhaucs-balanced`. A direct chat-completion probe
  returned `tool_calls: []` with no attached tools, so the standalone orchestrator
  calls the MCP servers itself and uses `/v1` for inference.

## Selection method

- Idea generation is text-only. Reference selection in both samples used **VLM**
  (`selection_mode=vlm`).
- Model: `gemma4-12b-qat-uncensored-hauhaucs-balanced` at the local `/v1` endpoint.
- Six license-safe thumbnails were attached as data URLs for the sample run.
- The exact prompt is in
  [selection_system.txt](../src/painter_pipeline/prompts/selection_system.txt)
  and reproduced in [the README](../README.md) and
  [SELECTION_PROMPT.md](SELECTION_PROMPT.md).
- Text-only mode is available with `--mode text` or
  `PAINTER_SELECTION_MODE=text`; it sends metadata only.
- The returned JSON is validated against the supplied candidate ID, URL, license ID
  and name, score bounds, watermark flag, and attribution requirement. The model
  cannot expand the license allowlist.
- The exact idea prompt is in
  [idea_system.txt](../src/painter_pipeline/prompts/idea_system.txt) and
  [idea_user.txt](../src/painter_pipeline/prompts/idea_user.txt). It asks for five
  varied, concrete, photographable subjects with a plain visual `search_query`;
  the model does not generate images or claim that a license-safe photo exists.

## Sample end-to-end run

Run ID: `20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset`

Theme: `a lighthouse on a rocky coast at sunset`

MCP query used:

```text
site:commons.wikimedia.org "File:" lighthouse rocky coast sunset photograph
```

One query returned 10 Commons File pages. Seven passed the conservative license
and suitability filters; three were rejected as CC BY-SA when share-alike was
disabled. The VLM saw six thumbnails and selected on its first attempt:

| Item | Value |
|---|---|
| Candidate | `c003` |
| Title | `File:USCG Tillamook Rock Lighthouse.jpg` |
| Source page | https://commons.wikimedia.org/wiki/File:USCG_Tillamook_Rock_Lighthouse.jpg |
| Image | 2304 x 1728 JPEG, 1,007,116 bytes |
| License metadata | `pd` / `Public domain`; `Copyrighted=false`; attribution required: false |
| Artist / credit | `United States Coast Guard, photographer not specified` / U.S. Coast Guard |
| Scores | clarity 5, composition 5, contrast 4, painting feasibility 5 |
| Watermark/overlay risk | false |
| Source SHA-1 check | `66174f08dd7bf6a2b8ead3a80d54f39f5bd178af` — matched Commons |

Selection rationale (verbatim from the local model):

> This candidate is the quintessential 'lighthouse on a rocky coast' study. It
> features a clear, iconic silhouette of the Tillamook Rock Lighthouse perched on
> a dramatic rock formation. The contrast between the dark, textured rocks and
> the white, frothy waves provides excellent tonal variety, making it highly
> manageable and rewarding for an oil painting study.

The configured Fetch MCP read the source page successfully:
`mcp-fetch 2026.12.18`, tool `fetch`, 6,223 characters, with the expected license
name visible. The original image was downloaded, its SHA-1 matched Commons, and an
RGB lossless PNG reference was prepared. Hydrogen Brush then ran:

```text
python -m examples.oil_from_blank /workspace/runs/20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset/download/reference.png /workspace/runs/20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset/hydrogen --push 0.28 --elasticity 0.75
```

inside `painter-hydrogen-brush:local`. Exit code was 0. The run took 119 seconds
overall (18:16:56Z to 18:18:55Z); the paint process itself took 86.859 seconds.

### Verified sample artifacts

| Artifact | Result |
|---|---|
| [run.log](../runs/sample/run.log) | 50 structured events mirrored to the human log; contains `SELECTED` with URL, license and rationale, `FETCH_MCP_EVIDENCE`, `PAINT_OUTPUT_VERIFIED`, and `RUN_COMPLETED` |
| [result.json](../runs/sample/result.json) | `status: completed`; chosen image, license, rationale, filter counts, fetch evidence, paint details, hashes, artifact paths |
| [selection_prompt.txt](../runs/sample/selection_prompt.txt) | Exact VLM prompt; image bytes intentionally omitted |
| [selection_response_attempt1.json](../runs/sample/selection_response_attempt1.json) | Raw local-model response behind the validated choice |
| [download/reference.json](../runs/sample/download/reference.json) | Sidecar with source URL, license, attribution, rationale, preparation, and file hashes |
| [download/reference.png](../runs/sample/download/reference.png) | Lossless RGB PNG, 2304 x 1728, 5,630,346 bytes, SHA-256 `dc296633cff603d5140d21c16b958260ed31ed054daae55365e857e721793fcd` |
| [hydrogen/oil.png](../runs/sample/hydrogen/oil.png) | Painted PNG, 900 x 675, 811,597 bytes, SHA-256 `08744af51fa4b6fa6bd56ee0e6239c4cac2ff2b21dd6ed20ac3c3b704ad7794b` |
| [hydrogen/oil.ora](../runs/sample/hydrogen/oil.ora) | Layered OpenRaster output, 11,212,493 bytes |
| [hydrogen/stats.json](../runs/sample/hydrogen/stats.json) | 17 pass records; last record RGB MAE 9.3614, edge F1 0.8431 on the 0–255 RGB scale |
| [fetch_evidence.json](../runs/sample/fetch_evidence.json) | Configured Fetch MCP call record and returned page text |

The source download is also preserved as
[download/source.jpg](../runs/sample/download/source.jpg), SHA-256
`2ee9059843a6b3e2311a6ce040dd83a652ae31a19662f3536c402b4169abe9e1`.

## Current default-flow run — 1600 px, SSE viewer, stroke preview

Run ID: `20261220-211057-photo-ideas` (copied to
[runs/hd-live-sample](../runs/hd-live-sample)). The run started at 20:10:57Z and
finished at 20:18:12Z.

- **Idea generation:** the local text model returned five ideas in 22.2 seconds at
  temperature 0.8. A stdin harness saw the numbered prompt and typed `1`:
  *Stormy Lighthouse on a Jagged Cliff*. Its search query was
  `lone lighthouse stormy cliff ocean foam`.
- **Search and filtering:** the MCP query returned 10 Commons candidates. Three
  passed; seven were rejected (share-alike licenses disabled by policy and/or
  dimensions below the limits).
- **VLM selection:** the first attempt exhausted its 4,096-token reasoning budget
  and was rejected. The retry selected `c001`, `File:Loon Lighthouse Sunapee.jpg`,
  with scores clarity 5, composition 4, contrast 4, painting feasibility 5.
  License: **Public domain** (`pd`), artist **Josephbrophy**, attribution not
  required.

Model rationale:

> c001 is the best fit for the 'lone lighthouse' theme. It features a clear,
> white lighthouse as a distinct focal point with a strong silhouette. The rocky
> base and surrounding water provide excellent opportunities for exploring
> texture and tonal contrast in an oil study, while the composition remains
> uncluttered and manageable for a painter.

- **Watermark gate:** the selected image passed a dedicated 1280 px VLM inspection
  with the verdict `watermark_present=false` and evidence: "The image is a clean
  landscape shot of a lighthouse with no visible watermarks, signatures, or
  logos." During validation, a different candidate with a bright green cursive
  corner signature was missed at the 448 px selection thumbnail. The new 1280 px
  check flagged it. The unit test verifies that a flagged ID is removed from the
  next prompt and the VLM selects again from the remaining approved candidates.
- **Fetch and download:** Fetch MCP returned 6,006 characters. The original JPEG
  was 1,694,032 bytes; its SHA-1 matched Commons. The prepared RGB reference PNG
  was 1,734 × 1,966.
- **Live painting:** the localhost SSE server ran at `127.0.0.1:57675`; the test
  used `--no-browser` so it did not open one. The runner wrote 2,025 preview
  frames over 318.13 seconds: **6.37 fps average**, scaled to 635 × 720. Each
  frame carried a current stroke path when a stroke was active (three normalized
  points for planned strokes). At completion the client received the final PNG,
  `live.html` became a static completed-page snapshot, and `live.png` equaled
  `final.png`. The server closed after the final event.
- **Final export:** the instrumented runner exited 0 after 326.079 seconds and
  produced **1411 × 1600** RGB output. The canonical export is
  [final.png](../runs/hd-live-sample/final.png), 2,270,175 bytes, SHA-256
  `a3c1a3f7a9b2c4f85f00974402cc3f7786d14a84e72f441de253ade9a0a5b687`. The export
  copied the engine PNG (`method=copied_png`, `converted=false`) and recorded a
  32,319,497-byte `oil.ora` [project](../runs/hd-live-sample/hydrogen/oil.ora).
- **Artifacts:** [run.log](../runs/hd-live-sample/run.log) has 61 events;
  [result.json](../runs/hd-live-sample/result.json) is `completed`;
  [live.jpg](../runs/hd-live-sample/live.jpg) is the completed high-quality live
  image; [ideas.json](../runs/hd-live-sample/ideas.json) and
  [idea_selection.json](../runs/hd-live-sample/idea_selection.json) retain the
  generated/selected idea; the
  [watermark check](../runs/hd-live-sample/watermark_check_c001.json) and
  [inspection JPEG](../runs/hd-live-sample/watermark_checks/c001_inspection.jpg)
  are preserved. The [completed viewer screenshot](live-viewer-final.png) shows
  the final page. The instrumented runner is in
  [oil_live_runner.py](../src/painter_pipeline/oil_live_runner.py); it follows the
  same six-stage algorithm as upstream `examples/oil_from_blank.py`, which remains
  untouched and runnable.

## Earlier interactive run (historical viewer)

The previous interactive verification used the earlier 900 px stage-snapshot
viewer. It is retained for history; the current default uses the SSE/stroke
preview and 1600 px described above.

Run ID: `20261220-201245-photo-ideas` (copied to
[runs/interactive-sample](../runs/interactive-sample)).

- **Idea generation:** the local text model returned five distinct ideas in 25.7
  seconds at temperature 0.8. The complete set is in
  [ideas.json](../runs/interactive-sample/ideas.json). A real stdin harness saw the
  numbered prompt and typed `1`: *Weathered Rowboat on Still Water* (difficulty 2).
  The idea and its search query are recorded in
  [idea_selection.json](../runs/interactive-sample/idea_selection.json).
- **Automatic search and filtering:** the idea's query became
  `site:commons.wikimedia.org "File:" rustic wooden rowboat misty lake sunrise photograph`.
  It returned 10 Commons file candidates. Three passed; seven were rejected,
  primarily for CC BY-SA licenses with share-alike disabled.
- **VLM selection:** the local VLM inspected three license-safe thumbnails. Its
  first attempt spent the full 4,096-token budget on hidden reasoning and returned
  no final content. The bounded retry with twice the budget selected `c007`:
  `File:Mystic sunrise at Lake Šobec.jpg`, source
  https://commons.wikimedia.org/wiki/File:Mystic_sunrise_at_Lake_%C5%A0obec.jpg.
  License: **CC BY 4.0**, artist **Dreamy Pixel**, attribution required. Scores
  were clarity 4, composition 4, contrast 4, painting feasibility 4.

Model rationale:

> c007 perfectly captures the 'misty' and 'sunrise' aspects of the theme. The
> silhouettes of the trees provide strong vertical elements, and the reflection in
> the water creates a clear focal point. Its atmospheric quality makes it an ideal
> subject for an oil painting study, balancing manageable shapes with evocative
> lighting.

- **Fetch and download:** the configured Fetch MCP (`mcp-fetch 2026.12.18`, tool
  `fetch`) returned 6,409 characters of page evidence. The original image was
  6,013,563 bytes; its SHA-1 matched Commons. The prepared RGB reference PNG was
  7,360 × 4,912. Attribution and source details are in
  [download/reference.json](../runs/interactive-sample/download/reference.json).
- **Live painting:** the viewer started before Hydrogen Brush at 19:15:03Z. It
  wrote `live.html` with a one-second refresh and updated `live.png` whenever a
  new stage image appeared. At completion the refresh tag was removed, the page
  showed **Completed**, and `live.png` equaled `final.png`.
- **Final export:** Hydrogen Brush exited 0 after 87.4 seconds and produced a
  900 × 601 PNG. The canonical export is
  [final.png](../runs/interactive-sample/final.png), 739,944 bytes, SHA-256
  `d2c3deb8bccd3fed2fa268de8e8806317a9e3d392eab4d440b4074ba3ef1d0ad`. The export
  step copied that PNG (`source_format=PNG`, `method=copied_png`,
  `converted=false`) and also recorded the ORA project path. Unit tests separately
  cover converting a non-PNG image and extracting `mergedimage.png` when only an
  ORA exists.
- **Artifacts:** [run.log](../runs/interactive-sample/run.log) has 58 events;
  [result.json](../runs/interactive-sample/result.json) is `completed`;
  [live.html](../runs/interactive-sample/live.html) and
  [live.png](../runs/interactive-sample/live.png) remain available for inspection.
  The current completed-viewer screenshot is referenced in the latest run
  section above.
  The E2E run used `--no-browser`; the default auto-open call is covered by a
  mocked-browser unit test.

## Regression checks

- Orchestrator unit tests: **40 passed** (`uv run pytest -q`).
- Windows sharing regression: the preview/state writer now retries transient
  rename denials from host-side reads. Unit tests cover successful retry, exhausted
  retries, and non-retryable I/O errors.
- High-resolution run: the final default-flow sample produced 2,025 preview frames
  in 318 seconds (6.37 fps) and painted a 1411×1600 image in 326 seconds. A direct
  1600×1068 benchmark took 291.7 seconds end to end.
- Hydrogen Brush's README-recommended tests, run in the runtime container:
  `tests/test_sequences.py tests/test_oil_planners.py tests/test_oil_quality.py`
  -> **22 passed**.
- Upstream own example, `demo/monet.jpg`, run unchanged through the documented
  `examples.oil_from_blank` command inside Docker -> exit 0 in 85.8 seconds,
  producing [oil.png](../runs/upstream-demo-check/hydrogen/oil.png) (964,065 bytes,
  SHA-256 `01fddee4b7230e73555f0b2dc0b2e860d521d786e6a39b66680ad43fb19b9e81`) and
  [oil.ora](../runs/upstream-demo-check/hydrogen/oil.ora).
- `git -C hydrogen-brush-public status --short --branch` -> clean `main`.
- `git -C hydrogen-brush-public diff --stat` -> empty.

## Limitations and manual steps

- Bionic's `/v1` endpoint is raw model inference. The orchestrator runs the MCP
  clients itself. To have Bionic's agent start the loop autonomously, expose
  `uv run painter-loop` through a Bionic terminal/code tool or register a
  thin MCP wrapper. This was not added to Bionic's configuration.
- The interactive section needs one typed number. The requested subject is not
  silently replaced if it has no license-safe candidate; the run stops with the
  reason and artifacts instead.
- Stroke animation is sampled: compressed 720 px preview frames are emitted at a
  target 10 fps (6.37 fps average measured), not one frame per dab. The brush
  marker follows the newest planned stroke's approximate path/width. Temporary
  trial strokes can appear and then revert after an engine keep/undo check.
  `live.jpg` needs a manual reload in an external viewer; the browser page updates
  by itself through SSE without reloading the whole document.
- Preview frame and state files are replaced via temp+rename. On Windows bind
  mounts, a reader can briefly make the rename fail with `PermissionError`; the
  writer now retries for a short bounded period. This addresses a sharing race
  observed during live viewing without changing the painter or browser logic.
- Search results vary between runs because they come from live SearXNG engines.
  Some engines can be rate-limited or return degraded results; the pipeline logs
  failures and tries alternate planned queries. A run fails closed if no candidate
  passes the filters.
- Eligibility is intentionally limited to Wikimedia Commons File pages, which keeps
  license verification machine-checkable at the cost of search breadth.
- The local model sometimes uses its whole completion budget for hidden reasoning
  or emits a duplicated quote before a JSON key. The orchestrator has bounded
  retries (default 3 attempts, starting at 4,096 tokens), doubles the token budget,
  and repairs only the observed duplicated-quote/trailing-comma syntax issues.
  All semantic fields are still strictly validated. The original theme-mode
  sample needed one selection attempt; both interactive samples needed two because
  the first VLM attempt exhausted its reasoning budget.
- VLM selection sees downscaled thumbnails and can miss small watermarks. The
  dedicated 1280 px watermark gate caught a green signature that the selection
  thumbnail missed, and flagged candidates are excluded before re-selection.
  This is still a model-based guard, not a guarantee. Text-only mode cannot
  visually inspect watermarks at all, though the separate watermark gate still
  runs when enabled. Keep attribution when redistributing CC-BY images. Commons
  metadata and this filter are not a legal guarantee.
- Windows setup uses Docker Desktop because upstream's engine paths target macOS;
  painting is CPU-only in that container. The workspace venv may inherit a Low
  Windows integrity label; setup raises `.venv` and `.tools/python` to Medium so
  their Python process can open Docker Desktop's named pipe.

## Reproduce

```powershell
cd C:\Users\mehdi\Desktop\Painter
.\scripts\setup.ps1
uv run painter-loop
# or keep using a known theme:
uv run painter-loop "a lighthouse on a rocky coast at sunset"
```

Use `uv run painter-loop --mode text` or
`uv run painter-loop "<theme>" --mode text` for text-only reference selection. The
full operator guide, environment variables, output layout, and exact prompts are
in the [README](../README.md).
