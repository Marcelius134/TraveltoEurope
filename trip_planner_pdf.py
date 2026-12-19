
"""Generate PDF reports for personal travel itineraries."""

import io
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

import trip_planner as planner

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER


# ---------- EuropeTravel theme ----------

CREAM = colors.HexColor("#F5E8CF")
LIGHT_CREAM = colors.HexColor("#FCF8EF")
BROWN = colors.HexColor("#49321B")
ACCENT = colors.HexColor("#94602E")
MUTED = colors.HexColor("#80684C")
BORDER = colors.HexColor("#D4C1A2")
GREEN = colors.HexColor("#47734E")
WHITE = colors.white


# ---------- Typography ----------


# ---------- Unicode font registration ----------

from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).resolve().parent / "static" / "fonts"

pdfmetrics.registerFont(
    TTFont(
        "DejaVuSans",
        str(FONT_DIR / "DejaVuSans.ttf"),
    )
)

pdfmetrics.registerFont(
    TTFont(
        "DejaVuSans-Bold",
        str(FONT_DIR / "DejaVuSans-Bold.ttf"),
    )
)

pdfmetrics.registerFont(
    TTFont(
        "DejaVuSerif-Bold",
        str(FONT_DIR / "DejaVuSerif-Bold.ttf"),
    )
)

pdfmetrics.registerFontFamily(
    "DejaVuSans",
    normal="DejaVuSans",
    bold="DejaVuSans-Bold",
)

STYLES = {
    "brand": ParagraphStyle(
        "TripBrand",
        fontName="DejaVuSerif-Bold",
        fontSize=27,
        leading=32,
        textColor=BROWN,
    ),
    "title": ParagraphStyle(
        "TripTitle",
        fontName="DejaVuSerif-Bold",
        fontSize=23,
        leading=28,
        textColor=BROWN,
    ),
    "subtitle": ParagraphStyle(
        "TripSubtitle",
        fontName="DejaVuSans",
        fontSize=10,
        leading=15,
        textColor=MUTED,
    ),
    "section": ParagraphStyle(
        "TripSection",
        fontName="DejaVuSans-Bold",
        fontSize=15,
        leading=20,
        textColor=BROWN,
        spaceBefore=12,
        spaceAfter=8,
        keepWithNext=True,
    ),
    "label": ParagraphStyle(
        "TripLabel",
        fontName="DejaVuSans-Bold",
        fontSize=10,
        leading=14,
        textColor=ACCENT,
        keepWithNext=True,
    ),
    "body": ParagraphStyle(
        "TripBody",
        fontName="DejaVuSans",
        fontSize=10,
        leading=15,
        textColor=BROWN,
        splitLongWords=True,
    ),
    "note": ParagraphStyle(
        "TripNote",
        fontName="DejaVuSans",
        fontSize=9,
        leading=14,
        textColor=MUTED,
        splitLongWords=True,
    ),
    "day": ParagraphStyle(
        "TripDay",
        fontName="DejaVuSans-Bold",
        fontSize=12,
        leading=17,
        textColor=BROWN,
    ),
    "destination": ParagraphStyle(
        "TripDestination",
        fontName="DejaVuSerif-Bold",
        fontSize=16,
        leading=20,
        textColor=BROWN,
        keepWithNext=True,
    ),
    "metric": ParagraphStyle(
        "TripMetric",
        fontName="DejaVuSans-Bold",
        fontSize=23,
        leading=28,
        textColor=GREEN,
        alignment=TA_CENTER,
    ),
    "metric_label": ParagraphStyle(
        "TripMetricLabel",
        fontName="DejaVuSans",
        fontSize=9,
        leading=13,
        textColor=MUTED,
        alignment=TA_CENTER,
    ),
}


# ---------- Formatting helpers ----------

def paragraph(value, style="body"):
    """Convert plain text into a safe PDF paragraph."""

    if value is None:
        value = ""

    text = escape(str(value))
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = text.replace("\n", "<br/>")

    return Paragraph(text, STYLES[style])


def format_date(value):
    """Format an ISO date for display."""

    return date.fromisoformat(value).strftime(
        "%d %B %Y"
    )


def prepare_trip_report(store, trip):
    """Validate the itinerary and calculate its summary."""

    validated = planner.validate_trip(store, trip)

    return {
        "trip": validated,
        "summary": planner.get_trip_summary(validated),
        "generated_at": datetime.now(timezone.utc),
    }


# ---------- Page decoration ----------

def draw_page(canvas, doc):
    width, height = A4

    canvas.saveState()

    canvas.setFillColor(LIGHT_CREAM)
    canvas.rect(
        0, 0, width, height,
        fill=1,
        stroke=0,
    )

    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.7)

    canvas.line(
        36, height - 30,
        width - 36, height - 30,
    )

    canvas.line(
        36, 35,
        width - 36, 35,
    )

    canvas.setFont("DejaVuSans", 8)
    canvas.setFillColor(MUTED)

    canvas.drawString(
        36, height - 23,
        "EUROPETRAVEL | PERSONAL TRIP PLANNER",
    )

    canvas.drawString(
        36, 22,
        "EuropeTravel | Personal Travel Guide",
    )

    canvas.drawRightString(
        width - 36, 22,
        f"Page {doc.page}",
    )
    canvas.drawRightString(
        width - 36,
        height - 23,
        datetime.now(timezone.utc).strftime(
            "%d %b %Y, %H:%M UTC"
        ),
    )
    canvas.restoreState()


# ---------- Report header ----------

def build_header(report, width):
    trip = report["trip"]

    period = (
        f"{format_date(trip['start_date'])}"
        f" - {format_date(trip['end_date'])}"
    )

    content = [
        paragraph("EuropeTravel", "brand"),
        paragraph(
            "PERSONAL TRAVEL ITINERARY",
            "label",
        ),
        Spacer(1, 12),
        paragraph(trip["name"], "title"),
        paragraph(period, "subtitle"),
    ]

    table = Table(
        [[content]],
        colWidths=[width],
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 18),
        ("RIGHTPADDING", (0, 0), (-1, -1), 18),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))

    return table


# ---------- Summary section ----------

def build_summary(summary, width):

    metrics = [
    (summary["total_days"], "Total days"),
    (summary["country_count"], "Countries"),
    (summary["total_destinations"], "Total stops"),
    (summary["unique_destinations"], "Unique destinations"),
    (summary["planned_days"], "Planned days"),
    (summary["empty_days"], "Free days"),
    (summary["region_count"], "Regions covered"),
    (summary["city_count"], "Unique cities"),
    (summary["total_activities"], "Activities"),
]

    cells = [
        [
            paragraph(value, "metric"),
            paragraph(label, "metric_label"),
        ]
        for value, label in metrics
    ]

    rows = [
        cells[index:index + 3]
        for index in range(0, len(cells), 3)
    ]

    table = Table(
        rows,
        colWidths=[width / 3] * 3,
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    return table


def build_progress(summary, width):

    percentage = summary["completion_percentage"]

    percentage = max(
        0,
        min(100, percentage),
    )

    filled = width * percentage / 100
    remaining = width - filled

    if percentage == 0:
        widths = [width]
        backgrounds = [BORDER]

    elif percentage == 100:
        widths = [width]
        backgrounds = [GREEN]

    else:
        widths = [filled, remaining]
        backgrounds = [GREEN, BORDER]

    table = Table(
        [[""] * len(widths)],
        colWidths=widths,
        rowHeights=[8],
    )

    commands = [
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]

    for index, background in enumerate(backgrounds):
        commands.append(
            (
                "BACKGROUND",
                (index, 0),
                (index, 0),
                background,
            )
        )

    table.setStyle(TableStyle(commands))

    return table


# ---------- Daily itinerary ----------

def build_day_header(day, width):

    table = Table(
        [[
            paragraph(
                f"DAY {day['day_number']}",
                "day",
            ),
            paragraph(
                format_date(day["date"]),
                "subtitle",
            ),
        ]],
        colWidths=[
            width * 0.35,
            width * 0.65,
        ],
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))

    return table


def build_destination(destination, position):

    content = [
        paragraph(
            f"{position}. {destination['name']}",
            "destination",
        ),
        paragraph(
            f"{destination['country']} - "
            f"{destination['kind'].title()}",
            "subtitle",
        ),
        Spacer(1, 6),
    ]

    activities = destination["activities"]

    if activities:
        content.append(
            paragraph("Activities", "label")
        )

        for index, activity in enumerate(
            activities, start=1
        ):
            content.append(
                paragraph(f"{index}. {activity}")
            )

    else:
        content.append(
            paragraph(
                "No activities planned yet.",
                "note",
            )
        )

    if destination["notes"]:
        content.extend([
            Spacer(1, 7),
            paragraph(
                "Destination notes",
                "label",
            ),
            paragraph(destination["notes"]),
        ])

    content.append(Spacer(1, 12))

    return content


def build_daily_itinerary(trip, width):

    content = []

    for day in trip["days"]:

        day_content = [
            build_day_header(day, width),
            Spacer(1, 5),
        ]

        count = len(day["destinations"])

        description = (
            f"{count} destination"
            if count == 1
            else f"{count} destinations"
        )

        if count == 0:
            description = (
                "Free day - No destinations planned."
            )

        day_content.append(
            paragraph(description, "note")
        )

        if day["notes"]:
            day_content.extend([
                Spacer(1, 5),
                paragraph("Day notes", "label"),
                paragraph(day["notes"]),
            ])

        for position, destination in enumerate(
            day["destinations"], start=1
        ):
            destination_content = build_destination(
                destination,
                position,
            )

            if position == 1:
                day_content.append(Spacer(1, 6))
                day_content.extend(destination_content)

            else:
                day_content.append(
                    KeepTogether(destination_content)
                )

        content.append(
            KeepTogether(day_content)
        )

        content.append(Spacer(1, 8))

    return content


# ---------- PDF generation ----------

def generate_trip_pdf(store, trip):
    """Generate a validated itinerary PDF as bytes."""

    report = prepare_trip_report(store, trip)

    trip = report["trip"]
    summary = report["summary"]

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=48,
        bottomMargin=48,
        title=f"EuropeTravel - {trip['name']}",
        author="EuropeTravel",
        subject="Personal Travel Itinerary",
        allowSplitting=True,
    )

    width = doc.width - 12

    story = [
        build_header(report, width),
        Spacer(1, 14),

        paragraph("Trip Overview", "section"),
        build_summary(summary, width),
        Spacer(1, 14),

        paragraph(
            "Itinerary completion",
            "label",
        ),
        Spacer(1, 5),
        build_progress(summary, width),
        Spacer(1, 5),

        paragraph(
            f"{summary['completion_percentage']}% "
            "of your days planned",
            "note",
        ),
    ]

    if summary["countries"]:
        story.extend([
            Spacer(1, 8),
            paragraph("Countries to visit", "label"),
            paragraph(
                ", ".join(summary["countries"])
            ),
        ])

    if trip["notes"]:
        story.extend([
            paragraph("Trip Notes", "section"),
            paragraph(trip["notes"]),
        ])

    story.append(
        paragraph("Daily Itinerary", "section")
    )

    story.extend(
        build_daily_itinerary(trip, width)
    )

    story.extend([
        Spacer(1, 10),

        paragraph("About this itinerary", "label"),

        paragraph(
            "This report contains your personal travel "
            "plan. It does not represent confirmed "
            "reservations, transport routes or bookings.",
            "note",
        ),
    ])

    doc.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
    )

    result = buffer.getvalue()
    buffer.close()

    return result
