"""Shared application choices and deterministic scoring/status configuration.

The model enums are the database-facing source of truth.  These lightweight
constants are deliberately plain Python values so route validation and service
logic do not have to duplicate display strings in several places.
"""

ROLE_CITIZEN = "citizen"
ROLE_OFFICIAL = "official"

CONSERVATION_STATUSES = ("Normal", "Watch", "Conservation", "Critical")
STATUS_RANK = {status: rank for rank, status in enumerate(CONSERVATION_STATUSES)}

REQUEST_STATUSES = ("Pending", "Approved", "Partially Approved", "Denied")
REQUEST_REASONS = (
    "Household shortage",
    "Medical need",
    "Agriculture",
    "Business operation",
    "Emergency",
    "Other",
)
REQUEST_URGENCIES = ("Low", "Medium", "High", "Critical")

ALERT_TYPES = ("Conservation", "Drought", "Emergency", "Weather", "General")
ALERT_SEVERITIES = ("Info", "Advisory", "Warning", "Critical")

PRIORITY_LABEL_THRESHOLDS = (
    (90, "Critical"),
    (70, "High"),
    (40, "Medium"),
    (0, "Low"),
)

# A public request cap prevents accidental/unreasonable integer input while
# remaining far above the values needed for the hackathon scenario.
MAX_REQUEST_GALLONS = 1_000_000


def normalize_choice(value: object) -> str:
    """Normalize human labels and enum values to the stored snake-case form."""

    return "_".join(str(value or "").strip().lower().replace("-", " ").split())
