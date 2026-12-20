"""Generate PDF reports for destination comparisons."""

import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

import matcher

from comparison_export import (
    validate_region_ids,
    validate_threshold,
    build_comparison_row,
    validate_limits,
    describe_limits,
    OUTSIDE_STATUS,
)

from presets import get_preset
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER


# ---------- EuropeTravel theme ----------

CREAM = colors.HexColor("#F5E8CF")
LIGHT_CREAM = colors.HexColor("#FCF8EF")
BROWN = colors.HexColor("#49321B")
ACCENT = colors.HexColor("#94602E")
MUTED = colors.HexColor("#80684C")
BORDER = colors.HexColor("#D4C1A2")
GREEN = colors.HexColor("#47734E")
RED = colors.HexColor("#A34C42")
WHITE = colors.white


# ---------- Typography ----------

STYLES = {
    "brand": ParagraphStyle(
        "Brand",
        fontName="Times-Bold",
        fontSize=26,
        leading=30,
        textColor=BROWN,
    ),
    "title": ParagraphStyle(
        "Title",
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=22,
        textColor=BROWN,
    ),
    "subtitle": ParagraphStyle(
        "Subtitle",
        fontName="Helvetica",
        fontSize=10,
        leading=12,
        textColor=MUTED,
    ),
    "section": ParagraphStyle(
        "Section",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=18,
        textColor=BROWN,
        spaceBefore=5,
        spaceAfter=5,
    ),
    "label": ParagraphStyle(
        "Label",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=12,
        textColor=BROWN,
    ),
    "body": ParagraphStyle(
        "Body",
        fontName="Helvetica",
        fontSize=10,
        leading=12,
        textColor=BROWN,
        alignment=TA_LEFT,
    ),
    "country": ParagraphStyle(
        "Country",
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=MUTED,
        alignment=TA_CENTER,
    ),
    "region": ParagraphStyle(
        "Region",
        fontName="Times-Bold",
        fontSize=20,
        leading=22,
        textColor=BROWN,
        alignment=TA_CENTER,
    ),
    "score": ParagraphStyle(
        "Score",
        fontName="Helvetica-Bold",
        fontSize=26,
        leading=28,
        textColor=GREEN,
        alignment=TA_CENTER,
    ),
    "status": ParagraphStyle(
        "Status",
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=MUTED,
        alignment=TA_CENTER,
    ),
    "note": ParagraphStyle(
        "Note",
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=MUTED,
    ),
}


def paragraph(value, style="body"):
    """Safely convert plain text into a PDF paragraph."""

    if value is None or value == "":
        value = "Not available"

    return Paragraph(
        escape(str(value)),
        STYLES[style],
    )


def format_measurement(value, unit):
    if value is None or value == "":
        return "Not available"

    return f"{value} {unit}"


# ---------- Request validation ----------

def prepare_report_data(
    store,
    region_ids,
    filters,
    month=None,
    threshold=70,
    preset_id=None,
    origin=None,
    max_km=None,
    countries=None,
):
    region_ids = validate_region_ids(region_ids)

    filters, month = matcher.validate(
        filters,
        month,
    )

    threshold = validate_threshold(threshold)

    if preset_id is not None:
        if not isinstance(preset_id, str):
            raise ValueError("Invalid preset ID.")

        preset = get_preset(preset_id)

        if preset is None:
            raise ValueError("Unknown travel preset.")

        if filters != preset["filters"]:
            raise ValueError(
                "Filters do not match the travel preset."
            )

    origin, max_km, countries = validate_limits(
        store.regions, origin, max_km, countries
    )

    entries = []

    for region_id in region_ids:
        region = store.region(region_id)

        if region is None:
            raise ValueError(
                f"Unknown region: {region_id}"
            )

        row = build_comparison_row(
            region=region,
            cities=store.cities_in(region_id),
            filters=filters,
            month=month,
            threshold=threshold,
            preset_id=preset_id,
            origin=origin,
            max_km=max_km,
            countries=countries,
        )

        entries.append({
            "region": region,
            "row": row,
        })

    return entries


# ---------- PDF page decoration ----------

def draw_page(canvas, document):
    width, height = document.pagesize

    canvas.saveState()

    canvas.setFillColor(CREAM)
    canvas.rect(
        0,
        height - 10,
        width,
        10,
        fill=1,
        stroke=0,
    )

    canvas.setStrokeColor(BORDER)
    canvas.line(
        32,
        32,
        width - 32,
        32,
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)

    canvas.drawString(
        32,
        20,
        "EuropeTravel | Destination Comparison Report",
    )

    canvas.drawRightString(
        width - 32,
        20,
        f"Page {document.page}",
    )

    canvas.restoreState()


# ---------- Destination overview ----------
def build_progress_bar(score, color, width):
    bar_width = width * 0.75
    bar_height = 7

    drawing = Drawing(width, 12)

    x = (width - bar_width) / 2

    drawing.add(Rect(
        x, 2,
        bar_width, bar_height,
        rx=3, ry=3,
        fillColor=BORDER,
        strokeColor=None,
    ))

    if score is not None and score != "":
        progress = max(0, min(100, float(score)))

        if progress > 0:
            drawing.add(Rect(
                x, 2,
                bar_width * progress / 100,
                bar_height,
                rx=3, ry=3,
                fillColor=color,
                strokeColor=None,
            ))

    return drawing

def build_overview(entries, width):
    cells = []

    for entry in entries:
        row = entry["row"]

        score = row["Match Score (%)"]

        score_text = (
            f"{score}%"
            if score is not None and score != ""
            else "N/A"
        )

        score_color = (
            GREEN
            if row["Match Status"] == "Match"
            else RED
            if row["Match Status"] in (
                "Not eligible",
                "Below threshold",
                OUTSIDE_STATUS,
            )
            else MUTED
        )

        score_style = ParagraphStyle(
            "DynamicScore",
            parent=STYLES["score"],
            textColor=score_color,
        )

        cells.append([
            paragraph(row["Country"], "country"),
            Spacer(1, 2),
            paragraph(row["Region"], "region"),
            Spacer(1, 4),
            Paragraph(escape(score_text), score_style),
            build_progress_bar(score, score_color, width / len(entries) - 24),
            paragraph(row["Match Status"], "status"),
        ])

    table = Table(
        [cells],
        colWidths=[
            width / len(entries)
        ] * len(entries),
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))

    return table


# ---------- Comparison table ----------

def build_details_table(entries, width):
    rows = [[
        paragraph("Feature", "label"),
        *[
            paragraph(
                entry["row"]["Region"],
                "label",
            )
            for entry in entries
        ],
    ]]

    fields = []

    first = entries[0]["row"]

    if "Distance (km)" in first:
        fields.append(("Distance", "Distance (km)", "km"))

    if "Limits" in first:
        fields.append(("Your limits", "Limits", None))

    fields += [
        ("Temperature", "Temperature (C)", "°C"),
        ("Rainfall", "Rainfall (mm)", "mm"),
        ("Sea and coast", "Coast", None),
        ("Nature", "Nature", None),
        ("Historic feel", "Historic", None),
        ("Crowds", "Crowds", None),
        ("Best months", "Best Months", None),
        ("Missing data", "Missing Data", None),
    ]

    for label, key, unit in fields:
        cells = [paragraph(label, "label")]

        for entry in entries:
            value = entry["row"][key]

            if unit:
                value = format_measurement(
                    value,
                    unit,
                )

            if key == "Missing Data" and not value:
                value = "None"

            cells.append(paragraph(value))

        rows.append(cells)

    label_width = 130

    region_width = (
        width - label_width
    ) / len(entries)

    table = Table(
        rows,
        colWidths=[
            label_width,
            *[region_width] * len(entries),
        ],
        repeatRows=1,
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CREAM),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [WHITE, LIGHT_CREAM]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1),
         0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))

    return table


# ---------- Destination descriptions ----------

def build_destination_details(entries, width):
    elements = []
    for entry in entries:
        region = entry["region"]
        row = entry["row"]
        content = [
            paragraph(row["Country"], "subtitle"),
            paragraph(row["Region"], "section"),
            paragraph(row["Summary"]),
            Spacer(1, 5),
        ]
        highlights = region.get("highlights") or []
        if highlights:
            content.append(paragraph("Destination highlights", "label"))
            for highlight in highlights[:4]:
                content.append(paragraph(f"- {highlight}"))
        content.extend([
            Spacer(1, 5),
            paragraph("Main cities", "label"),
            paragraph(row["Main Cities"]),
        ])
        card = Table([[content]], colWidths=[width], splitInRow=1)
        card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), LIGHT_CREAM),
            ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
            ("LINEBEFORE", (0, 0), (0, 0), 4, ACCENT),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ("LEFTPADDING", (0, 0), (-1, -1), 16),
            ("RIGHTPADDING", (0, 0), (-1, -1), 16),
        ]))
        elements.extend([card, Spacer(1, 10)])
    return elements


# ---------- Main PDF generator ----------

def generate_comparison_pdf(
    store,
    region_ids,
    filters,
    month=None,
    threshold=70,
    preset_id=None,
    origin=None,
    max_km=None,
    countries=None,
):
    entries = prepare_report_data(
        store=store,
        region_ids=region_ids,
        filters=filters,
        month=month,
        threshold=threshold,
        preset_id=preset_id,
        origin=origin,
        max_km=max_km,
        countries=countries,
    )

    origin, max_km, countries = validate_limits(
        store.regions, origin, max_km, countries
    )

    limits_text = describe_limits(
        origin, max_km, countries, store.regions
    )

    buffer = io.BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=38,
        leftMargin=38,
        topMargin=30,
        bottomMargin=46,
        title="EuropeTravel Destination Comparison",
        author="EuropeTravel",
    )

    width = document.width - 12

    first = entries[0]["row"]

    generated_date = datetime.now(
        timezone.utc
    ).strftime("%d %B %Y")

    filters, month = matcher.validate(filters, month)
    filter_text = ", ".join(
        f"{matcher.FILTERS[name]['label']}: "
        f"{matcher.FILTERS[name]['levels'][level]}"
        for name, level in filters.items()
        if level is not None
    ) or "No filters selected"

    story = [
        paragraph("EuropeTravel", "brand"),
        Spacer(1, 4),
        paragraph(
            "Destination Comparison Report",
            "title",
        ),
        Spacer(1, 8),
        paragraph(
            f"Travel profile: {first['Travel Profile']} | "
            f"Period: {first['Selected Period']} | "
            f"Fit threshold: {threshold}%",
            "subtitle",
        ),
        paragraph(
            f"Preferences: {filter_text}",
            "subtitle",
        ),
        *(
            [paragraph(f"Limits: {limits_text}", "subtitle")]
            if limits_text
            else []
        ),
        paragraph(
            f"Generated: {generated_date} (UTC)",
            "subtitle",
        ),
        Spacer(1, 8),
        build_overview(entries, width),
        Spacer(1, 8),
        paragraph(
            "Detailed comparison",
            "section",
        ),
        build_details_table(entries, width),
        PageBreak(),
        paragraph("Explore your destinations", "brand"),
        paragraph("Destination guide", "subtitle"),
        Spacer(1, 8),
    ]

    story.extend(
        build_destination_details(entries, width)
    )

    story.append(Spacer(1, 10))

    story.append(paragraph(
        "Some destination figures are estimates. "
        "Match scores reflect the selected preferences "
        "and available regional data.",
        "note",
    ))

    document.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
    )

    content = buffer.getvalue()

    buffer.close()

    return content
