"""Caption style presets for ASS rendering.

Colors are stored as ``(R, G, B)`` and converted to ASS ``&HBBGGRR&`` form.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def rgb_to_ass(rgb: tuple[int, int, int]) -> str:
    """Convert ``(R, G, B)`` to an ASS color string ``&HBBGGRR&``."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"&H{b:02X}{g:02X}{r:02X}&"


@dataclass
class CaptionStyle:
    name: str
    font_name: str = "DejaVu Sans"
    font_size: int = 72
    bold: int = 1
    italic: int = 0
    primary_colour: tuple[int, int, int] = (255, 255, 255)
    outline_colour: tuple[int, int, int] = (0, 0, 0)
    shadow_colour: tuple[int, int, int] = (0, 0, 0)
    highlight_colour: tuple[int, int, int] = (255, 221, 0)
    alignment: int = 2  # 2 = bottom-center
    margin_v: int = 180
    margin_l: int = 80
    margin_r: int = 80
    outline: float = 3.0
    shadow: float = 2.0
    border_style: int = 1  # 1=outline, 3=opaque box
    back_colour: tuple[int, int, int] = (0, 0, 0)

    def to_ass_style_block(self) -> str:
        lines = [
            "Style: Default,"
            f"{self.font_name},{self.font_size},"
            f"{rgb_to_ass(self.primary_colour)},"
            f"{rgb_to_ass(self.outline_colour)},"
            f"{rgb_to_ass(self.back_colour)},"
            f"{rgb_to_ass(self.shadow_colour)},"
            f"{self.bold},{self.italic},0,0,"
            f"{self.border_style},{self.outline},{self.shadow},"
            f"0,0,0,0,{self.alignment},"
            f"{self.margin_l},{self.margin_r},{self.margin_v},0"
        ]
        return lines[0]

    def highlight_tag(self) -> str:
        return (
            f"{{\\c{rgb_to_ass(self.highlight_colour)}\\b1}}"
        )

    def reset_tag(self) -> str:
        return (
            f"{{\\c{rgb_to_ass(self.primary_colour)}\\b{self.bold}}}"
        )


# Built-in presets.  Users can extend via settings / the UI.
CAPTION_STYLES: dict[str, CaptionStyle] = {
    "minimal": CaptionStyle(
        name="minimal",
        font_size=68, bold=0, outline=2.5, highlight_colour=(255, 214, 0),
    ),
    "bold": CaptionStyle(
        name="bold", font_size=76, bold=1, outline=4.0, highlight_colour=(255, 209, 0),
    ),
    "highlight": CaptionStyle(
        name="highlight", font_size=72, bold=1, outline=3.5,
        highlight_colour=(0, 230, 255),
    ),
    "neon": CaptionStyle(
        name="neon", font_size=72, bold=1, outline=2.0, shadow=8.0,
        primary_colour=(120, 255, 240), outline_colour=(10, 20, 60),
        highlight_colour=(255, 80, 220),
    ),
    "boxed": CaptionStyle(
        name="boxed", font_size=66, bold=1, border_style=3, outline=0.0,
        shadow=0.0, back_colour=(0, 0, 0), highlight_colour=(255, 221, 0),
        margin_v=200,
    ),
}


def get_style(name: str) -> CaptionStyle:
    """Return a caption style by name (falls back to 'minimal')."""
    return CAPTION_STYLES.get(name) or CAPTION_STYLES["minimal"]


def list_styles() -> list[str]:
    return list(CAPTION_STYLES.keys())
