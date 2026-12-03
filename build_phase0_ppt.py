"""Generate the CHRIST University Phase-0 PowerPoint deck from verified Phase-0 data."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import fitz  # PyMuPDF
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
PDF_PATH = Path(
    r"C:\Users\admin\.t3\userdata\attachments\4dfaf53d-c675-4035-ab6d-ac05456685e9-ef3bab06-c1a3-4c9a-beac-ba1e5b5ab831-pdf.pdf"
)
ASSETS_DIR = ROOT / "results" / "ppt_assets"
OUT_PPTX = ROOT / "Phase0_Final_Year_Project_Ananiah_2362031.pptx"

CHRIST_BLUE = RGBColor(0x0D, 0x52, 0x93)
DARK_BLUE = RGBColor(0x09, 0x3A, 0x6B)
LIGHT_BLUE_BG = RGBColor(0xEE, 0xF4, 0xFA)
ALT_ROW_BG = RGBColor(0xF7, 0xFA, 0xFD)
BORDER_GRAY = RGBColor(0xB8, 0xC7, 0xD9)
TEXT_DARK = RGBColor(0x11, 0x18, 0x27)
TEXT_MUTED = RGBColor(0x47, 0x55, 0x69)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN_ACCENT = RGBColor(0x15, 0x80, 0x3D)
RED_ACCENT = RGBColor(0xB9, 0x1C, 0x1C)

FONT_SERIF = "Times New Roman"


def extract_template_assets() -> tuple[Path, Path, tuple[int, int, int]]:
    """Extract high-DPI Page-1 header (with official logo/wave) and footer from template PDF."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(PDF_PATH)
    page1 = doc[0]
    pix = page1.get_pixmap(dpi=300)
    full_img_path = ASSETS_DIR / "template_p1.png"
    pix.save(str(full_img_path))

    img = Image.open(full_img_path)
    w, h = img.size

    # Sample exact CHRIST blue from top-left header
    sampled_rgb = img.getpixel((int(w * 0.1), int(h * 0.08)))[:3]

    # Crop Page 1 header (top 22.8% captures full blue banner + curved double blue line)
    header_crop = img.crop((0, 0, w, int(h * 0.228)))
    header_path = ASSETS_DIR / "p1_header.png"
    header_crop.save(header_path)

    # Crop Page 1 footer (bottom 15.2% captures rounded blue MISSION/VISION/CORE VALUES bar)
    footer_crop = img.crop((0, int(h * 0.852), w, h))
    footer_path = ASSETS_DIR / "p1_footer.png"
    footer_crop.save(footer_path)

    doc.close()
    return header_path, footer_path, sampled_rgb


def load_phase0_metrics() -> tuple[dict, dict]:
    """Load real Phase-0 benchmark numbers from results CSV and JSON."""
    csv_path = ROOT / "results" / "compaction_benchmark.csv"
    rows = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(row)

    n = len(rows)
    avg_raw = sum(int(r["raw_chars"]) for r in rows) / n
    avg_base = sum(int(r["baseline_clip900_chars"]) for r in rows) / n
    avg_comp = sum(int(r["compactor_chars"]) for r in rows) / n
    avg_red = sum(float(r["pct_reduction_vs_raw"]) for r in rows) / n
    base_assert = 100.0 * sum(int(r["baseline_preserves_assertion"]) for r in rows) / n
    comp_assert = 100.0 * sum(int(r["compactor_preserves_assertion"]) for r in rows) / n
    base_fail = 100.0 * sum(int(r["baseline_preserves_failed_summary"]) for r in rows) / n
    comp_fail = 100.0 * sum(int(r["compactor_preserves_failed_summary"]) for r in rows) / n

    comp_stats = {
        "n": n,
        "avg_raw": avg_raw,
        "avg_base": avg_base,
        "avg_comp": avg_comp,
        "avg_red": avg_red,
        "base_assert": base_assert,
        "comp_assert": comp_assert,
        "base_fail": base_fail,
        "comp_fail": comp_fail,
    }

    stress_path = ROOT / "results" / "offline_stress_summary.json"
    stress_data = json.loads(stress_path.read_text(encoding="utf-8"))
    return comp_stats, stress_data


def generate_charts(comp_stats: dict, stress_data: dict, blue_hex: str) -> tuple[Path, Path]:
    """Create crisp matplotlib charts for the Preliminary Phase-0 Results slide."""
    plt.rcParams["font.family"] = "DejaVu Serif"

    # Chart 1: Real pytest Compaction Benchmark (20 tasks)
    fig, ax = plt.subplots(figsize=(4.6, 3.0), dpi=260)
    labels = ["FAILED IDs\nPreserved", "AssertionError\nDiffs Kept", "Log Size\nReduction"]
    base_vals = [comp_stats["base_fail"], comp_stats["base_assert"], 0.0]
    comp_vals = [comp_stats["comp_fail"], comp_stats["comp_assert"], comp_stats["avg_red"]]

    x = [0, 1, 2]
    width = 0.34
    bars1 = ax.bar(
        [i - width / 2 for i in x],
        base_vals,
        width,
        label="Baseline clip(900)",
        color="#94A3B8",
        edgecolor="#475569",
        linewidth=0.7,
    )
    bars2 = ax.bar(
        [i + width / 2 for i in x],
        comp_vals,
        width,
        label="Our ErrorCompactor",
        color=blue_hex,
        edgecolor="#083358",
        linewidth=0.7,
    )

    ax.set_ylabel("Percentage (%)", fontsize=9, fontweight="bold", color="#1E293B")
    ax.set_title(
        "Exp A: Real pytest Logs (20 Buggy Tasks)",
        fontsize=9.5,
        fontweight="bold",
        color="#0F172A",
        pad=24,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5, color="#1E293B")
    ax.set_ylim(0, 118)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(
        fontsize=8,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.15),
        ncol=2,
        frameon=False,
    )

    for b, lbl_zero in zip(bars1, ["100%", "0%", "N/A"]):
        h = b.get_height()
        txt = lbl_zero if lbl_zero == "N/A" else f"{h:.0f}%"
        ax.text(
            b.get_x() + b.get_width() / 2,
            h + 2.5,
            txt,
            ha="center",
            va="bottom",
            fontsize=8,
            fontweight="bold",
            color="#B91C1C" if txt == "0%" else "#475569",
        )
    for b in bars2:
        h = b.get_height()
        ax.text(
            b.get_x() + b.get_width() / 2,
            h + 2.5,
            f"{h:.1f}%" if h < 99.9 else "100%",
            ha="center",
            va="bottom",
            fontsize=8,
            fontweight="bold",
            color="#0D5293",
        )

    plt.tight_layout()
    chart1_path = ASSETS_DIR / "chart_compaction.png"
    fig.savefig(chart1_path, dpi=260, facecolor="white")
    plt.close(fig)

    # Chart 2: Offline Stress Verification (6 scenarios x 5 modes)
    by_mode = stress_data["by_mode"]
    modes = ["baseline", "compactor", "loop_breaker", "test_guard", "full"]
    mode_labels = ["Baseline", "+Compactor", "+Loop\nBreaker", "+Test\nGuard", "Full\nHarness"]
    pass_rates = [by_mode[m]["pass_rate_pct"] for m in modes]
    colors = ["#CBD5E1", "#60A5FA", "#3B82F6", "#2563EB", blue_hex]

    fig, ax = plt.subplots(figsize=(4.6, 3.0), dpi=260)
    bars = ax.bar(mode_labels, pass_rates, color=colors, edgecolor="#1E3A5F", linewidth=0.7, width=0.55)
    ax.set_ylabel("Stress Checks Passed (%)", fontsize=9, fontweight="bold", color="#1E293B")
    ax.set_title(
        "Exp B: Offline Stress Checks (6 Scenarios)\n(Harness Verification — Not Live-Model Solve Rate)",
        fontsize=8.6,
        fontweight="bold",
        color="#0F172A",
        pad=10,
    )
    ax.set_ylim(0, 122)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="x", labelsize=8)

    for b, m in zip(bars, modes):
        h = b.get_height()
        p = by_mode[m]["passed"]
        t = by_mode[m]["total"]
        ax.text(
            b.get_x() + b.get_width() / 2,
            h + 2.5,
            f"{h:.0f}%\n({p}/{t})",
            ha="center",
            va="bottom",
            fontsize=7.8,
            fontweight="bold",
            color="#0F172A",
        )

    plt.tight_layout()
    chart2_path = ASSETS_DIR / "chart_stress.png"
    fig.savefig(chart2_path, dpi=260, facecolor="white")
    plt.close(fig)

    return chart1_path, chart2_path


def add_content_chrome(slide, blue_rgb: RGBColor, title_text: str | None = None) -> None:
    """Apply the official CHRIST University content-slide top bar, badge, and bottom footer."""
    # Top blue strip
    top_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(10), Inches(0.42))
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = blue_rgb
    top_bar.line.fill.background()

    # Top-right rounded badge ("CHRIST / Deemed to be University")
    badge = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.55), Inches(0.04), Inches(2.45), Inches(0.64)
    )
    badge.adjustments[0] = 0.25
    badge.fill.solid()
    badge.fill.fore_color.rgb = blue_rgb
    badge.line.fill.background()

    # Cover right rounded corners so it sits flush with slide right edge
    right_cap = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(9.75), Inches(0.04), Inches(0.25), Inches(0.64)
    )
    right_cap.fill.solid()
    right_cap.fill.fore_color.rgb = blue_rgb
    right_cap.line.fill.background()

    # Badge text (properly centered, never clipped)
    tb_badge = slide.shapes.add_textbox(Inches(7.60), Inches(0.06), Inches(2.32), Inches(0.58))
    tf_b = tb_badge.text_frame
    tf_b.word_wrap = True
    tf_b.margin_left = tf_b.margin_right = tf_b.margin_top = tf_b.margin_bottom = Pt(1)
    p1 = tf_b.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    r1 = p1.add_run()
    r1.text = "CHRIST"
    r1.font.name = FONT_SERIF
    r1.font.size = Pt(15)
    r1.font.bold = True
    r1.font.color.rgb = WHITE

    p2 = tf_b.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run()
    r2.text = "Deemed to be University"
    r2.font.name = FONT_SERIF
    r2.font.size = Pt(10.5)
    r2.font.color.rgb = WHITE

    # Bottom footer bar ("Excellence and Service")
    footer = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0), Inches(6.92), Inches(10), Inches(0.65))
    footer.adjustments[0] = 0.2
    footer.fill.solid()
    footer.fill.fore_color.rgb = blue_rgb
    footer.line.fill.background()

    tb_f = slide.shapes.add_textbox(Inches(0), Inches(6.98), Inches(10), Inches(0.45))
    tf_f = tb_f.text_frame
    pf = tf_f.paragraphs[0]
    pf.alignment = PP_ALIGN.CENTER
    rf = pf.add_run()
    rf.text = "Excellence and Service"
    rf.font.name = FONT_SERIF
    rf.font.size = Pt(15)
    rf.font.color.rgb = WHITE

    if title_text:
        tb_t = slide.shapes.add_textbox(Inches(0.65), Inches(0.75), Inches(7.2), Inches(0.65))
        tf_t = tb_t.text_frame
        tf_t.word_wrap = True
        pt = tf_t.paragraphs[0]
        rt = pt.add_run()
        rt.text = title_text
        rt.font.name = FONT_SERIF
        rt.font.size = Pt(28)
        rt.font.bold = True
        rt.font.color.rgb = RGBColor(0x00, 0x00, 0x00)


def add_bullets(
    slide,
    items: list[tuple[str, str]],
    left: float = 0.85,
    top: float = 1.65,
    width: float = 8.45,
    height: float = 4.9,
    font_size: int = 18,
    space_after: int = 12,
    numbered: bool = False,
) -> None:
    """Add clean Times New Roman bullets (bold lead-in + regular text)."""
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18
        prefix = f"{idx + 1}. " if numbered else "•  "
        r_pre = p.add_run()
        r_pre.text = prefix
        r_pre.font.name = FONT_SERIF
        r_pre.font.size = Pt(font_size)
        r_pre.font.bold = True
        r_pre.font.color.rgb = CHRIST_BLUE if numbered else TEXT_DARK

        if lead:
            r_lead = p.add_run()
            r_lead.text = lead
            r_lead.font.name = FONT_SERIF
            r_lead.font.size = Pt(font_size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = TEXT_DARK

        if body:
            r_body = p.add_run()
            r_body.text = body
            r_body.font.name = FONT_SERIF
            r_body.font.size = Pt(font_size)
            r_body.font.color.rgb = TEXT_DARK


def style_cell(
    cell,
    text: str,
    font_size: int = 13,
    bold: bool = False,
    color: RGBColor = TEXT_DARK,
    bg: RGBColor | None = None,
    align=PP_ALIGN.LEFT,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.10)
    cell.margin_right = Inches(0.10)
    cell.margin_top = Inches(0.06)
    cell.margin_bottom = Inches(0.06)
    if bg is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = bg
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = 1.1
    r = p.add_run()
    r.text = text
    r.font.name = FONT_SERIF
    r.font.size = Pt(font_size)
    r.font.bold = bold
    r.font.color.rgb = color


def add_lit_survey_card_slide(slide, blue_rgb: RGBColor, paper: dict) -> None:
    """Create a Literature Survey slide matching the exact CHRIST template 5-row table format."""
    add_content_chrome(slide, blue_rgb, "Literature Survey")

    # 6 rows x 4 cols: Row 0 = labels (No | Authors | Year | Title), Row 1 = paper metadata,
    # Rows 2-5 = Key Points, Gaps/Scope of future work, Inheritance, Publisher/Paper/View
    table_shape = slide.shapes.add_table(6, 4, Inches(0.55), Inches(1.50), Inches(8.90), Inches(4.85))
    table = table_shape.table
    table.columns[0].width = Inches(0.65)
    table.columns[1].width = Inches(2.15)
    table.columns[2].width = Inches(0.85)
    table.columns[3].width = Inches(5.25)

    headers = ["No", "Authors", "Year", "Title"]
    for c_idx, h_text in enumerate(headers):
        style_cell(
            table.cell(0, c_idx),
            h_text,
            font_size=14,
            bold=True,
            color=WHITE,
            bg=blue_rgb,
            align=PP_ALIGN.CENTER,
        )

    meta_vals = [paper["no"], paper["authors"], paper["year"], paper["title"]]
    for c_idx, val in enumerate(meta_vals):
        style_cell(
            table.cell(1, c_idx),
            val,
            font_size=13.5,
            bold=(c_idx in (0, 3)),
            color=TEXT_DARK,
            bg=LIGHT_BLUE_BG,
            align=PP_ALIGN.CENTER if c_idx in (0, 2) else PP_ALIGN.LEFT,
        )

    detail_rows = [
        ("Key Points", paper["key_points"]),
        ("Gaps / Scope of Future Work", paper["gaps"]),
        ("Inheritance", paper["inheritance"]),
        ("Publisher / Venue", paper["publisher"]),
    ]
    for offset, (label, content) in enumerate(detail_rows):
        row_idx = 2 + offset
        # Merge cols 0-1 for label and cols 2-3 for content (matching original CHRIST template)
        lbl_cell = table.cell(row_idx, 0)
        lbl_cell.merge(table.cell(row_idx, 1))
        val_cell = table.cell(row_idx, 2)
        val_cell.merge(table.cell(row_idx, 3))

        style_cell(lbl_cell, label, font_size=13.5, bold=True, color=WHITE, bg=blue_rgb, align=PP_ALIGN.LEFT)
        style_cell(
            val_cell,
            content,
            font_size=13.5,
            bold=False,
            color=TEXT_DARK,
            bg=WHITE if offset % 2 == 0 else ALT_ROW_BG,
            align=PP_ALIGN.LEFT,
        )


def build_presentation() -> Path:
    header_path, footer_path, sampled_rgb = extract_template_assets()
    blue_rgb = RGBColor(*sampled_rgb)
    blue_hex = f"#{sampled_rgb[0]:02X}{sampled_rgb[1]:02X}{sampled_rgb[2]:02X}"

    comp_stats, stress_data = load_phase0_metrics()
    chart1_path, chart2_path = generate_charts(comp_stats, stress_data, blue_hex)

    prs = Presentation()
    # Exact 4:3 dimensions matching Finalyrproject.pptx.pdf
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ------------------------------------------------------------------
    # SLIDE 1: TITLE SLIDE (ONLY Ananiah's details on Page 1)
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank_layout)
    s1.shapes.add_picture(str(header_path), Inches(0), Inches(0), width=Inches(10))
    s1.shapes.add_picture(str(footer_path), Inches(0), Inches(6.36), width=Inches(10))

    # Project Title
    tb_title = s1.shapes.add_textbox(Inches(0.55), Inches(1.92), Inches(8.90), Inches(1.50))
    tf = tb_title.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.line_spacing = 1.15
    r = p.add_run()
    r.text = (
        "Breaking Failure Loops in Lightweight AI Coding Agents:\n"
        "Error-Aware Context Compaction, Automatic Rollback,\n"
        "and Test-Integrity Guardrails"
    )
    r.font.name = FONT_SERIF
    r.font.size = Pt(22)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    # ONLY user's details (Ananiah Biju Jacob - 2362031)
    tb_student = s1.shapes.add_textbox(Inches(1.0), Inches(3.72), Inches(8.0), Inches(0.65))
    tf_s = tb_student.text_frame
    tf_s.word_wrap = True
    ps = tf_s.paragraphs[0]
    ps.alignment = PP_ALIGN.CENTER
    rs = ps.add_run()
    rs.text = "Ananiah Biju Jacob - 2362031"
    rs.font.name = FONT_SERIF
    rs.font.size = Pt(22)
    rs.font.bold = False
    rs.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    # Guide details (editable placeholder matching original page 1)
    tb_guide = s1.shapes.add_textbox(Inches(1.5), Inches(4.65), Inches(7.0), Inches(1.40))
    tf_g = tb_guide.text_frame
    tf_g.word_wrap = True

    pg1 = tf_g.paragraphs[0]
    pg1.alignment = PP_ALIGN.CENTER
    pg1.space_after = Pt(4)
    rg1 = pg1.add_run()
    rg1.text = "Under the guidance of"
    rg1.font.name = FONT_SERIF
    rg1.font.size = Pt(18)

    pg2 = tf_g.add_paragraph()
    pg2.alignment = PP_ALIGN.CENTER
    pg2.space_after = Pt(2)
    rg2 = pg2.add_run()
    rg2.text = "Logeswaran K"
    rg2.font.name = FONT_SERIF
    rg2.font.size = Pt(25)

    pg3 = tf_g.add_paragraph()
    pg3.alignment = PP_ALIGN.CENTER
    rg3 = pg3.add_run()
    rg3.text = "Assistant Professor, Dept. of AI & DS"
    rg3.font.name = FONT_SERIF
    rg3.font.size = Pt(15.5)

    # Date bottom right (matching original template)
    tb_date = s1.shapes.add_textbox(Inches(7.05), Inches(5.82), Inches(2.45), Inches(0.40))
    pd = tb_date.text_frame.paragraphs[0]
    pd.alignment = PP_ALIGN.RIGHT
    rd = pd.add_run()
    rd.text = "03 December 2026"
    rd.font.name = FONT_SERIF
    rd.font.size = Pt(14)

    # ------------------------------------------------------------------
    # SLIDE 2: CONTENTS
    # ------------------------------------------------------------------
    s2 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s2, blue_rgb, "Contents")
    add_bullets(
        s2,
        [
            ("", "Objective"),
            ("", "Introduction"),
            ("", "Problem Description"),
            ("", "Literature Survey"),
            ("", "Research Gap Identification"),
            ("", "Existing Approach"),
            ("", "Proposed Approach"),
            ("", "Modules Description"),
            ("", "Methodologies to be Used"),
            ("", "Software Stack"),
            ("", "Preliminary Phase-0 Results"),
        ],
        left=1.25,
        top=1.50,
        width=7.5,
        height=5.2,
        font_size=19,
        space_after=6,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDE 3: OBJECTIVES
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s3, blue_rgb, "Objective")
    add_bullets(
        s3,
        [
            (
                "Lightweight Reliability Harness: ",
                "Design and evaluate a modular, model-agnostic harness on top of rasbt/mini-coding-agent (Apache-2.0) that runs cleanly on a standard laptop with zero GPU training.",
            ),
            (
                "Error-Aware Context Compaction: ",
                "Replace blind 900-character head-truncation with a deterministic pytest/traceback parser; retained assertion lines in all 20 benchmark tasks.",
            ),
            (
                "Proactive Loop Breaking & Auto-Rollback: ",
                "Detect repeated edit-test failure loops and A -> B -> A file oscillations using error fingerprints, roll back bad edits, and trigger strategy resets.",
            ),
            (
                "Test-Integrity Guardrails & Benchmark: ",
                "Block autonomous test-file tampering and evaluate all modules via controlled ablation on a reproducible 20-task Python bug-fix suite.",
            ),
        ],
        top=1.65,
        font_size=17.5,
        space_after=14,
    )

    # ------------------------------------------------------------------
    # SLIDE 4: INTRODUCTION
    # ------------------------------------------------------------------
    s4 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s4, blue_rgb, "Introduction")
    add_bullets(
        s4,
        [
            (
                "How AI Coding Agents Work: ",
                "Autonomous coding agents iteratively inspect files, apply edits, run shell tests (pytest), read error output, and refine patches until tests pass.",
            ),
            (
                "Why Small LLMs Fail: ",
                "Compact open and free-tier models (4B-8B parameters) frequently fail not from weak Python syntax, but because the software harness clips key error traces and lets them spin in failure loops.",
            ),
            (
                "Harness Engineering Over Fine-Tuning: ",
                "Improving reliability at the deterministic software layer requires zero GPU compute and transfers immediately across any LLM backend.",
            ),
            (
                "Project Scope: ",
                "Extends the pure Python standard-library rasbt/mini-coding-agent into a fault-tolerant, multi-API, systematically evaluated coding harness.",
            ),
        ],
        top=1.65,
        font_size=17.5,
        space_after=14,
    )

    # ------------------------------------------------------------------
    # SLIDE 5: PROBLEM DESCRIPTION
    # ------------------------------------------------------------------
    s5 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s5, blue_rgb, "Problem Description")
    add_bullets(
        s5,
        [
            (
                "Blind Head-Truncation (mini_coding_agent.py): ",
                "Upstream clips recent tool outputs to the first 900 characters. In verbose pytest logs, headers fill those 900 chars—dropping 100% (20/20) of AssertionError diffs.",
            ),
            (
                "Undetected Edit-Test & Oscillation Loops: ",
                "Baseline only blocks 3 identical consecutive calls; it misses alternating edit -> pytest(same error) loops and A -> B -> A file thrashing without rollback.",
            ),
            (
                "Unchecked Test-File Tampering (Reward Hacking): ",
                "Under automated execution (--approval auto), nothing prevents the agent from weakening or deleting test_*.py assertions to fake passing runs.",
            ),
            (
                "Local-Only Backend & Missing Telemetry: ",
                "Upstream supports only local Ollama with no .env API configuration, no HTTP 429 rate-limit backoff for free tiers, and no token tracking.",
            ),
        ],
        top=1.60,
        font_size=17,
        space_after=13,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDES 6-8: LITERATURE SURVEY (Exact CHRIST University Table Format)
    # ------------------------------------------------------------------
    papers = [
        {
            "no": "1",
            "authors": "Yang et al. (Princeton)",
            "year": "2024",
            "title": "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
            "key_points": (
                "Introduces Agent-Computer Interfaces (ACI), showing that tool design, structured feedback, "
                "and file-editing guardrails strongly improve autonomous bug-fixing accuracy."
            ),
            "gaps": (
                "Relies on heavyweight Docker/Linux containers and expensive frontier models; not designed "
                "for lightweight laptop harnesses or small free-tier LLMs."
            ),
            "inheritance": "Core principle of improving coding agents via deterministic harness/interface design.",
            "publisher": "NeurIPS 2024  |  arXiv:2405.15793",
        },
        {
            "no": "2",
            "authors": "Coherence Collapse & Failure as a Process",
            "year": "2026",
            "title": "Empirical Trajectory Studies of CLI Coding Agents (TRAJEVAL / OpenHands / MiniSWE)",
            "key_points": (
                "Shows capable coding agents often localize the right file early, but collapse mid-trajectory "
                "by thrashing patches and compounding unresolved errors until recovery fails."
            ),
            "gaps": (
                "Diagnostic/analytical studies only; do not provide a lightweight stdlib loop-breaker "
                "with normalized error fingerprinting and automatic snapshot rollback."
            ),
            "inheritance": "Motivates early error-fingerprint detection and automatic file rollback before thrashing.",
            "publisher": "arXiv:2603.24631 & arXiv:2607.09510 (2026)",
        },
        {
            "no": "3",
            "authors": "Sebastian Raschka (Baseline) & CoACT",
            "year": "2026",
            "title": "rasbt/mini-coding-agent (Apache-2.0) & Action-Preserving Observation Compression",
            "key_points": (
                "mini-coding-agent provides a clean 6-component Python stdlib coding agent. CoACT shows "
                "shorter, action-preserving observations improve coding decisions."
            ),
            "gaps": (
                "mini-coding-agent uses blind 900-char head-clipping, naive loop checks, no test guard, "
                "and Ollama-only API; CoACT requires training a neural compressor (GPU-heavy)."
            ),
            "inheritance": "Direct Apache-2.0 codebase baseline extended with training-free traceback compaction.",
            "publisher": "GitHub (rasbt/mini-coding-agent)  |  arXiv:2607.02911 (CoACT)",
        },
    ]

    for paper in papers:
        s_lit = prs.slides.add_slide(blank_layout)
        add_lit_survey_card_slide(s_lit, blue_rgb, paper)

    # SLIDE 9: LITERATURE SURVEY OVERVIEW TABLE (All 6 Verified Works)
    s_lit_sum = prs.slides.add_slide(blank_layout)
    add_content_chrome(s_lit_sum, blue_rgb, "Literature Survey — Summary")
    t_shape = s_lit_sum.shapes.add_table(7, 4, Inches(0.45), Inches(1.48), Inches(9.10), Inches(5.05))
    tbl = t_shape.table
    tbl.columns[0].width = Inches(1.80)
    tbl.columns[1].width = Inches(1.45)
    tbl.columns[2].width = Inches(3.05)
    tbl.columns[3].width = Inches(2.80)

    for ci, htxt in enumerate(["Work / System", "Venue / Year", "Key Contribution", "Limitation Addressed"]):
        style_cell(tbl.cell(0, ci), htxt, font_size=12.5, bold=True, color=WHITE, bg=blue_rgb, align=PP_ALIGN.CENTER)

    summary_rows = [
        ("SWE-agent (Yang et al.)", "NeurIPS 2024\narXiv:2405.15793", "Agent-Computer Interfaces (ACI) boost repair accuracy.", "Heavy Docker/frontier-model setup; not laptop-light."),
        ("Agentless (Xia et al.)", "2024\narXiv:2407.01489", "Structured localize -> repair -> validate pipeline.", "Fixed pipeline; lacks interactive multi-turn loop recovery."),
        ("Coherence Collapse", "2026\narXiv:2603.24631", "Shows agents locate bugs then collapse via patch thrashing.", "Diagnostic study; no drop-in rollback mechanism."),
        ("CoACT", "2026\narXiv:2607.02911", "Action-preserving observation compression for agents.", "Needs trained neural compressor (GPU-heavy)."),
        ("Failure as a Process", "2026\narXiv:2607.09510", "Shows early unresolved errors compound to failure.", "Analytical study; motivates early error fingerprinting."),
        ("mini-coding-agent", "2026\nApache-2.0", "Minimal 6-part Python stdlib coding agent.", "Blind 900-char clip, naive loop check, no test guard."),
    ]
    for ri, row_vals in enumerate(summary_rows, start=1):
        bg = WHITE if ri % 2 == 1 else ALT_ROW_BG
        for ci, val in enumerate(row_vals):
            style_cell(tbl.cell(ri, ci), val, font_size=11.5, bold=(ci == 0), color=TEXT_DARK, bg=bg)

    # ------------------------------------------------------------------
    # SLIDE 10: RESEARCH GAP IDENTIFICATION
    # ------------------------------------------------------------------
    s10 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s10, blue_rgb, "Research Gap Identification")
    add_bullets(
        s10,
        [
            (
                "Training-Free Diagnostic Compaction: ",
                "Current systems either blindly truncate logs (dropping AssertionError diffs) or train GPU-heavy neural compressors. Our deterministic parser retained assertion lines in all 20 benchmark tasks at zero GPU cost.",
            ),
            (
                "Non-Adjacent Loop Detection + Auto-Rollback: ",
                "Trajectory studies show agents thrash and compound broken patches, yet the baseline we studied lacks error-signature tracking, A -> B -> A oscillation detection, and automatic file rollback.",
            ),
            (
                "Runtime Anti-Tampering Protection: ",
                "Autonomous coding loops rarely enforce runtime guardrails separating legitimate bug fixes from weakened test files.",
            ),
            (
                "Zero-GPU Multi-API Evaluation Suite: ",
                "Few reproducible benchmarks run seamlessly on Windows/Linux laptops across both free rate-limited cloud APIs and local Ollama.",
            ),
        ],
        top=1.60,
        font_size=17,
        space_after=13,
    )

    # ------------------------------------------------------------------
    # SLIDE 11: EXISTING APPROACH
    # ------------------------------------------------------------------
    s11 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s11, blue_rgb, "Existing Approach")
    add_bullets(
        s11,
        [
            (
                "Baseline System: ",
                "Upstream rasbt/mini-coding-agent (mini_coding_agent.py) using a single-file Python stdlib agent loop.",
            ),
            (
                "Workflow: ",
                "Prompt -> Ollama /api/generate -> Parse <tool> -> Execute tool -> clip(output, 4000) -> history_text() clips to 900 chars -> Repeat.",
            ),
            (
                "Measured Diagnostic Loss: ",
                "Blind 900-char head-clipping removes 100% (20/20) of E AssertionError lines across our 20-task verbose pytest suite.",
            ),
            (
                "Loop & Integrity Weaknesses: ",
                "repeated_tool_call() ignores alternating edit-test failure loops (0 loops caught) and permits unchecked test-file overwrites (66.7% test integrity in stress checks).",
            ),
        ],
        top=1.65,
        font_size=17.5,
        space_after=14,
    )

    # ------------------------------------------------------------------
    # SLIDE 12: PROPOSED APPROACH (With Clean Vector Architecture Diagram)
    # ------------------------------------------------------------------
    s12 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s12, blue_rgb, "Proposed Approach")

    # Left-side concise explanation
    add_bullets(
        s12,
        [
            ("Drop-in Subclass: ", "EnhancedMiniAgent wraps MiniAgent while keeping 100% upstream compatibility."),
            ("Four Toggleable Modules: ", "Supports controlled ablations (baseline, compactor, loop_breaker, test_guard, full)."),
            ("Zero-GPU & Multi-API: ", "Pure Python stdlib + free Groq / Gemini / OpenRouter / Ollama support with 429 retry."),
        ],
        left=0.55,
        top=1.55,
        width=4.15,
        height=4.8,
        font_size=15.5,
        space_after=14,
    )

    # Right-side clean vertical pipeline diagram
    steps_diag = [
        ("LLM Tool Proposal\n(Groq / Gemini / Ollama + 429 Retry)", LIGHT_BLUE_BG, DARK_BLUE),
        ("1. TestGuard\nBlocks test_*.py tampering & rm -rf", blue_rgb, WHITE),
        ("2. File Snapshot\nSaves pre-edit state in memory", blue_rgb, WHITE),
        ("Execute Tool\n(patch_file / write_file / pytest)", LIGHT_BLUE_BG, DARK_BLUE),
        ("3. ErrorCompactor\nKeeps FAILED + AssertionError + Signature", blue_rgb, WHITE),
        ("4. LoopBreaker\nDetects repeat error / A->B->A -> Rollback", DARK_BLUE, WHITE),
    ]
    box_x, box_w, box_h = 5.05, 4.45, 0.66
    y_start, y_gap = 1.48, 0.85

    for idx, (label, fill_c, txt_c) in enumerate(steps_diag):
        y = y_start + idx * y_gap
        box = s12.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(box_x), Inches(y), Inches(box_w), Inches(box_h))
        box.adjustments[0] = 0.15
        box.fill.solid()
        box.fill.fore_color.rgb = fill_c
        box.line.color.rgb = blue_rgb
        box.line.width = Pt(1.2)
        tf_d = box.text_frame
        tf_d.word_wrap = True
        tf_d.vertical_anchor = MSO_ANCHOR.MIDDLE
        p_d = tf_d.paragraphs[0]
        p_d.alignment = PP_ALIGN.CENTER
        r_d = p_d.add_run()
        r_d.text = label
        r_d.font.name = FONT_SERIF
        r_d.font.size = Pt(11.5)
        r_d.font.bold = True
        r_d.font.color.rgb = txt_c

        if idx < len(steps_diag) - 1:
            arrow = s12.shapes.add_shape(
                MSO_SHAPE.DOWN_ARROW,
                Inches(box_x + box_w / 2 - 0.10),
                Inches(y + box_h + 0.02),
                Inches(0.20),
                Inches(0.15),
            )
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = blue_rgb
            arrow.line.fill.background()

    # ------------------------------------------------------------------
    # SLIDE 13: MODULES DESCRIPTION
    # ------------------------------------------------------------------
    s13 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s13, blue_rgb, "Modules Description")
    add_bullets(
        s13,
        [
            (
                "Multi-Backend API Client (harness/api_client.py): ",
                "Pure-stdlib .env loader, Groq/Gemini/OpenRouter/OpenAI/Ollama client, HTTP 429 exponential backoff, secret redaction ([REDACTED]), and token telemetry.",
            ),
            (
                "Traceback-Aware Error Compactor (harness/error_compactor.py): ",
                "Extracts exit code, FAILED IDs, E AssertionError diffs, and user frames while stripping library noise; emits normalized SHA-1 error signatures.",
            ),
            (
                "Loop Breaker & Snapshot Rollback (harness/loop_breaker.py): ",
                "Tracks pre-edit in-memory snapshots, catches repeated error signatures (threshold=2) and A -> B -> A oscillations, rolls back bad edits, and injects strategy resets.",
            ),
            (
                "Test-Integrity Guard (harness/test_guard.py): ",
                "Blocks file edits and shell tampering on test_*.py, *_test.py, conftest.py, and tests/, plus destructive commands (rm -rf, git reset --hard).",
            ),
            (
                "Evaluation & Ablation Runner (run_eval.py & eval_suite/): ",
                "20 self-contained buggy Python tasks with tamper-proof untouched-test grading, CSV/JSON exports, and HTML visual reporting.",
            ),
        ],
        top=1.50,
        font_size=15.5,
        space_after=10,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDE 14: METHODOLOGIES TO BE USED
    # ------------------------------------------------------------------
    s14 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s14, blue_rgb, "Methodologies to be Used")
    add_bullets(
        s14,
        [
            (
                "Modular Derivative Engineering: ",
                "Subclass baseline MiniAgent so all 18 upstream unit tests remain passing while isolating each new reliability module.",
            ),
            (
                "Controlled 5-Mode Ablation Study: ",
                "Evaluate identical tasks across baseline, compactor, loop_breaker, test_guard, and full modes to measure individual and combined gains.",
            ),
            (
                "20-Task Bug-Fix Benchmark Construction: ",
                "20 realistic Python defects (off-by-one, mutable defaults, intervals, CSV, LRU cache, semver, rate limiter, topo sort, regex, RAG chunker, multi-file logs, etc.).",
            ),
            (
                "Tamper-Proof Ground-Truth Grading: ",
                "Restore original untouched test files inside isolated temp copies before final pytest verification.",
            ),
            (
                "Quantitative Evaluation Metrics: ",
                "Diagnostic Retention (%), Log/Token Reduction (%), Pass@1 Solve Rate (%), Turns to Fix, Loops Caught, Rollbacks, and Guard Blocks.",
            ),
        ],
        top=1.55,
        font_size=16.5,
        space_after=11,
    )

    # ------------------------------------------------------------------
    # SLIDE 15: SOFTWARE STACK
    # ------------------------------------------------------------------
    s15 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s15, blue_rgb, "Software Stack")

    tb_stack = s15.shapes.add_textbox(Inches(0.85), Inches(1.52), Inches(8.4), Inches(5.1))
    tf_st = tb_stack.text_frame
    tf_st.word_wrap = True

    stack_groups = [
        ("Programming Language", ["Python 3.10+ (verified on Python 3.13, Windows)"]),
        (
            "Core Runtime Libraries (Zero Heavy ML / GPU Dependencies)",
            ["100% Python Standard Library (urllib.request, subprocess, re, hashlib, json, csv, pathlib, tempfile)"],
        ),
        (
            "LLM Backends",
            ["Free OpenAI-compatible APIs (Groq llama-3.1-8b-instant, Gemini 2.0 Flash, OpenRouter) & Local Ollama"],
        ),
        ("Testing, Version Control & Reporting", ["pytest (27/27 automated tests passing)", "Git & GitHub (Apache-2.0 derivative)", "CSV / JSON artifacts & Standalone HTML/SVG report"]),
        ("Hardware Requirement", ["Standard Student Laptop / Desktop (CPU-only, no GPU needed)"]),
    ]

    first_p = True
    for heading, sub_items in stack_groups:
        p_h = tf_st.paragraphs[0] if first_p else tf_st.add_paragraph()
        first_p = False
        p_h.space_before = Pt(6)
        p_h.space_after = Pt(2)
        rh = p_h.add_run()
        rh.text = heading
        rh.font.name = FONT_SERIF
        rh.font.size = Pt(16.5)
        rh.font.bold = True
        rh.font.color.rgb = blue_rgb

        for item in sub_items:
            p_i = tf_st.add_paragraph()
            p_i.space_after = Pt(2)
            ri = p_i.add_run()
            ri.text = f"    •  {item}"
            ri.font.name = FONT_SERIF
            ri.font.size = Pt(15)
            ri.font.color.rgb = TEXT_DARK

    # ------------------------------------------------------------------
    # SLIDE 16: PRELIMINARY PHASE-0 RESULTS (Real Reproducible Charts)
    # ------------------------------------------------------------------
    s16 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s16, blue_rgb, "Preliminary Phase-0 Results")

    # Top KPI summary bar
    kpi_items = [
        ("20 / 20", "Real Buggy Tasks\nVerified Failing"),
        ("0/20 -> 20/20", "Assertion Lines Kept\n(20 Benchmark Tasks)"),
        ("-63.9% vs. Raw", "Avg. Log Shrink\n(More Than Baseline Sends)"),
        ("6 / 6", "Offline Stress Checks\n(Not Live-Model Solve Rate)"),
        ("27 / 27", "Automated Unit &\nHarness Tests Pass"),
    ]
    kpi_w = 1.72
    kpi_gap = 0.12
    kpi_x0 = 0.46
    for idx, (val, desc) in enumerate(kpi_items):
        x = kpi_x0 + idx * (kpi_w + kpi_gap)
        card = s16.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.45), Inches(kpi_w), Inches(1.04))
        card.adjustments[0] = 0.15
        card.fill.solid()
        card.fill.fore_color.rgb = LIGHT_BLUE_BG
        card.line.color.rgb = blue_rgb
        card.line.width = Pt(1.0)
        tf_k = card.text_frame
        tf_k.word_wrap = True
        tf_k.vertical_anchor = MSO_ANCHOR.MIDDLE
        pk1 = tf_k.paragraphs[0]
        pk1.alignment = PP_ALIGN.CENTER
        rk1 = pk1.add_run()
        rk1.text = val
        rk1.font.name = FONT_SERIF
        rk1.font.size = Pt(13.5)
        rk1.font.bold = True
        rk1.font.color.rgb = blue_rgb

        pk2 = tf_k.add_paragraph()
        pk2.alignment = PP_ALIGN.CENTER
        rk2 = pk2.add_run()
        rk2.text = desc
        rk2.font.name = FONT_SERIF
        rk2.font.size = Pt(8.5)
        rk2.font.color.rgb = TEXT_DARK

    # Two side-by-side real charts
    s16.shapes.add_picture(str(chart1_path), Inches(0.42), Inches(2.65), width=Inches(4.52))
    s16.shapes.add_picture(str(chart2_path), Inches(5.06), Inches(2.65), width=Inches(4.52))

    # Footnote explaining Phase 0 vs Phase 1 honestly
    tb_fn = s16.shapes.add_textbox(Inches(0.35), Inches(6.22), Inches(9.30), Inches(0.60))
    tf_fn = tb_fn.text_frame
    tf_fn.word_wrap = True
    p_fn = tf_fn.paragraphs[0]
    p_fn.alignment = PP_ALIGN.CENTER
    r_fn = p_fn.add_run()
    r_fn.text = (
        "Exp A: Compactor avg. 1,201.5 chars (-63.9% vs. 3,393.8 raw; more than baseline's 926-char clip) while retaining assertion lines in all 20 tasks. "
        "Exp B is offline harness verification, not a live-model solve rate (Phase 1 runs live LLMs)."
    )
    r_fn.font.name = FONT_SERIF
    r_fn.font.size = Pt(10.5)
    r_fn.font.italic = True
    r_fn.font.color.rgb = TEXT_MUTED

    # ------------------------------------------------------------------
    # SLIDE 17: THANK YOU
    # ------------------------------------------------------------------
    s17 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s17, blue_rgb, None)
    tb_ty = s17.shapes.add_textbox(Inches(1.0), Inches(2.95), Inches(8.0), Inches(1.20))
    p_ty = tb_ty.text_frame.paragraphs[0]
    p_ty.alignment = PP_ALIGN.CENTER
    r_ty = p_ty.add_run()
    r_ty.text = "Thank You"
    r_ty.font.name = FONT_SERIF
    r_ty.font.size = Pt(44)
    r_ty.font.bold = True
    r_ty.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    prs.save(str(OUT_PPTX))
    print(f"Saved presentation to: {OUT_PPTX} ({len(prs.slides)} slides)")
    return OUT_PPTX


if __name__ == "__main__":
    build_presentation()
