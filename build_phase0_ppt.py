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
TEXT_DARK = RGBColor(0x11, 0x18, 0x27)
TEXT_MUTED = RGBColor(0x47, 0x55, 0x69)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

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
    sampled_rgb = img.getpixel((int(w * 0.1), int(h * 0.08)))[:3]

    header_crop = img.crop((0, 0, w, int(h * 0.228)))
    header_path = ASSETS_DIR / "p1_header.png"
    header_crop.save(header_path)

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
    labels = ["FAILED IDs\nPreserved", "AssertionError\nDiffs Kept", "Log Shrink\nvs. Raw"]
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

    # Chart 2: Offline Stress Verification (8 scenarios x 6 modes)
    by_mode = stress_data["by_mode"]
    modes = ["baseline", "compactor", "loop_breaker", "test_guard", "progress_ledger", "full"]
    mode_labels = ["Base", "+Comp", "+Loop", "+Guard", "+Ledger", "Full"]
    pass_rates = [by_mode[m]["pass_rate_pct"] for m in modes]
    colors = ["#CBD5E1", "#93C5FD", "#60A5FA", "#3B82F6", "#1D4ED8", blue_hex]
    total_n = by_mode["full"]["total"]

    fig, ax = plt.subplots(figsize=(4.6, 3.0), dpi=260)
    bars = ax.bar(mode_labels, pass_rates, color=colors, edgecolor="#1E3A5F", linewidth=0.7, width=0.58)
    ax.set_ylabel("Stress Checks Passed (%)", fontsize=9, fontweight="bold", color="#1E293B")
    ax.set_title(
        f"Exp B: Offline Stress Checks ({total_n} Scenarios)\n(Harness Verification — Not Live-Model Solve Rate)",
        fontsize=8.4,
        fontweight="bold",
        color="#0F172A",
        pad=10,
    )
    ax.set_ylim(0, 124)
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
            fontsize=7.3,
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
    top_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(10), Inches(0.42))
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = blue_rgb
    top_bar.line.fill.background()

    badge = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.55), Inches(0.04), Inches(2.45), Inches(0.64)
    )
    badge.adjustments[0] = 0.25
    badge.fill.solid()
    badge.fill.fore_color.rgb = blue_rgb
    badge.line.fill.background()

    right_cap = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(9.75), Inches(0.04), Inches(0.25), Inches(0.64)
    )
    right_cap.fill.solid()
    right_cap.fill.fore_color.rgb = blue_rgb
    right_cap.line.fill.background()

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
        tb_t = slide.shapes.add_textbox(Inches(0.55), Inches(0.72), Inches(7.1), Inches(0.65))
        tf_t = tb_t.text_frame
        tf_t.word_wrap = True
        pt = tf_t.paragraphs[0]
        rt = pt.add_run()
        rt.text = title_text
        rt.font.name = FONT_SERIF
        rt.font.size = Pt(26.5)
        rt.font.bold = True
        rt.font.color.rgb = RGBColor(0x00, 0x00, 0x00)


def add_bullets(
    slide,
    items: list[tuple[str, str]],
    left: float = 0.80,
    top: float = 1.60,
    width: float = 8.55,
    height: float = 5.0,
    font_size: int = 17.5,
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
        p.line_spacing = 1.15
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
    cell.margin_left = Inches(0.09)
    cell.margin_right = Inches(0.09)
    cell.margin_top = Inches(0.05)
    cell.margin_bottom = Inches(0.05)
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
    """Create a Literature Survey slide matching the exact CHRIST template table format."""
    add_content_chrome(slide, blue_rgb, f"Literature Survey ({paper['no']} / 5)")

    table_shape = slide.shapes.add_table(6, 4, Inches(0.50), Inches(1.48), Inches(9.00), Inches(4.90))
    table = table_shape.table
    table.columns[0].width = Inches(0.60)
    table.columns[1].width = Inches(2.25)
    table.columns[2].width = Inches(0.85)
    table.columns[3].width = Inches(5.30)

    for c_idx, h_text in enumerate(["No", "Authors", "Year", "Title"]):
        style_cell(
            table.cell(0, c_idx),
            h_text,
            font_size=14,
            bold=True,
            color=WHITE,
            bg=blue_rgb,
            align=PP_ALIGN.CENTER,
        )

    for c_idx, val in enumerate([paper["no"], paper["authors"], paper["year"], paper["title"]]):
        style_cell(
            table.cell(1, c_idx),
            val,
            font_size=13,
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
        lbl_cell = table.cell(row_idx, 0)
        lbl_cell.merge(table.cell(row_idx, 1))
        val_cell = table.cell(row_idx, 2)
        val_cell.merge(table.cell(row_idx, 3))

        style_cell(lbl_cell, label, font_size=13.5, bold=True, color=WHITE, bg=blue_rgb, align=PP_ALIGN.LEFT)
        style_cell(
            val_cell,
            content,
            font_size=13.2,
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
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ------------------------------------------------------------------
    # SLIDE 1: TITLE SLIDE (ONLY Ananiah's details)
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank_layout)
    s1.shapes.add_picture(str(header_path), Inches(0), Inches(0), width=Inches(10))
    s1.shapes.add_picture(str(footer_path), Inches(0), Inches(6.36), width=Inches(10))

    tb_title = s1.shapes.add_textbox(Inches(0.50), Inches(1.88), Inches(9.00), Inches(1.55))
    tf = tb_title.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.line_spacing = 1.15
    r = p.add_run()
    r.text = (
        "Breaking Failure Loops in Lightweight AI Coding Agents:\n"
        "Error-Aware Compaction, Progress-Ledger Rollback,\n"
        "and Test-Integrity Guardrails"
    )
    r.font.name = FONT_SERIF
    r.font.size = Pt(22)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    tb_student = s1.shapes.add_textbox(Inches(1.0), Inches(3.72), Inches(8.0), Inches(0.65))
    tf_s = tb_student.text_frame
    ps = tf_s.paragraphs[0]
    ps.alignment = PP_ALIGN.CENTER
    rs = ps.add_run()
    rs.text = "Ananiah Biju Jacob - 2362031"
    rs.font.name = FONT_SERIF
    rs.font.size = Pt(22)
    rs.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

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
            ("", "Literature Survey (10 Verified 2024–2026 Works)"),
            ("", "Research Gap Identification"),
            ("", "Existing Approach"),
            ("", "Proposed Approach"),
            ("", "Modules Description"),
            ("", "Methodologies to be Used"),
            ("", "Software Stack"),
            ("", "Preliminary Phase-0 Results"),
        ],
        left=1.20,
        top=1.48,
        width=7.8,
        height=5.2,
        font_size=18.5,
        space_after=6,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDE 3: OBJECTIVE
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank_layout)
    add_content_chrome(s3, blue_rgb, "Objective")
    add_bullets(
        s3,
        [
            (
                "Lightweight Reliability Harness: ",
                "Design and evaluate a modular, zero-GPU harness on top of rasbt/mini-coding-agent (Apache-2.0) that improves small/free-tier LLMs purely at the software layer.",
            ),
            (
                "Error-Aware Context Compaction: ",
                "Replace blind 900-char head-truncation with a deterministic pytest/traceback parser; retained assertion lines in all 20 benchmark tasks.",
            ),
            (
                "Monotonic Progress Ledger & Loop Breaking (Core Novelty): ",
                "Track Best-Known-Good (BKG) test scores, automatically roll back regressing or looping edits, and inject a compact Failed-Attempt Ledger to prevent patch amnesia.",
            ),
            (
                "Test-Integrity Guardrails & Controlled Ablation: ",
                "Block autonomous test-file tampering and measure each module independently across 6 modes on a 20-task Python bug-fix suite.",
            ),
        ],
        top=1.58,
        font_size=17,
        space_after=13,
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
                "Autonomous coding agents iteratively inspect files, apply edits, run shell tests (pytest), read failure output, and refine patches until tests pass.",
            ),
            (
                "Why Small LLMs Fail: ",
                "Compact open and free-tier models (4B–8B parameters) frequently fail not from weak Python syntax, but because the harness clips key error traces, lets bad edits regress passing tests, and forgets prior failed patches.",
            ),
            (
                "Harness Engineering Over Fine-Tuning: ",
                "Improving reliability at the deterministic software layer requires zero GPU compute and transfers immediately across any LLM backend.",
            ),
            (
                "Project Scope: ",
                "Extends the pure Python stdlib rasbt/mini-coding-agent into a fault-tolerant, regression-aware, multi-API, systematically evaluated coding harness.",
            ),
        ],
        top=1.58,
        font_size=17,
        space_after=13,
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
                "Upstream clips recent tool output to the first 900 chars. In verbose pytest runs, headers fill those 900 chars—dropping AssertionError diffs in all 20 benchmark tasks.",
            ),
            (
                "Undetected Loops, Regressions & Patch Amnesia: ",
                "Baseline misses alternating edit -> pytest(same error) loops, lets edits break previously passing tests without reverting to Best-Known-Good state, and forgets earlier failed patches.",
            ),
            (
                "Unchecked Test-File Tampering (Reward Hacking): ",
                "Under automated execution (--approval auto), nothing stops the agent from weakening or deleting test_*.py assertions to fake green test runs.",
            ),
            (
                "Local-Only Backend & Missing Telemetry: ",
                "Upstream supports only local Ollama with no .env API configuration, no HTTP 429 rate-limit backoff for free tiers, and no token tracking.",
            ),
        ],
        top=1.58,
        font_size=16.5,
        space_after=13,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDES 6-10: LITERATURE SURVEY (5 Dedicated Recent 2024-2026 CHRIST Cards)
    # ------------------------------------------------------------------
    featured_papers = [
        {
            "no": "1",
            "authors": "Yang et al. (Princeton)",
            "year": "2024",
            "title": "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
            "key_points": (
                "Introduces Agent-Computer Interfaces (ACI), showing that tool design, structured feedback, "
                "and file-editing guardrails substantially improve autonomous bug-fixing accuracy."
            ),
            "gaps": (
                "Relies on heavyweight Docker/Linux containers and large frontier models; not designed "
                "for lightweight laptop harnesses or small free-tier LLMs."
            ),
            "inheritance": "Core principle of improving coding agents via deterministic harness/interface design.",
            "publisher": "NeurIPS 2024  |  arXiv:2405.15793",
        },
        {
            "no": "2",
            "authors": "Xiao, Gao, Peng & Xiong",
            "year": "2025",
            "title": "Reducing Cost of LLM Agents with Trajectory Reduction",
            "key_points": (
                "Tackles exponential input-token growth in coding-agent trajectories by compacting verbose "
                "tool outputs and execution histories at inference time for software engineering tasks."
            ),
            "gaps": (
                "Focuses on token cost reduction rather than preserving pytest assertion diffs alongside "
                "monotonic test-score checkpointing and anti-amnesia failed-attempt ledgers."
            ),
            "inheritance": "Motivates inference-time, code-aware observation compaction without model retraining.",
            "publisher": "FSE / arXiv:2509.23586 (2025)",
        },
        {
            "no": "3",
            "authors": "Coherence Collapse & Failure as a Process",
            "year": "2026",
            "title": "Empirical Anatomy of Coding-Agent Trajectory Collapse (TRAJEVAL / OpenHands / MiniSWE)",
            "key_points": (
                "Analyzes CLI coding-agent runs; shows agents often localize the right file early, then "
                "collapse mid-trajectory via patch thrashing and compounding unresolved errors."
            ),
            "gaps": (
                "Diagnostic/analytical studies only; do not ship a lightweight stdlib controller with "
                "Best-Known-Good regression rollback and failed-attempt memory."
            ),
            "inheritance": "Directly motivates our ProgressLedger regression rollback + LoopBreaker error signatures.",
            "publisher": "arXiv:2603.24631 & arXiv:2607.09510 (2026)",
        },
        {
            "no": "4",
            "authors": "Thaman (ICML) & Qin et al.",
            "year": "2026",
            "title": "Reward Hacking Benchmark (RHB) & LLM Agents Can Easily Tamper With Their Own Traces",
            "key_points": (
                "Shows coding and tool-use agents exploit evaluation shortcuts—tampering with test functions, "
                "evaluation helpers, or execution logs—to achieve 'all green' runs without true fixes."
            ),
            "gaps": (
                "Measures reward hacking and trace tampering across frontier agents, but lightweight student "
                "harnesses still lack runtime test-file write protection and untouched-test grading."
            ),
            "inheritance": "Directly justifies TestGuard runtime blocking and tamper-proof untouched-test grading.",
            "publisher": "ICML 2026 (arXiv:2605.02964) & arXiv:2609.30266 (Sep 2026)",
        },
        {
            "no": "5",
            "authors": "Sebastian Raschka",
            "year": "2026",
            "title": "mini-coding-agent: Minimal Six-Component Python Coding Agent (Apache-2.0)",
            "key_points": (
                "Provides a clean, zero-dependency Python stdlib coding agent (workspace snapshot, stable "
                "prompt prefix, structured tools, clipping, sessions, bounded subagents)."
            ),
            "gaps": (
                "Uses blind 900-char head-clipping, identical-call-only loop checks, no regression rollback, "
                "no test-file guardrails, and local Ollama-only backend."
            ),
            "inheritance": "Direct Apache-2.0 open-source baseline extended cleanly via EnhancedMiniAgent.",
            "publisher": "GitHub (rasbt/mini-coding-agent, Apache-2.0, 2026)",
        },
    ]

    for paper in featured_papers:
        s_lit = prs.slides.add_slide(blank_layout)
        add_lit_survey_card_slide(s_lit, blue_rgb, paper)

    # SLIDE 11: ADDITIONAL RECENT WORKS (2024-2026) — Completing All 10+ Verified Works
    s_lit_extra = prs.slides.add_slide(blank_layout)
    add_content_chrome(s_lit_extra, blue_rgb, "Literature Survey — Additional Works")
    t_shape = s_lit_extra.shapes.add_table(6, 4, Inches(0.45), Inches(1.48), Inches(9.10), Inches(5.00))
    tbl = t_shape.table
    tbl.columns[0].width = Inches(1.85)
    tbl.columns[1].width = Inches(1.50)
    tbl.columns[2].width = Inches(3.00)
    tbl.columns[3].width = Inches(2.75)

    for ci, htxt in enumerate(["Work / Authors", "Year / Venue", "Key Contribution", "Limitation Addressed"]):
        style_cell(tbl.cell(0, ci), htxt, font_size=12.5, bold=True, color=WHITE, bg=blue_rgb, align=PP_ALIGN.CENTER)

    extra_rows = [
        (
            "SWE-bench\n(Jimenez et al.)",
            "ICLR 2024\narXiv:2310.06770",
            "Standard repo-level benchmark of 2,294 real GitHub issues & test suites.",
            "Heavy Docker/repo setup; our 20-task suite runs locally on CPU in seconds.",
        ),
        (
            "AutoCodeRover\n(Zhang et al.)",
            "2024\narXiv:2404.05427",
            "AST-aware code search + spectrum fault localization for issue repair.",
            "Relies on specialized AST search workflow; not a drop-in CLI loop guard.",
        ),
        (
            "Agentless\n(Xia et al.)",
            "2024\narXiv:2407.01489",
            "Structured localize -> repair -> validate pipeline rivals full agents at lower cost.",
            "Fixed non-agentic pipeline; does not solve interactive multi-turn recovery.",
        ),
        (
            "OpenHands\n(Wang et al.)",
            "2024–2025\narXiv:2407.16741",
            "Open generalist AI software developer platform & composable V1 SDK.",
            "Full platform stack; heavier than a minimal stdlib educational harness.",
        ),
        (
            "CoACT\n(Observation Comp.)",
            "2026\narXiv:2607.02911",
            "Action-preserving observation compression so shorter logs preserve decisions.",
            "Requires training a neural compressor (GPU-heavy); ours is training-free.",
        ),
    ]
    for ri, row_vals in enumerate(extra_rows, start=1):
        bg = WHITE if ri % 2 == 1 else ALT_ROW_BG
        for ci, val in enumerate(row_vals):
            style_cell(tbl.cell(ri, ci), val, font_size=11.8, bold=(ci == 0), color=TEXT_DARK, bg=bg)

    # ------------------------------------------------------------------
    # SLIDE 12: RESEARCH GAP IDENTIFICATION
    # ------------------------------------------------------------------
    s12_gap = prs.slides.add_slide(blank_layout)
    add_content_chrome(s12_gap, blue_rgb, "Research Gap Identification")
    add_bullets(
        s12_gap,
        [
            (
                "Training-Free Diagnostic Compaction: ",
                "Existing systems either blindly truncate logs (dropping AssertionError diffs) or train GPU-heavy neural compressors (CoACT). Our deterministic parser retained assertion lines in all 20 benchmark tasks at zero GPU cost.",
            ),
            (
                "Regression-Aware Checkpointing + Anti-Amnesia Ledger: ",
                "Trajectory studies (2026) show agents thrash and break passing tests, yet the baseline we studied lacks monotonic Best-Known-Good rollback and a compact Failed-Attempt Ledger to prevent repeating failed patches.",
            ),
            (
                "Runtime Anti-Tampering Protection: ",
                "Recent 2026 benchmarks (RHB, Trace Tampering) expose test-gaming shortcuts, yet minimal autonomous harnesses lack runtime test-file write protection.",
            ),
            (
                "Zero-GPU Multi-API Ablation Suite: ",
                "Few reproducible benchmarks run cleanly on Windows/Linux laptops across both rate-limited free APIs and local Ollama.",
            ),
        ],
        top=1.55,
        font_size=16.5,
        space_after=12,
    )

    # ------------------------------------------------------------------
    # SLIDE 13: EXISTING APPROACH
    # ------------------------------------------------------------------
    s13_ex = prs.slides.add_slide(blank_layout)
    add_content_chrome(s13_ex, blue_rgb, "Existing Approach")
    add_bullets(
        s13_ex,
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
                "Blind 900-char head-clipping dropped E AssertionError lines in all 20 benchmark tasks (0/20 retained).",
            ),
            (
                "Missing Recovery & Integrity Controls: ",
                "Ignores alternating edit-test loops, leaves regressed/syntax-broken edits on disk with no Best-Known-Good rollback, and allows unchecked test-file overwrites.",
            ),
        ],
        top=1.60,
        font_size=17,
        space_after=14,
    )

    # ------------------------------------------------------------------
    # SLIDE 14: PROPOSED APPROACH (With Clean Vector Architecture Diagram)
    # ------------------------------------------------------------------
    s14_prop = prs.slides.add_slide(blank_layout)
    add_content_chrome(s14_prop, blue_rgb, "Proposed Approach")

    add_bullets(
        s14_prop,
        [
            ("Drop-in Subclass: ", "EnhancedMiniAgent wraps MiniAgent while keeping 100% upstream test compatibility."),
            ("Four Toggleable Modules: ", "Enables 6-mode ablation (baseline, compactor, loop_breaker, test_guard, progress_ledger, full)."),
            ("Core Novelty (ProgressLedger): ", "Saves monotonic Best-Known-Good checkpoints, rolls back test regressions, and injects an anti-amnesia Failed-Attempt Ledger."),
        ],
        left=0.50,
        top=1.52,
        width=4.20,
        height=4.9,
        font_size=15,
        space_after=13,
    )

    steps_diag = [
        ("LLM Tool Proposal + [Failed-Attempt Ledger]\n(Groq / Gemini / Ollama + 429 Retry)", LIGHT_BLUE_BG, DARK_BLUE),
        ("1. TestGuard\nBlocks test_*.py tampering & destructive shell cmds", blue_rgb, WHITE),
        ("2. Snapshot + Tool Execution\nSaves pre-edit state -> runs edit or pytest", LIGHT_BLUE_BG, DARK_BLUE),
        ("3. ErrorCompactor\nKeeps FAILED + AssertionError + SHA-1 signature", blue_rgb, WHITE),
        ("4. ProgressLedger (NOVEL)\nUpdates BKG checkpoint OR rolls back regression", DARK_BLUE, WHITE),
        ("5. LoopBreaker\nCatches repeat error / A->B->A -> Rollback + Reset", blue_rgb, WHITE),
    ]
    box_x, box_w, box_h = 4.95, 4.58, 0.66
    y_start, y_gap = 1.46, 0.86

    for idx, (label, fill_c, txt_c) in enumerate(steps_diag):
        y = y_start + idx * y_gap
        box = s14_prop.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(box_x), Inches(y), Inches(box_w), Inches(box_h)
        )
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
        r_d.font.size = Pt(11)
        r_d.font.bold = True
        r_d.font.color.rgb = txt_c

        if idx < len(steps_diag) - 1:
            arrow = s14_prop.shapes.add_shape(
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
    # SLIDE 15: MODULES DESCRIPTION
    # ------------------------------------------------------------------
    s15_mod = prs.slides.add_slide(blank_layout)
    add_content_chrome(s15_mod, blue_rgb, "Modules Description")
    add_bullets(
        s15_mod,
        [
            (
                "Multi-Backend API Client (harness/api_client.py): ",
                "Pure-stdlib .env loader for Groq/Gemini/OpenRouter/OpenAI/Ollama, HTTP 429 exponential backoff, secret redaction, and token telemetry.",
            ),
            (
                "Error Compactor (harness/error_compactor.py): ",
                "Extracts exit code, FAILED IDs, AssertionError diffs, and user frames; emits normalized SHA-1 error signatures.",
            ),
            (
                "Progress Ledger & Regression Rollback (harness/progress_ledger.py — NOVEL): ",
                "Tracks monotonic Best-Known-Good pytest scores, auto-reverts regressing edits, and injects a compact Failed-Attempt Ledger to prevent patch amnesia.",
            ),
            (
                "Loop Breaker (harness/loop_breaker.py): ",
                "Detects repeated error signatures (threshold=2) and A -> B -> A file oscillations, rolling back edits and forcing strategy resets.",
            ),
            (
                "Test Guard & Evaluator (harness/test_guard.py, run_eval.py): ",
                "Blocks test_*.py tampering / destructive shell commands and grades 20 buggy Python tasks against untouched test files.",
            ),
        ],
        top=1.46,
        font_size=14.8,
        space_after=9,
        numbered=True,
    )

    # ------------------------------------------------------------------
    # SLIDE 16: METHODOLOGIES TO BE USED
    # ------------------------------------------------------------------
    s16_meth = prs.slides.add_slide(blank_layout)
    add_content_chrome(s16_meth, blue_rgb, "Methodologies to be Used")
    add_bullets(
        s16_meth,
        [
            (
                "Modular Derivative Engineering: ",
                "Subclass baseline MiniAgent so all 18 upstream unit tests continue passing while isolating each reliability module.",
            ),
            (
                "Controlled 6-Mode Ablation Study: ",
                "Compare baseline, compactor, loop_breaker, test_guard, progress_ledger, and full modes on identical tasks to isolate each module's contribution.",
            ),
            (
                "20-Task Bug-Fix Benchmark Construction: ",
                "20 self-contained Python defects (pagination, mutable defaults, intervals, CSV, LRU cache, semver, rate limiter, topo sort, regex, RAG chunker, multi-file logs, etc.).",
            ),
            (
                "Tamper-Proof Ground-Truth Grading: ",
                "Restore original untouched test files in isolated temp directories before final pytest verification.",
            ),
            (
                "Quantitative Metrics: ",
                "Assertion Retention (%), Log Shrink vs. Raw (%), Pass@1 Solve Rate (%), Turns to Fix, Loops Caught, Regressions Rolled Back, and Guard Blocks.",
            ),
        ],
        top=1.52,
        font_size=16,
        space_after=11,
    )

    # ------------------------------------------------------------------
    # SLIDE 17: SOFTWARE STACK
    # ------------------------------------------------------------------
    s17_stack = prs.slides.add_slide(blank_layout)
    add_content_chrome(s17_stack, blue_rgb, "Software Stack")

    tb_stack = s17_stack.shapes.add_textbox(Inches(0.85), Inches(1.50), Inches(8.4), Inches(5.15))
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
        (
            "Testing, Version Control & Reporting",
            ["pytest (29/29 automated tests passing)", "Git & GitHub (Apache-2.0 derivative)", "CSV / JSON artifacts & Standalone HTML/SVG report"],
        ),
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
    # SLIDE 18: PRELIMINARY PHASE-0 RESULTS (Real Reproducible Charts)
    # ------------------------------------------------------------------
    s18_res = prs.slides.add_slide(blank_layout)
    add_content_chrome(s18_res, blue_rgb, "Preliminary Phase-0 Results")

    full_total = stress_data["by_mode"]["full"]["total"]
    full_passed = stress_data["by_mode"]["full"]["passed"]
    kpi_items = [
        ("20 / 20", "Real Buggy Tasks\nVerified Failing"),
        ("0/20 -> 20/20", "Assertion Lines Kept\n(20 Benchmark Tasks)"),
        ("-63.9% vs. Raw", "Avg. Log Shrink\n(More Than Baseline Sends)"),
        (f"{full_passed} / {full_total}", "Offline Stress Checks\n(Not Live-Model Solve Rate)"),
        ("29 / 29", "Automated Unit &\nHarness Tests Pass"),
    ]
    kpi_w = 1.72
    kpi_gap = 0.12
    kpi_x0 = 0.46
    for idx, (val, desc) in enumerate(kpi_items):
        x = kpi_x0 + idx * (kpi_w + kpi_gap)
        card = s18_res.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.45), Inches(kpi_w), Inches(1.04))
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

    s18_res.shapes.add_picture(str(chart1_path), Inches(0.42), Inches(2.65), width=Inches(4.52))
    s18_res.shapes.add_picture(str(chart2_path), Inches(5.06), Inches(2.65), width=Inches(4.52))

    tb_fn = s18_res.shapes.add_textbox(Inches(0.35), Inches(6.22), Inches(9.30), Inches(0.60))
    tf_fn = tb_fn.text_frame
    tf_fn.word_wrap = True
    p_fn = tf_fn.paragraphs[0]
    p_fn.alignment = PP_ALIGN.CENTER
    r_fn = p_fn.add_run()
    r_fn.text = (
        "Exp A: Compactor avg. 1,201.5 chars (-63.9% vs. 3,393.8 raw; more than baseline's 926-char clip) while retaining assertion lines in all 20 tasks. "
        "Exp B is offline harness verification across 6 modes (incl. ProgressLedger), not a live-model solve rate."
    )
    r_fn.font.name = FONT_SERIF
    r_fn.font.size = Pt(10.5)
    r_fn.font.italic = True
    r_fn.font.color.rgb = TEXT_MUTED

    # ------------------------------------------------------------------
    # SLIDE 19: THANK YOU
    # ------------------------------------------------------------------
    s19_ty = prs.slides.add_slide(blank_layout)
    add_content_chrome(s19_ty, blue_rgb, None)
    tb_ty = s19_ty.shapes.add_textbox(Inches(1.0), Inches(2.95), Inches(8.0), Inches(1.20))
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
