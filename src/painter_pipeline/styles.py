"""Medium vocabulary for the painting styles offered in the Studio.

The text-to-image model follows concrete medium words ("watercolour on cold-press paper, soft bleeds")
far better than a bare style label, so each known style carries a short hint that is given to the art
director and placed at the start of the final image prompt.
"""
from __future__ import annotations

_MEDIUM_HINTS: tuple[tuple[str, str], ...] = (
    ("game item", "flat 2D cartoon game icon of one single object, cel shading, bold clean dark-brown outline, saturated pastel palette, vector illustration look, chunky rounded shapes, one soft highlight, no texture, plain flat white background"),
    # More specific needles come first: "photorealistic cinematic" must win over plain "cinematic".
    ("photorealistic", "photorealistic photograph, 35mm, shallow depth of field, golden hour, cinematic lighting, shot on Sony A7III, lifelike textures, no painterly brushwork"),
    ("3d render", "3D render, octane render, soft studio lighting, subsurface scattering, cute stylised character, Pixar-style, Blender"),
    ("flat vector", "flat vector illustration, bold outlines, minimal shapes, limited palette, clean edges, no painterly texture"),
    ("anime", "anime style, cel shading, Studio Ghibli inspired, key visual, detailed painted background"),
    ("concept art", "digital painting, concept art, matte painting, dramatic lighting, ArtStation trending, polished detail"),
    ("watercolour and ink", "watercolour with ink linework, soft washes, paper texture, children's book illustration, hand-drawn, no oil brushwork"),
    ("isometric", "isometric view, low poly, clean geometry, pastel colours, soft shading, tidy diorama composition"),
    ("retro", "1950s poster, risograph, halftone dots, screen print, muted retro palette, paper grain, limited ink colours"),
    ("pixel art", "pixel art, 16-bit, limited palette, crisp square pixels, sprite sheet look, no smooth gradients"),
    ("surreal", "surrealism, ethereal, double exposure, glowing particles, dreamcore, soft haze, impossible dreamlike imagery"),
    ("expressive painterly oil", "thick visible oil brushstrokes, impasto texture, rich pigment"),
    ("moody cinematic", "cinematic concept-art painting, low-key moody light, shallow depth of field, subtle film grain, teal and amber grade"),
    ("cinematic", "cinematic widescreen film still, dramatic lighting, atmospheric depth, subtle film grain"),
    ("impressionist", "impressionist oil on canvas, broken colour, short dabbed strokes, soft edges, dappled light"),
    ("vibrant", "vivid saturated colour, bold contrast, lively confident brushwork"),
    ("minimalist", "minimalist composition, simple flat shapes, large areas of negative space, limited palette, clean edges, no painterly texture"),
    ("chiaroscuro", "baroque chiaroscuro, deep black shadows, a single strong light source, glazed oil"),
    ("soft pastel", "soft pastel chalk drawing, powdery texture, muted pastel palette, visible paper grain"),
    ("film noir", "black-and-white film noir photograph, hard high-contrast shadows, slatted window light, heavy film grain"),
    ("storybook", "children's storybook illustration, gouache with ink outlines, whimsical shapes, warm flat colour"),
    ("watercolo", "transparent watercolour on cold-press paper, soft bleeding washes, pigment blooms, visible paper grain, no oil brushwork"),
    ("old master", "old master oil painting, smooth glazed layers, warm umber palette, refined realism, subtle craquelure"),
)


def medium_hint(style: str) -> str:
    """Return concrete medium wording for a known style, or '' for a custom one."""
    key = (style or "").strip().lower()
    for needle, hint in _MEDIUM_HINTS:
        if needle in key:
            return hint
    return ""


def compose_image_prompt(image_prompt: str, style: str) -> str:
    """Put the style and its medium first (the model weights early words most), keep the trailing style line."""
    style = (style or "").strip()
    hint = medium_hint(style)
    lead = f"{style}, {hint}. " if hint else (f"{style}. " if style else "")
    return f"{lead}{image_prompt.rstrip()}\n\nArtistic style: {style}."
