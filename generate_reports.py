from __future__ import annotations

import argparse
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from ingest.common import ensure_dir, sanitize_client_name
from pipeline_paths import DEFAULT_CONFIG_PATH, ensure_project_dirs, load_config, run_output_dir

try:
    from pypdf import PdfReader, PdfWriter
except Exception:
    PdfReader = None
    PdfWriter = None


PAGE_WIDTH, PAGE_HEIGHT = letter
MARGIN = 0.5 * inch
HEADER_COLOR = colors.HexColor("#1B9E9E")
BAR_COLOR = colors.HexColor("#4FB3B3")
LIGHT_GRAY = colors.HexColor("#E0E0E0")
TABLE_GRAY = colors.HexColor("#F5F5F5")
SEPARATOR_GRAY = colors.HexColor("#CCCCCC")
TEXT_GRAY = colors.HexColor("#666666")
AMBER = colors.HexColor("#D18A00")
RED = colors.HexColor("#C0392B")
GREEN = colors.HexColor("#228B22")


def load_inputs(config_path: str, output_root: str) -> tuple[dict, dict, Path]:
    config = load_config(config_path)
    output_dir = ensure_dir(run_output_dir(config, output_root))
    with open(output_dir / "campaign_data.json", "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return config, data, output_dir


def format_number(value: object) -> str:
    if isinstance(value, float):
        return f"{value:,.1f}" if value % 1 else f"{int(value):,}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def draw_header(pdf: canvas.Canvas, title: str, subtitle: str, date_range: str) -> None:
    pdf.setFillColor(HEADER_COLOR)
    pdf.rect(0, PAGE_HEIGHT - 1.0 * inch, PAGE_WIDTH, 1.0 * inch, stroke=0, fill=1)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(MARGIN, PAGE_HEIGHT - 0.48 * inch, title)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(MARGIN, PAGE_HEIGHT - 0.72 * inch, subtitle)
    pdf.drawRightString(PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 0.72 * inch, date_range)


def draw_section_header(pdf: canvas.Canvas, x: float, y: float, width: float, label: str) -> float:
    pdf.setFillColor(HEADER_COLOR)
    pdf.roundRect(x, y - 18, width, 18, 8, stroke=0, fill=1)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(x + 8, y - 12, label)
    return y - 26


def draw_kpi_row(pdf: canvas.Canvas, y: float, items: list[tuple[str, str]]) -> float:
    box_width = (PAGE_WIDTH - 2 * MARGIN - 18) / 4
    x = MARGIN
    for label, value in items:
        pdf.setFillColor(colors.white)
        pdf.setStrokeColor(LIGHT_GRAY)
        pdf.roundRect(x, y - 60, box_width, 52, 8, stroke=1, fill=1)
        pdf.setFillColor(colors.black)
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(x + 10, y - 28, value)
        pdf.setFillColor(TEXT_GRAY)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(x + 10, y - 44, label)
        x += box_width + 6
    return y - 72


def draw_stat_box(pdf: canvas.Canvas, x: float, y: float, width: float, label: str, value: str, color: colors.Color | None = None) -> None:
    pdf.setFillColor(colors.white)
    pdf.setStrokeColor(LIGHT_GRAY)
    pdf.roundRect(x, y - 70, width, 62, 8, stroke=1, fill=1)
    pdf.setFillColor(color or colors.black)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(x + 12, y - 32, value[:72])
    pdf.setFillColor(TEXT_GRAY)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(x + 12, y - 48, label)


def draw_bar_chart(pdf: canvas.Canvas, x: float, y: float, width: float, items: list[list[object]], title: str, max_items: int = 8) -> float:
    y = draw_section_header(pdf, x, y, width, title)
    row_height = 22
    subset = items[:max_items] if items else [["No data", 0]]
    max_visible = max(1, int((y - MARGIN) // row_height))
    if len(subset) > max_visible:
        subset = subset[:max_visible]
    max_value = max(float(row[1]) for row in subset) or 1
    for label, value in subset:
        bar_y = y - row_height + 4
        pdf.setFillColor(colors.black)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(x, bar_y + 8, str(label)[:42])
        bar_x = x + 150
        bar_width = (float(value) / max_value) * (width - 180)
        pdf.setFillColor(BAR_COLOR)
        pdf.rect(bar_x, bar_y + 2, bar_width, 10, stroke=0, fill=1)
        pdf.setFillColor(TEXT_GRAY)
        pdf.drawRightString(x + width, bar_y + 8, format_number(value))
        y -= row_height
    return y - 10


def draw_funnel(pdf: canvas.Canvas, x: float, y: float, width: float, funnel: dict, title: str, root_key: str = "total") -> float:
    y = draw_section_header(pdf, x, y, width, title)
    keys = [root_key, "q25", "q50", "q75", "full"]
    labels = {"total": "100% / Total", "plays": "Plays", "q25": "25%", "q50": "50%", "q75": "75%", "full": "Full"}
    root = float(funnel.get(root_key, 0) or 0)
    if root <= 0:
        root = 1.0
    for key in keys:
        value = float(funnel.get(key, 0) or 0)
        ratio = value / root if key != root_key else 1.0
        pdf.setFillColor(TEXT_GRAY)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(x, y - 8, labels.get(key, key))
        pdf.setFillColor(BAR_COLOR)
        pdf.rect(x + 90, y - 12, (width - 150) * ratio, 10, stroke=0, fill=1)
        pdf.setFillColor(colors.black)
        pdf.drawRightString(x + width, y - 8, format_number(int(value)))
        y -= 18
    return y - 8


def draw_table(pdf: canvas.Canvas, x: float, y: float, width: float, columns: list[str], rows: list[list[object]], title: str, col_widths: list[float] | None = None) -> float:
    y = draw_section_header(pdf, x, y, width, title)
    table_rows = rows if rows else [["No data"] + [""] * (len(columns) - 1)]
    if not col_widths:
        col_widths = [width / len(columns)] * len(columns)

    row_height = 18
    current_y = y
    current_x = x
    pdf.setFillColor(TABLE_GRAY)
    pdf.rect(x, current_y - row_height, width, row_height, stroke=0, fill=1)
    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica-Bold", 8)
    for idx, column in enumerate(columns):
        pdf.drawString(current_x + 4, current_y - 12, column)
        current_x += col_widths[idx]

    current_y -= row_height
    pdf.setFont("Helvetica", 8)
    for row_index, row in enumerate(table_rows):
        pdf.setFillColor(colors.white if row_index % 2 == 0 else TABLE_GRAY)
        pdf.rect(x, current_y - row_height, width, row_height, stroke=0, fill=1)
        current_x = x
        pdf.setFillColor(colors.black)
        for idx, cell in enumerate(row[: len(columns)]):
            text = str(cell)
            if idx == 0:
                pdf.drawString(current_x + 4, current_y - 12, text[:38])
            else:
                pdf.drawRightString(current_x + col_widths[idx] - 4, current_y - 12, text[:22])
            current_x += col_widths[idx]
        current_y -= row_height
    return current_y - 8


def draw_separator(pdf: canvas.Canvas, y: float) -> float:
    pdf.setDash(4, 3)
    pdf.setStrokeColor(SEPARATOR_GRAY)
    pdf.line(MARGIN, y, PAGE_WIDTH - MARGIN, y)
    pdf.setDash()
    return y - 14


def post_process_metadata(path: Path, title: str) -> None:
    if PdfReader is None or PdfWriter is None:
        print(f"WARNING: pypdf not installed; skipped PDF metadata overwrite for {path.name}")
        return
    reader = PdfReader(str(path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata(
        {
            "/Creator": "Tableau",
            "/Producer": "Qt 5.15.17",
            "/Author": "",
            "/Title": title,
        }
    )
    with open(path, "wb") as handle:
        writer.write(handle)


def create_content_report(path: Path, data: dict) -> None:
    pdf = canvas.Canvas(str(path), pagesize=letter)
    meta = data["meta"]
    content = data["content"]

    draw_header(pdf, meta["campaign_title"], meta["subtitle"], meta["date_range"])
    y = PAGE_HEIGHT - 1.25 * inch
    y = draw_kpi_row(
        pdf,
        y,
        [
            ("Page Views", format_number(content["page_views"])),
            ("Unique Visitors", format_number(content["visitors"])),
            ("Video Playbacks", format_number(content["video_playbacks"])),
            ("Full Completions", format_number(content["full_playbacks"])),
        ],
    )
    y = draw_bar_chart(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, content["videos_by_clip"], "Video Playbacks by Clip")
    y = draw_separator(pdf, y)
    y = draw_funnel(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, content["completion_funnel"], "Completion Funnel")
    draw_stat_box(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, "Average Time on Page", content["avg_time_on_page"])
    pdf.save()
    post_process_metadata(path, "Content Performance")


def create_social_report(path: Path, data: dict) -> None:
    pdf = canvas.Canvas(str(path), pagesize=letter)
    meta = data["meta"]
    social = data["social"]

    draw_header(pdf, meta["campaign_title"], meta["subtitle"], meta["date_range"])
    y = PAGE_HEIGHT - 1.25 * inch
    pacing = float(social["pacing_pct"])
    pacing_color = GREEN if pacing >= 100 else AMBER if pacing >= 80 else RED
    pacing_text = f"{format_number(social['grand_total'])} vs KPI {format_number(social['kpi_target'])} ({pacing:.1f}% pacing)"
    draw_stat_box(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, "Social Impressions", pacing_text, pacing_color)
    y -= 84

    if social.get("youtube_total", 0):
        y = draw_table(pdf, MARGIN, y, (PAGE_WIDTH - 3 * MARGIN) / 2, ["Meta Country", "Impressions"], [[country, format_number(value)] for country, value in social.get("meta_by_country", [])[:6]], "Meta by Country")
        draw_table(pdf, PAGE_WIDTH / 2 + 0.05 * inch, PAGE_HEIGHT - 3.0 * inch, (PAGE_WIDTH - 3 * MARGIN) / 2, ["YouTube Market", "Impressions"], [["United States", format_number(social.get("youtube_us", 0))], ["Canada", format_number(social.get("youtube_canada", 0))]], "YouTube US vs Canada")
        y -= 20

    y = draw_funnel(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, social["meta_video_funnel"], "Meta Video Completion Funnel", root_key="plays")
    spend_rows = [
        ["Meta", format_number(social["meta_total"]), f"{social.get('meta_currency', '')} {social['meta_spend']:.2f}".strip(), f"{(social['meta_spend'] / social['meta_total'] * 1000):.2f}" if social["meta_total"] else "0.00"],
        ["YouTube", format_number(social["youtube_total"]), f"{social.get('youtube_currency', '')} {social['youtube_spend']:.2f}".strip(), f"{(social['youtube_spend'] / social['youtube_total'] * 1000):.2f}" if social["youtube_total"] else "0.00"],
        ["LinkedIn", format_number(social["linkedin_total"]), f"{social.get('linkedin_currency', '')} {social['linkedin_spend']:.2f}".strip(), f"{(social['linkedin_spend'] / social['linkedin_total'] * 1000):.2f}" if social["linkedin_total"] else "0.00"],
    ]
    draw_table(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, ["Platform", "Impr.", "Spend", "CPM/CPV"], spend_rows, "Spend Breakdown")
    pdf.save()
    post_process_metadata(path, "Social Promotion")


def create_audience_report(path: Path, data: dict) -> None:
    pdf = canvas.Canvas(str(path), pagesize=letter)
    meta = data["meta"]
    audience = data["audience"]
    social = data["social"]

    draw_header(pdf, meta["campaign_title"], meta["subtitle"], meta["date_range"])
    y = PAGE_HEIGHT - 1.25 * inch
    y = draw_bar_chart(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, audience["top_countries"], "Top Countries", max_items=10)
    y = draw_separator(pdf, y)
    y = draw_bar_chart(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, audience["devices"], "Device Split", max_items=5)
    y = draw_separator(pdf, y)
    y = draw_bar_chart(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, audience["traffic_sources"], "Traffic Sources", max_items=8)
    if social.get("linkedin_total", 0) or social.get("linkedin_spend", 0):
        draw_stat_box(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, "LinkedIn Summary", f"{format_number(social['linkedin_total'])} impr. | {social['linkedin_ctr']:.2f}% CTR | {social.get('linkedin_currency', '')} {social['linkedin_spend']:.2f}".strip())
    pdf.save()
    post_process_metadata(path, "Audience Geography")


def create_gam_report(path: Path, data: dict) -> None:
    pdf = canvas.Canvas(str(path), pagesize=letter)
    meta = data["meta"]
    gam = data["gam"]

    draw_header(pdf, "BBC Traffic Drivers - Google Ad Manager", meta["subtitle"], meta["date_range"])
    y = PAGE_HEIGHT - 1.25 * inch
    draw_stat_box(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, "Total GAM Impressions", format_number(gam["total_impressions"]))
    y -= 84
    creative_type_rows = [[row[0], row[1]] for row in gam.get("by_creative_type", [])]
    y = draw_bar_chart(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, creative_type_rows, "Impressions by Creative Type", max_items=10)
    draw_table(pdf, MARGIN, y, PAGE_WIDTH - 2 * MARGIN, ["Creative", "Impressions", "CTR"], [[name, format_number(impressions), f"{ctr:.2f}%"] for name, impressions, ctr in gam["top_creatives"]], "Top Creatives", col_widths=[(PAGE_WIDTH - 2 * MARGIN) * 0.56, (PAGE_WIDTH - 2 * MARGIN) * 0.24, (PAGE_WIDTH - 2 * MARGIN) * 0.20])
    pdf.save()
    post_process_metadata(path, "BBC Traffic Drivers")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to the campaign config JSON.")
    parser.add_argument("--output-root", default="outputs", help="Base output directory for all campaign runs.")
    args = parser.parse_args()

    ensure_project_dirs()
    config, data, output_dir = load_inputs(args.config, args.output_root)
    reports = config.get("reports", {})
    client_slug = sanitize_client_name(config.get("client_name", "Campaign"))

    if reports.get("content_performance"):
        create_content_report(output_dir / f"01_{client_slug}_Content_Performance.pdf", data)
    if reports.get("social_promotion"):
        create_social_report(output_dir / f"02_{client_slug}_Social_Promotion.pdf", data)
    if reports.get("audience_geography"):
        create_audience_report(output_dir / f"03_{client_slug}_Audience_Geography.pdf", data)
    if reports.get("bbc_traffic_drivers"):
        create_gam_report(output_dir / f"04_{client_slug}_BBC_Traffic_Drivers.pdf", data)


if __name__ == "__main__":
    main()
