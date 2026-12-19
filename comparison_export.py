
"""CSV export for destination comparisons."""

import csv
import io

import matcher
import preset_matcher

from presets import get_preset


CSV_HEADERS = [
    "Region ID",
    "Region",
    "Country",
    "Travel Profile",
    "Selected Period",
    "Match Score (%)",
    "Fit Threshold (%)",
    "Match Status",
    "Temperature (C)",
    "Rainfall (mm)",
    "Coast",
    "Nature",
    "Historic",
    "Crowds",
    "Best Months",
    "Missing Data",
    "Main Cities",
    "Summary",
]


def safe_csv_value(value):
    """Prevent spreadsheet formula injection."""

    if value is None:
        return ""

    if isinstance(value, str):
        if value.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or value.startswith(("\t", "\r", "\n")):
            return "'" + value

    return value


def format_number(value):
    """Keep missing numbers empty."""

    if value is None:
        return ""

    return round(value, 1)


def validate_threshold(threshold):
    """Validate the selected fit threshold."""

    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not 0 <= threshold <= 100
    ):
        raise ValueError(
            "Threshold must be a number between 0 and 100."
        )

    return threshold


def validate_region_ids(region_ids):
    """Allow two or three distinct region IDs."""

    if not isinstance(region_ids, list):
        raise ValueError("Region IDs must be a list.")

    if not 2 <= len(region_ids) <= 3:
        raise ValueError(
            "Select two or three regions."
        )

    if any(
        not isinstance(region_id, str)
        or not region_id.strip()
        for region_id in region_ids
    ):
        raise ValueError("Invalid region ID.")

    normalized = [
        region_id.strip().upper()
        for region_id in region_ids
    ]

    if len(set(normalized)) != len(normalized):
        raise ValueError(
            "Duplicate regions are not allowed."
        )

    return normalized


def get_period_name(month):
    """Describe the selected travel period."""

    if month is None:
        return "Summer (June-August)"

    return matcher.MONTH_NAMES[month - 1]


def get_feature_label(region, feature, month=None):
    """Return the readable label for a feature."""

    value = matcher.feature_value(
        region, feature, month
    )

    level = matcher.level_of(value)

    if level is None:
        return "Unknown"

    return matcher.FILTERS[feature]["levels"][level]


def calculate_match(region, filters, month, preset_id):
    """Use the same scoring logic as the matching API."""

    if preset_id is not None:
        return preset_matcher.score_preset_region(
            region,
            preset_id,
            month,
        )

    return matcher.score_region(
        region,
        filters,
        month,
    )


def get_match_status(result, filters, threshold):
    """Describe whether a region meets the fit threshold."""

    if not filters:
        return "No filters selected"

    if result.get("eligible") is False:
        return "Not eligible"

    if result["score"] is None:
        return "Unknown"

    if result["score"] >= threshold:
        return "Match"

    return "Below threshold"


def get_best_months(
    region,
    filters,
    threshold,
    preset_id=None,
):
    """Find months meeting the selected fit threshold."""

    if not filters:
        return "Not applicable"

    if not matcher.is_seasonal(filters):
        return "Not applicable"

    if preset_id is not None:
        results = [
            preset_matcher.score_preset_region(
                region,
                preset_id,
                month,
            )
            for month in range(1, 13)
        ]
    else:
        results = [
            matcher.score_region(
                region,
                filters,
                month,
            )
            for month in range(1, 13)
        ]

    if any(
        result["score"] is None
        for result in results
    ):
        return "Unknown"

    fitting = [
        matcher.MONTH_NAMES[index]
        for index, result in enumerate(results)
        if result.get("eligible") is not False
        and result["score"] >= threshold
    ]

    if not fitting:
        return "No matching months"

    return ", ".join(fitting)


def build_comparison_row(
    region,
    cities,
    filters,
    month=None,
    threshold=70,
    preset_id=None,
):
    """Build one CSV row for a destination."""

    result = calculate_match(
        region,
        filters,
        month,
        preset_id,
    )

    preset = (
        get_preset(preset_id)
        if preset_id is not None
        else None
    )

    profile_name = (
        preset["name"]
        if preset
        else "Manual filters"
    )

    temperature = matcher.climate_value(
        region,
        "temperature",
        month,
    )

    rainfall = matcher.climate_value(
        region,
        "rainfall",
        month,
    )

    best_months = get_best_months(
        region,
        filters,
        threshold,
        preset_id,
    )

    missing = set(result["missing"])

    if temperature is None:
        missing.add("temperature")

    if rainfall is None:
        missing.add("rainfall")

    for feature in (
        "coast", "nature", "historic", "crowd"
    ):
        if matcher.feature_value(
            region, feature, month
        ) is None:
            missing.add(feature)

    return {
        "Region ID": region["id"],
        "Region": region["name"],
        "Country": region["country_name"],
        "Travel Profile": profile_name,
        "Selected Period": get_period_name(month),
        "Match Score (%)": result["score"],
        "Fit Threshold (%)": threshold,
        "Match Status": get_match_status(
            result, filters, threshold
        ),
        "Temperature (C)": format_number(temperature),
        "Rainfall (mm)": format_number(rainfall),
        "Coast": get_feature_label(region, "coast"),
        "Nature": get_feature_label(region, "nature"),
        "Historic": get_feature_label(region, "historic"),
        "Crowds": get_feature_label(region, "crowd"),
        "Best Months": best_months,
        "Missing Data": ", ".join(sorted(missing)),
        "Main Cities": ", ".join(
            city["name"] for city in cities
        ),
        "Summary": (
            region.get("summary")
            or matcher.describe(region)
        ),
    }


def generate_comparison_csv(
    store,
    region_ids,
    filters,
    month=None,
    threshold=70,
    preset_id=None,
):
    """Generate a UTF-8 CSV comparison report."""

    region_ids = validate_region_ids(region_ids)

    filters, month = matcher.validate(
        filters, month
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

    output = io.StringIO(newline="")

    writer = csv.DictWriter(
        output,
        fieldnames=CSV_HEADERS,
    )

    writer.writeheader()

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
        )

        writer.writerow({
            key: safe_csv_value(value)
            for key, value in row.items()
        })

    # UTF-8 BOM improves Unicode compatibility in Excel.
    return "\ufeff" + output.getvalue()
