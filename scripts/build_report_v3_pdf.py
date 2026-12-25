#!/usr/bin/env python3
"""EMLP-P05 Automated PDF Report v3 Builder with JSON Schema Validation Gate.

Reads full narrative content from `docs/report_v3/report_v3_content.md`, validates
all 3 v1.1.0 example JSON files in `contracts/examples/` against their Draft 2020-12
schemas in `contracts/` (including real SHA-256 verification on Contract 3), embeds
Vietnamese Unicode TrueType fonts (DejaVuSans/NotoSans or Windows Arial/Consolas),
renders every JSON contract in a full-width 1-column uninterrupted card so that
`pdfminer.high_level.extract_text` round-trips 100% cleanly via `json.loads()`,
and writes `docs/EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf`.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    KeepTogether,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTENT_MD = REPO_ROOT / "docs" / "report_v3" / "report_v3_content.md"
DEFAULT_OUTPUT_PDF = (
    REPO_ROOT / "docs" / "EMLP-P05_Bao_Cao_Thong_Nhat_2_Thanh_Vien_v3.pdf"
)

CONTRACT_SPECS: dict[str, dict[str, str]] = {
    "CONTRACT_1_JSON": {
        "title": "Contract 1 — DataProfile v1.1.0 (Zero-PII 5 khóa/cột + Freshness + Outbound Scan)",
        "badge": "PASS Draft 2020-12 v1.1.0",
        "schema": "contracts/data_profile.v1.1.0.schema.json",
        "example": "contracts/examples/data_profile.v1.1.0.example.json",
    },
    "CONTRACT_2_JSON": {
        "title": "Contract 2 — DashboardSpec v1.1.0 (kpi_top_trend_grid | Lưới 4+8 và 12 | pie <= 5)",
        "badge": "PASS Draft 2020-12 v1.1.0",
        "schema": "contracts/dashboard_spec.v1.1.0.schema.json",
        "example": "contracts/examples/dashboard_spec.v1.1.0.example.json",
    },
    "CONTRACT_3_JSON": {
        "title": "Contract 3 — EmbedPublishSpec v1.1.0 (SHA-256 thật | EMLP_EMBEDDED_GUEST | TTL 60..300s)",
        "badge": "PASS Draft 2020-12 v1.1.0",
        "schema": "contracts/embed_publish_spec.v1.1.0.schema.json",
        "example": "contracts/examples/embed_publish_spec.v1.1.0.example.json",
    },
}

# Executive color palette (matching EMLP-P05 visual language)
COLOR_CRIMSON = colors.HexColor("#B91C1C")
COLOR_SLATE_900 = colors.HexColor("#0F172A")
COLOR_SLATE_800 = colors.HexColor("#1E293B")
COLOR_SLATE_700 = colors.HexColor("#334155")
COLOR_SLATE_500 = colors.HexColor("#64748B")
COLOR_SLATE_200 = colors.HexColor("#E2E8F0")
COLOR_SLATE_100 = colors.HexColor("#F1F5F9")
COLOR_SLATE_50 = colors.HexColor("#F8FAFC")
COLOR_BLUE_BG = colors.HexColor("#EFF6FF")
COLOR_BLUE_BORDER = colors.HexColor("#2563EB")
COLOR_EMERALD_BG = colors.HexColor("#065F46")
COLOR_CODE_BG = colors.HexColor("#F8FAFC")

FONT_SANS = "EMLP_Sans"
FONT_SANS_BOLD = "EMLP_SansBold"
FONT_SANS_ITALIC = "EMLP_SansItalic"
FONT_SANS_BOLD_ITALIC = "EMLP_SansBoldItalic"
FONT_MONO = "EMLP_Mono"
FONT_MONO_BOLD = "EMLP_MonoBold"


def _canonical_sha256(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_and_validate_contracts(repo_root: Path) -> dict[str, dict[str, Any]]:
    """Validate all 3 v1.1.0 contract examples against Draft 2020-12 schemas and SHA-256 hashes."""
    validated: dict[str, dict[str, Any]] = {}
    for marker, spec in CONTRACT_SPECS.items():
        schema_path = repo_root / spec["schema"]
        example_path = repo_root / spec["example"]
        schema_obj = json.loads(schema_path.read_text(encoding="utf-8"))
        example_obj = json.loads(example_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema_obj)
        Draft202012Validator(schema_obj).validate(example_obj)
        validated[marker] = example_obj

    # Cross-contract cryptographic integrity gate
    c1 = validated["CONTRACT_1_JSON"]
    c2 = validated["CONTRACT_2_JSON"]
    c3 = validated["CONTRACT_3_JSON"]

    expected_spec_hash = _canonical_sha256(c2)
    if c3["approved_spec_hash"] != expected_spec_hash:
        raise ValueError(
            "Contract 3 approved_spec_hash mismatch: "
            f"expected={expected_spec_hash}, actual={c3['approved_spec_hash']}"
        )

    expected_schema_hash = _canonical_sha256(c3["column_snapshot"])
    if c3["schema_snapshot_hash"] != expected_schema_hash:
        raise ValueError(
            "Contract 3 schema_snapshot_hash mismatch: "
            f"expected={expected_schema_hash}, actual={c3['schema_snapshot_hash']}"
        )

    region_col = next((c for c in c1["columns"] if c["name"] == "region_code"), None)
    if region_col is None or region_col["distinct_count"] != 5:
        raise ValueError("Contract 1 example must declare region_code distinct_count == 5")

    if c2["layout_preset"] != "kpi_top_trend_grid":
        raise ValueError("Contract 2 example must declare layout_preset == 'kpi_top_trend_grid'")

    return validated


VIETNAMESE_REQUIRED_CODEPOINTS: tuple[int, ...] = tuple(
    ord(ch) for ch in "ảấầẩẫắằẳẵẻếềểễệỉỏốồổỗộớờởỡợủứừửữựỳỷỹỵđĐ"
)


def _find_first_existing(candidates: list[Path]) -> Path | None:
    for path in candidates:
        if path.is_file():
            return path
    return None


def _supports_vietnamese_glyphs(font_path: Path) -> bool:
    """Verify a TrueType font contains full Vietnamese Latin Extended Additional glyphs."""
    probe = TTFont("_probe_vi", str(font_path))
    cmap = probe.face.charToGlyph
    return all(cp in cmap for cp in VIETNAMESE_REQUIRED_CODEPOINTS)


def register_vietnamese_unicode_fonts() -> dict[str, str]:
    """Register Unicode Vietnamese sans + monospace TrueType fonts (verifying full Vietnamese cmap)."""
    extra_dirs: list[Path] = []
    env_dir = os.environ.get("EMLP_PDF_FONT_DIR")
    if env_dir:
        extra_dirs.append(Path(env_dir))

    search_dirs = [
        *extra_dirs,
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/noto"),
        Path("/usr/share/fonts/dejavu"),
        Path("/usr/local/share/fonts"),
        Path("/Library/Fonts"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
        Path("C:/Windows/Fonts"),
    ]

    sans_families = [
        ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
        ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Italic.ttf", "NotoSans-BoldItalic.ttf"),
        ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
        ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    ]
    mono_families = [
        ("NotoSansMono-Regular.ttf", "NotoSansMono-Bold.ttf"),
        ("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"),
        ("consola.ttf", "consolab.ttf"),
        ("cour.ttf", "courbd.ttf"),
    ]

    sans_paths: tuple[Path, Path, Path, Path] | None = None
    for reg, bold, italic, bi in sans_families:
        reg_p = _find_first_existing([d / reg for d in search_dirs])
        if reg_p is not None and _supports_vietnamese_glyphs(reg_p):
            bold_p = _find_first_existing([d / bold for d in search_dirs]) or reg_p
            italic_p = _find_first_existing([d / italic for d in search_dirs]) or reg_p
            bi_p = _find_first_existing([d / bi for d in search_dirs]) or bold_p
            sans_paths = (reg_p, bold_p, italic_p, bi_p)
            break

    mono_paths: tuple[Path, Path] | None = None
    for reg, bold in mono_families:
        reg_p = _find_first_existing([d / reg for d in search_dirs])
        if reg_p is not None and _supports_vietnamese_glyphs(reg_p):
            bold_p = _find_first_existing([d / bold for d in search_dirs]) or reg_p
            mono_paths = (reg_p, bold_p)
            break

    if sans_paths is None:
        raise FileNotFoundError(
            "Could not locate Unicode Vietnamese TrueType sans font (DejaVuSans/NotoSans/Arial)."
        )
    if mono_paths is None:
        # Fallback to verified full-Vietnamese sans font (e.g., DejaVuSans on Linux where DejaVuSansMono lacks U+1EA2..U+1EF9)
        mono_paths = (sans_paths[0], sans_paths[1])

    pdfmetrics.registerFont(TTFont(FONT_SANS, str(sans_paths[0])))
    pdfmetrics.registerFont(TTFont(FONT_SANS_BOLD, str(sans_paths[1])))
    pdfmetrics.registerFont(TTFont(FONT_SANS_ITALIC, str(sans_paths[2])))
    pdfmetrics.registerFont(TTFont(FONT_SANS_BOLD_ITALIC, str(sans_paths[3])))
    registerFontFamily(
        FONT_SANS,
        normal=FONT_SANS,
        bold=FONT_SANS_BOLD,
        italic=FONT_SANS_ITALIC,
        boldItalic=FONT_SANS_BOLD_ITALIC,
    )

    pdfmetrics.registerFont(TTFont(FONT_MONO, str(mono_paths[0])))
    pdfmetrics.registerFont(TTFont(FONT_MONO_BOLD, str(mono_paths[1])))
    registerFontFamily(FONT_MONO, normal=FONT_MONO, bold=FONT_MONO_BOLD)

    return {
        "sans": str(sans_paths[0]),
        "mono": str(mono_paths[0]),
    }


def _xml_escape(text: str) -> str:
    return html.escape(text, quote=False)


def inline_md_to_rl_xml(text: str, *, is_header: bool = False, in_table: bool = False) -> str:
    """Convert Markdown inline (**bold**, *italic*, `code`) into ReportLab XML cleanly."""
    code_tokens: list[str] = []
    code_color = "#E2E8F0" if is_header else "#0F172A"
    code_size = "7.6" if in_table else "8.1"

    def _stash_code(match: re.Match[str]) -> str:
        inner = _xml_escape(match.group(1))
        idx = len(code_tokens)
        code_tokens.append(
            f'<font name="{FONT_MONO}" size="{code_size}" color="{code_color}">{inner}</font>'
        )
        return f"\x00CODE{idx}\x00"

    stashed = re.sub(r"`([^`]+)`", _stash_code, text)
    escaped = _xml_escape(stashed)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", escaped)
    for idx, token_xml in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", token_xml)
    return escaped


class NumberedCanvas(canvas.Canvas):
    """Two-pass ReportLab canvas rendering crisp Vietnamese page footers (Trang X / Y)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int) -> None:
        page_w, _page_h = self._pagesize
        self.saveState()
        self.setStrokeColor(COLOR_SLATE_200)
        self.setLineWidth(0.6)
        self.line(14 * mm, 12 * mm, page_w - 14 * mm, 12 * mm)
        self.setFont(FONT_SANS, 7.8)
        self.setFillColor(COLOR_SLATE_500)
        self.drawString(
            14 * mm,
            8.2 * mm,
            "EMLP-P05 — Báo cáo thống nhất & Phân công 2 thành viên (v3 | Phase 0.5)",
        )
        self.drawRightString(
            page_w - 14 * mm,
            8.2 * mm,
            f"Trang {self._pageNumber} / {total_pages}",
        )
        self.restoreState()


def build_styles() -> dict[str, ParagraphStyle]:
    """Create executive ReportLab typography styles using registered Unicode fonts."""
    return {
        "eyebrow": ParagraphStyle(
            "Eyebrow",
            fontName=FONT_SANS_BOLD,
            fontSize=8.0,
            leading=10.5,
            textColor=COLOR_CRIMSON,
            spaceAfter=2,
        ),
        "title": ParagraphStyle(
            "DocTitle",
            fontName=FONT_SANS_BOLD,
            fontSize=17.5,
            leading=21.5,
            textColor=COLOR_SLATE_900,
            spaceAfter=3,
        ),
        "subtitle": ParagraphStyle(
            "DocSubtitle",
            fontName=FONT_SANS,
            fontSize=8.8,
            leading=12.5,
            textColor=COLOR_SLATE_700,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "Heading2",
            fontName=FONT_SANS_BOLD,
            fontSize=11.0,
            leading=14.5,
            textColor=COLOR_SLATE_900,
        ),
        "body": ParagraphStyle(
            "Body",
            fontName=FONT_SANS,
            fontSize=8.7,
            leading=12.4,
            textColor=COLOR_SLATE_800,
            spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            fontName=FONT_SANS,
            fontSize=8.6,
            leading=12.2,
            textColor=COLOR_SLATE_800,
            leftIndent=10,
            firstLineIndent=-7,
            spaceAfter=3,
        ),
        "sub_bullet": ParagraphStyle(
            "SubBullet",
            fontName=FONT_SANS,
            fontSize=8.4,
            leading=11.8,
            textColor=COLOR_SLATE_800,
            leftIndent=20,
            firstLineIndent=-7,
            spaceAfter=2.5,
        ),
        "callout": ParagraphStyle(
            "Callout",
            fontName=FONT_SANS,
            fontSize=8.5,
            leading=12.0,
            textColor=COLOR_SLATE_900,
        ),
        "th": ParagraphStyle(
            "TableHeader",
            fontName=FONT_SANS_BOLD,
            fontSize=8.3,
            leading=10.8,
            textColor=colors.white,
        ),
        "td": ParagraphStyle(
            "TableCell",
            fontName=FONT_SANS,
            fontSize=7.9,
            leading=10.8,
            textColor=COLOR_SLATE_800,
            splitLongWords=1,
        ),
        "card_title": ParagraphStyle(
            "CardTitle",
            fontName=FONT_SANS_BOLD,
            fontSize=8.5,
            leading=11.0,
            textColor=colors.white,
        ),
        "card_badge": ParagraphStyle(
            "CardBadge",
            fontName=FONT_SANS_BOLD,
            fontSize=7.6,
            leading=10.0,
            textColor=colors.HexColor("#A7F3D0"),
            alignment=2,
        ),
    }


def make_section_heading(text: str, styles: dict[str, ParagraphStyle], usable_w: float) -> Flowable:
    """Render an H2 heading with a crisp crimson accent bar on the left."""
    tbl = Table(
        [["", Paragraph(inline_md_to_rl_xml(text), styles["h2"])]],
        colWidths=[3.5, usable_w - 3.5],
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), COLOR_CRIMSON),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 6),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return tbl


def make_callout(lines: list[str], styles: dict[str, ParagraphStyle], usable_w: float) -> Flowable:
    """Render a soft blue callout box with a bold blue left accent border."""
    paras = [Paragraph(inline_md_to_rl_xml(ln), styles["callout"]) for ln in lines]
    tbl = Table([[paras]], colWidths=[usable_w])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_BLUE_BG),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, COLOR_BLUE_BORDER),
                ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFDBFE")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def make_markdown_table(
    rows: list[list[str]],
    styles: dict[str, ParagraphStyle],
    usable_w: float,
) -> Flowable:
    """Render a styled Markdown table with balanced column widths."""
    num_cols = len(rows[0])
    if num_cols == 2:
        col_widths = [usable_w * 0.25, usable_w * 0.75]
    elif num_cols == 3:
        first_hdr = rows[0][0].strip().lower()
        if first_hdr == "tuần":
            col_widths = [usable_w * 0.14, usable_w * 0.43, usable_w * 0.43]
        elif first_hdr == "lớp bảo mật":
            col_widths = [usable_w * 0.18, usable_w * 0.25, usable_w * 0.57]
        else:
            col_widths = [usable_w * 0.28, usable_w * 0.30, usable_w * 0.42]
    elif num_cols == 4:
        col_widths = [usable_w * 0.10, usable_w * 0.28, usable_w * 0.49, usable_w * 0.13]
    else:
        col_widths = [usable_w / num_cols] * num_cols

    data: list[list[Paragraph]] = []
    for r_idx, row in enumerate(rows):
        norm_row = (row + [""] * num_cols)[:num_cols]
        is_hdr = r_idx == 0
        style = styles["th"] if is_hdr else styles["td"]
        data.append(
            [
                Paragraph(
                    inline_md_to_rl_xml(cell, is_header=is_hdr, in_table=True),
                    style,
                )
                for cell in norm_row
            ]
        )

    tbl = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
    style_cmds: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_SLATE_900),
        ("GRID", (0, 0), (-1, -1), 0.4, COLOR_SLATE_200),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5.5),
        ("TOPPADDING", (0, 0), (-1, -1), 4.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.0),
    ]
    for r_idx in range(1, len(data)):
        if r_idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), COLOR_SLATE_50))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def make_contract_json_card(
    marker: str,
    payload: dict[str, Any],
    styles: dict[str, ParagraphStyle],
    usable_w: float,
) -> Flowable:
    """Render a 1-column full-width uninterrupted JSON block for 100% pdfminer json.loads() fidelity."""
    meta = CONTRACT_SPECS[marker]
    pretty_json = json.dumps(payload, indent=2, ensure_ascii=False)
    lines = pretty_json.splitlines()

    # Pick largest monospace font size (up to 7.4pt) where zero lines ever overflow or wrap
    inner_w = usable_w - 16.0
    chosen_size = 7.4
    for candidate in (7.4, 7.0, 6.6, 6.2, 5.8):
        max_line_w = max(
            (pdfmetrics.stringWidth(line, FONT_MONO, candidate) for line in lines),
            default=0.0,
        )
        if max_line_w <= inner_w:
            chosen_size = candidate
            break
    else:
        chosen_size = 5.4

    pre_style = ParagraphStyle(
        f"JsonPre_{marker}",
        fontName=FONT_MONO,
        fontSize=chosen_size,
        leading=chosen_size * 1.28,
        textColor=COLOR_SLATE_900,
    )

    header_tbl = Table(
        [
            [
                Paragraph(_xml_escape(meta["title"]), styles["card_title"]),
                Paragraph(_xml_escape(meta["badge"]), styles["card_badge"]),
            ]
        ],
        colWidths=[usable_w * 0.74, usable_w * 0.26],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_SLATE_900),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )

    body_tbl = Table(
        [[Preformatted(pretty_json, pre_style)]],
        colWidths=[usable_w],
    )
    body_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_CODE_BG),
                ("BOX", (0, 0), (-1, -1), 0.6, COLOR_SLATE_200),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    return KeepTogether([header_tbl, body_tbl, Spacer(1, 7)])


def _draw_arrow(
    drawing: Drawing,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    color: Any = COLOR_SLATE_700,
    stroke_width: float = 1.1,
    dashed: bool = False,
) -> None:
    line = Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=stroke_width)
    if dashed:
        line.strokeDashArray = [3, 2]
    drawing.add(line)

    dx = x2 - x1
    dy = y2 - y1
    length = (dx * dx + dy * dy) ** 0.5
    if length < 1e-6:
        return
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    head_len = 5.2
    head_w = 2.8
    bx, by = x2 - ux * head_len, y2 - uy * head_len
    drawing.add(
        Polygon(
            [x2, y2, bx + px * head_w, by + py * head_w, bx - px * head_w, by - py * head_w],
            fillColor=color,
            strokeColor=color,
            strokeWidth=0.2,
        )
    )


def _draw_flow_box(
    drawing: Drawing,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: Any,
    stroke: Any,
    title: str,
    title_color: Any,
    lines: list[str],
    header_fill: Any | None = None,
    dashed: bool = False,
) -> None:
    box = Rect(x, y, w, h, rx=4, ry=4, fillColor=fill, strokeColor=stroke, strokeWidth=1.0)
    if dashed:
        box.strokeDashArray = [3, 2]
    drawing.add(box)

    header_h = 14.5
    if header_fill is not None:
        drawing.add(
            Rect(
                x,
                y + h - header_h,
                w,
                header_h,
                rx=3,
                ry=3,
                fillColor=header_fill,
                strokeColor=stroke,
                strokeWidth=0.8,
            )
        )

    drawing.add(
        String(
            x + w / 2.0,
            y + h - 10.3,
            title,
            fontName=FONT_SANS_BOLD,
            fontSize=6.8,
            fillColor=title_color,
            textAnchor="middle",
        )
    )
    start_y = y + h - header_h - 10.5
    step_y = 10.5
    for idx, text in enumerate(lines):
        drawing.add(
            String(
                x + 6.0,
                start_y - idx * step_y,
                text,
                fontName=FONT_SANS,
                fontSize=6.3,
                fillColor=COLOR_SLATE_800,
                textAnchor="start",
            )
        )


def make_closed_loop_flowchart_card(
    styles: dict[str, ParagraphStyle],
    usable_w: float,
) -> Flowable:
    """Render crisp vector flowchart of the v3 4-step closed-loop pipeline & 2 lifecycle modes."""
    header_tbl = Table(
        [
            [
                Paragraph(
                    _xml_escape("Sơ đồ Luồng Vòng Kín 4 Bước (Anti-TOCTOU) & 2 Chế độ Vòng đời"),
                    styles["card_title"],
                ),
                Paragraph(_xml_escape("Zero-PII | 5 Guardrails"), styles["card_badge"]),
            ]
        ],
        colWidths=[usable_w * 0.74, usable_w * 0.26],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_SLATE_900),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )

    inner_w = usable_w - 12.0
    total_h = 222.0
    d = Drawing(inner_w, total_h)

    # Row 1: 3 wide boxes (Steps 1 -> 2 -> 3)
    r1_w = 146.0
    r1_gap = 22.0
    r1_total = 3 * r1_w + 2 * r1_gap
    x0 = max(4.0, (inner_w - r1_total) / 2.0 - 4.0)
    r1_y = 152.0
    r1_h = 62.0

    b1_x = x0
    b2_x = x0 + r1_w + r1_gap
    b3_x = x0 + 2 * (r1_w + r1_gap)

    _draw_flow_box(
        d,
        b1_x,
        r1_y,
        r1_w,
        r1_h,
        fill=colors.HexColor("#F0FDFA"),
        stroke=colors.HexColor("#0F766E"),
        header_fill=colors.HexColor("#0F766E"),
        title="BƯỚC 1: VERIFY INPUT & ZERO-PII",
        title_color=colors.white,
        lines=[
            "• Curated View (PG 15+, emlp_ro_bi)",
            "• DataProfile 5 khóa + Freshness SLA",
            "• Outbound PII Redactor (63 mã tỉnh)",
        ],
    )
    _draw_flow_box(
        d,
        b2_x,
        r1_y,
        r1_w,
        r1_h,
        fill=COLOR_BLUE_BG,
        stroke=COLOR_BLUE_BORDER,
        header_fill=COLOR_BLUE_BORDER,
        title="BƯỚC 2: INTENT & 5 CHỐT AI",
        title_color=colors.white,
        lines=[
            "• 3 lớp: Feature / Model / Biz KPIs",
            "• 1.Schema -> 2.SQLGlot -> 3.EXPLAIN",
            "• 4.pie<=5, bar<=10, table | 5.Fallback",
        ],
    )
    _draw_flow_box(
        d,
        b3_x,
        r1_y,
        r1_w,
        r1_h,
        fill=colors.HexColor("#FFFBEB"),
        stroke=colors.HexColor("#D97706"),
        header_fill=colors.HexColor("#D97706"),
        title="BƯỚC 3: DUYỆT BẢN NHÁP (HITL)",
        title_color=colors.white,
        lines=[
            "• Xem trước lưới 12 cột trên Wizard",
            "• Đổi tiêu đề, metric SIMPLE, 5 viz",
            "• Bấm Duyệt trước khi biên dịch",
        ],
    )

    # Arrows Row 1: B1 -> B2 -> B3
    mid_r1 = r1_y + r1_h / 2.0 - 4.0
    _draw_arrow(d, b1_x + r1_w + 1.5, mid_r1, b2_x - 1.5, mid_r1)
    d.add(
        String(
            b1_x + r1_w + r1_gap / 2.0,
            mid_r1 + 5.5,
            "C1",
            fontName=FONT_SANS_BOLD,
            fontSize=6.2,
            fillColor=COLOR_SLATE_700,
            textAnchor="middle",
        )
    )
    _draw_arrow(d, b2_x + r1_w + 1.5, mid_r1, b3_x - 1.5, mid_r1)
    d.add(
        String(
            b2_x + r1_w + r1_gap / 2.0,
            mid_r1 + 5.5,
            "C2",
            fontName=FONT_SANS_BOLD,
            fontSize=6.2,
            fillColor=COLOR_SLATE_700,
            textAnchor="middle",
        )
    )

    # Row 2: Anti-TOCTOU Gate (Left) -> Step 4 Superset Embed & RLS (Right)
    r2_y = 70.0
    r2_h = 60.0
    r2_gap = 28.0
    r2_w = (r1_total - r2_gap) / 2.0
    g_x = x0
    b4_x = x0 + r2_w + r2_gap

    _draw_flow_box(
        d,
        g_x,
        r2_y,
        r2_w,
        r2_h,
        fill=colors.HexColor("#FEF2F2"),
        stroke=COLOR_CRIMSON,
        header_fill=COLOR_CRIMSON,
        title="BACKEND RE-VALIDATION GATE (CHỐNG TOCTOU)",
        title_color=colors.white,
        lines=[
            "• Bắt buộc chạy lại Chốt 1–4 ngay sau khi duyệt Bước 3",
            "• Khóa Jinja {{ }}/{% %}, sqlExpression & kiểm số nhóm thật",
            "• Chỉ bản đặc tả sạch mới được phép đi sang Bước 4",
        ],
    )
    _draw_flow_box(
        d,
        b4_x,
        r2_y,
        r2_w,
        r2_h,
        fill=colors.HexColor("#EEF2FF"),
        stroke=colors.HexColor("#3730A3"),
        header_fill=colors.HexColor("#3730A3"),
        title="BƯỚC 4: BIÊN DỊCH & NHÚNG SUPERSET 6.1.0",
        title_color=colors.white,
        lines=[
            "• Compiler 12 cột + lưu Contract 3 (SHA-256 spec & schema)",
            "• REST API: Session + X-CSRFToken + params & query_context",
            "• Guest Token (60..300s), EMLP_EMBEDDED_GUEST, RLS & CSP",
        ],
    )

    # Elbow connector: Step 3 bottom -> Anti-TOCTOU Gate top
    elbow_y = 141.0
    s3_cx = b3_x + r1_w / 2.0
    g_cx = g_x + r2_w / 2.0
    d.add(Line(s3_cx, r1_y, s3_cx, elbow_y, strokeColor=COLOR_CRIMSON, strokeWidth=1.1))
    d.add(Line(s3_cx, elbow_y, g_cx, elbow_y, strokeColor=COLOR_CRIMSON, strokeWidth=1.1))
    _draw_arrow(d, g_cx, elbow_y, g_cx, r2_y + r2_h + 1.0, color=COLOR_CRIMSON)
    d.add(
        String(
            (s3_cx + g_cx) / 2.0,
            elbow_y + 3.0,
            "Đã duyệt Bước 3 -> Tái kiểm định bắt buộc",
            fontName=FONT_SANS_BOLD,
            fontSize=6.0,
            fillColor=COLOR_CRIMSON,
            textAnchor="middle",
        )
    )

    # Arrow Row 2: Anti-TOCTOU -> Step 4
    mid_r2 = r2_y + r2_h / 2.0 - 4.0
    _draw_arrow(d, g_x + r2_w + 1.5, mid_r2, b4_x - 1.5, mid_r2, color=colors.HexColor("#3730A3"))
    d.add(
        String(
            g_x + r2_w + r2_gap / 2.0,
            mid_r2 + 5.5,
            "PASS",
            fontName=FONT_SANS_BOLD,
            fontSize=6.0,
            fillColor=colors.HexColor("#065F46"),
            textAnchor="middle",
        )
    )

    # Row 3: 2 Lifecycle Modes + Drift Feedback Loop
    r3_y = 6.0
    r3_h = 46.0
    r3_gap = 14.0
    r3_w = (r1_total - r3_gap) / 2.0
    m1_x = x0
    m2_x = x0 + r3_w + r3_gap

    _draw_flow_box(
        d,
        m1_x,
        r3_y,
        r3_w,
        r3_h,
        fill=COLOR_SLATE_50,
        stroke=COLOR_SLATE_500,
        header_fill=COLOR_SLATE_700,
        title="VÒNG ĐỜI 1: onboarding (Khởi tạo lần đầu)",
        title_color=colors.white,
        lines=[
            "• Tự dựng 2 lớp Tech (Feature Store & Model Prod) < 5 phút",
            "• Sinh nháp Business KPIs -> chờ duyệt Bước 3 + Re-Validation",
        ],
        dashed=True,
    )
    _draw_flow_box(
        d,
        m2_x,
        r3_y,
        r3_w,
        r3_h,
        fill=COLOR_SLATE_50,
        stroke=COLOR_SLATE_500,
        header_fill=COLOR_SLATE_700,
        title="VÒNG ĐỜI 2: incremental_auto_refresh (Webhook)",
        title_color=colors.white,
        lines=[
            "• Schema khớp SHA-256: Tái dùng Business KPIs Spec (0 LLM)",
            "• Schema Drift gãy cột: Bật Fallback -> quay về Bước 3 tạo nháp mới",
        ],
        dashed=True,
    )

    # Arrow Step 4 -> Lifecycle 2 (Webhook check)
    hook_x = b4_x + r2_w * 0.45
    _draw_arrow(d, hook_x, r2_y, hook_x, r3_y + r3_h + 1.0, color=COLOR_SLATE_500, dashed=True)
    d.add(
        String(
            hook_x - 4.0,
            r3_y + r3_h + 6.0,
            "Contract 3 hash",
            fontName=FONT_SANS,
            fontSize=5.8,
            fillColor=COLOR_SLATE_500,
            textAnchor="end",
        )
    )

    # Feedback loop arrow on far right: Drift in Row 3 -> back up to Step 3 right side
    rail_x = min(inner_w - 4.0, b3_x + r1_w + 10.0)
    d.add(Line(m2_x + r3_w, r3_y + r3_h / 2.0, rail_x, r3_y + r3_h / 2.0, strokeColor=colors.HexColor("#D97706"), strokeWidth=1.0, strokeDashArray=[3, 2]))
    d.add(Line(rail_x, r3_y + r3_h / 2.0, rail_x, mid_r1, strokeColor=colors.HexColor("#D97706"), strokeWidth=1.0, strokeDashArray=[3, 2]))
    _draw_arrow(d, rail_x, mid_r1, b3_x + r1_w + 1.5, mid_r1, color=colors.HexColor("#D97706"), dashed=True)

    body_tbl = Table([[d]], colWidths=[usable_w])
    body_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BOX", (0, 0), (-1, -1), 0.6, COLOR_SLATE_200),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    return KeepTogether([header_tbl, body_tbl, Spacer(1, 7)])


def parse_front_metadata(md_text: str) -> tuple[dict[str, str], str]:
    """Extract optional leading HTML metadata comment block from report_v3_content.md."""
    meta: dict[str, str] = {}
    match = re.match(r"^\s*<!--\s*METADATA\s*\n(.*?)\n-->\s*", md_text, flags=re.DOTALL)
    if not match:
        return meta, md_text
    for line in match.group(1).splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip().upper()] = val.strip()
    return meta, md_text[match.end() :]


def _split_md_table_row(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def _is_md_table_separator(line: str) -> bool:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return False
    cells = _split_md_table_row(stripped)
    return bool(cells) and all(re.match(r"^:?-{2,}:?$", c) for c in cells)


def build_story_from_markdown(
    md_text: str,
    contracts: dict[str, dict[str, Any]],
    styles: dict[str, ParagraphStyle],
    usable_w: float,
) -> list[Flowable]:
    """Parse report_v3_content.md and inject validated 1-column JSON contract cards."""
    meta, body = parse_front_metadata(md_text)
    story: list[Flowable] = []

    if meta.get("EYEBROW"):
        story.append(Paragraph(_xml_escape(meta["EYEBROW"]), styles["eyebrow"]))
    if meta.get("TITLE"):
        story.append(Paragraph(_xml_escape(meta["TITLE"]), styles["title"]))
    if meta.get("SUBTITLE"):
        story.append(Paragraph(_xml_escape(meta["SUBTITLE"]), styles["subtitle"]))
    if meta:
        rule = Table([[""]], colWidths=[usable_w], rowHeights=[1.5])
        rule.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), COLOR_CRIMSON),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(rule)
        story.append(Spacer(1, 7))

    lines = body.splitlines()
    idx = 0
    total = len(lines)

    while idx < total:
        raw = lines[idx]
        stripped = raw.strip()

        if not stripped:
            idx += 1
            continue

        # Closed-loop architecture flowchart placeholder comment
        if re.match(r"^<!--\s*FLOWCHART_CLOSED_LOOP_V3\s*-->$", stripped):
            story.append(make_closed_loop_flowchart_card(styles, usable_w))
            idx += 1
            continue

        # Contract JSON placeholder comment
        marker_match = re.match(r"^<!--\s*(CONTRACT_[123]_JSON)\s*-->$", stripped)
        if marker_match:
            marker = marker_match.group(1)
            story.append(
                make_contract_json_card(marker, contracts[marker], styles, usable_w)
            )
            idx += 1
            continue

        # Section Heading (##)
        if stripped.startswith("## "):
            story.append(CondPageBreak(36 * mm))
            story.append(Spacer(1, 5))
            story.append(
                KeepTogether(
                    [
                        make_section_heading(stripped[3:].strip(), styles, usable_w),
                        Spacer(1, 4),
                    ]
                )
            )
            idx += 1
            continue

        # Markdown Table
        if stripped.startswith("|") and idx + 1 < total and _is_md_table_separator(lines[idx + 1]):
            table_rows: list[list[str]] = [_split_md_table_row(stripped)]
            idx += 2
            while idx < total and lines[idx].strip().startswith("|"):
                table_rows.append(_split_md_table_row(lines[idx]))
                idx += 1
            story.append(make_markdown_table(table_rows, styles, usable_w))
            story.append(Spacer(1, 6))
            continue

        # Callout block (> ...)
        if stripped.startswith("> "):
            callout_lines: list[str] = []
            while idx < total and lines[idx].strip().startswith("> "):
                callout_lines.append(lines[idx].strip()[2:].strip())
                idx += 1
            story.append(make_callout(callout_lines, styles, usable_w))
            story.append(Spacer(1, 6))
            continue

        # Indented sub-bullet
        if raw.startswith("  - ") or raw.startswith("    - "):
            content = stripped[2:].strip()
            story.append(
                Paragraph(f"◦  {inline_md_to_rl_xml(content)}", styles["sub_bullet"])
            )
            idx += 1
            continue

        # Top-level bullet
        if stripped.startswith("- "):
            content = stripped[2:].strip()
            story.append(
                Paragraph(f"•  {inline_md_to_rl_xml(content)}", styles["bullet"])
            )
            idx += 1
            continue

        # Numbered item
        num_match = re.match(r"^(\d+\.)\s+(.*)$", stripped)
        if num_match:
            num_label, rest = num_match.group(1), num_match.group(2)
            story.append(
                Paragraph(
                    f"<b>{_xml_escape(num_label)}</b> {inline_md_to_rl_xml(rest)}",
                    styles["bullet"],
                )
            )
            idx += 1
            continue

        # Plain paragraph (collect contiguous lines)
        para_lines = [stripped]
        idx += 1
        while idx < total:
            nxt = lines[idx].strip()
            if (
                not nxt
                or nxt.startswith(("## ", "|", "> ", "- ", "<!--"))
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            idx += 1
        story.append(Paragraph(inline_md_to_rl_xml(" ".join(para_lines)), styles["body"]))

    return story


def build_report_v3_pdf(
    *,
    repo_root: Path = REPO_ROOT,
    content_md: Path = DEFAULT_CONTENT_MD,
    output_pdf: Path = DEFAULT_OUTPUT_PDF,
) -> Path:
    """Validate 3 v1.1.0 JSON contracts and render Report v3 PDF deterministically."""
    contracts = load_and_validate_contracts(repo_root)
    fonts = register_vietnamese_unicode_fonts()
    styles = build_styles()

    md_text = content_md.read_text(encoding="utf-8")
    left_margin = 14 * mm
    right_margin = 14 * mm
    top_margin = 14 * mm
    bottom_margin = 18 * mm
    usable_w = A4[0] - left_margin - right_margin

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_pdf),
        pagesize=A4,
        leftMargin=left_margin,
        rightMargin=right_margin,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        title="EMLP-P05 Báo Cáo Thống Nhất & Phân Công 2 Thành Viên (v3)",
        author="Lê Nguyễn Anh Nhân & Nguyễn Tấn Châu",
        subject="EMLP-P05 Phase 0.5 SSOT v3 & 3 JSON Schema v1.1.0",
    )
    story = build_story_from_markdown(md_text, contracts, styles, usable_w)
    doc.build(story, canvasmaker=NumberedCanvas)
    print(
        f"[PASS] Built '{output_pdf.relative_to(repo_root)}' "
        f"(sans='{Path(fonts['sans']).name}', mono='{Path(fonts['mono']).name}', "
        "validated_contracts=3)"
    )
    return output_pdf


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build EMLP-P05 Report v3 PDF with Draft 2020-12 v1.1.0 validation gate."
    )
    parser.add_argument(
        "--content",
        type=Path,
        default=DEFAULT_CONTENT_MD,
        help="Path to report_v3_content.md",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUTPUT_PDF,
        help="Output PDF path",
    )
    args = parser.parse_args(argv)
    build_report_v3_pdf(
        repo_root=REPO_ROOT,
        content_md=args.content.resolve(),
        output_pdf=args.out.resolve(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
