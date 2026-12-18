"""Date-only sequential procurement planning. No external scheduling service is used."""
from datetime import date, timedelta


ASSUMPTIONS = (
    "Submission → review and resubmission allowance → approval and order release "
    "→ manufacturing → shipping → onsite. Approval and release share a planning deadline. "
    "Durations are whole days; positive durations exclude the start day. Zero retains "
    "the anchor. Working-day plans first roll nonworking onsite deadlines backward; "
    "positive offsets skip closed weekdays and holidays. An outstanding release cannot "
    "be forecast before the report date. Procurement risk alone does not establish critical path delay."
)

DATES = ("required", "submitted", "approved", "released", "promised", "delivered", "followup")
DURATIONS = ("reviewDays", "resubmitDays", "manufacturingDays", "shippingDays")


def parse_date(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        day = date.fromisoformat(value)
        return day if day.isoformat() == value else None
    except ValueError:
        return None


def duration(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 36500 else None
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 5:
        return duration(int(value))
    return None


class Calendar:
    def __init__(self, settings):
        self.working = settings.get("mode", "calendar") == "working"
        self.weekdays = set(settings.get("weekdays", range(5)))
        if self.working and not (self.weekdays and self.weekdays <= set(range(7))):
            raise ValueError("Select at least one valid working weekday.")
        self.holidays = {parse_date(day) for day in settings.get("holidays", [])}

    def open(self, day):
        return not self.working or (day.weekday() in self.weekdays and day not in self.holidays)

    def adjust(self, anchor, direction):
        try:
            while anchor and not self.open(anchor):
                anchor += timedelta(days=direction)
            return anchor
        except OverflowError:
            return None

    def shift(self, anchor, count, direction):
        if anchor is None or count is None:
            return None
        if not count:
            return anchor
        try:
            if not self.working:
                return anchor + timedelta(days=count * direction)
            step = timedelta(days=direction)
            # Skip whole weeks when there are no holidays in the skipped range.
            weeks = (count - 1) // len(self.weekdays)
            if weeks:
                end = anchor + timedelta(days=weeks * 7 * direction)
                low, high = sorted((anchor, end))
                closed = sum(1 for d in self.holidays if d and d != anchor and low <= d <= high
                             and d.weekday() in self.weekdays)
                count -= weeks * len(self.weekdays) - closed
                anchor = end
            while count:
                anchor += step
                count -= self.open(anchor)
            return anchor
        except OverflowError:
            return None


def schedule(item, settings, today):
    clock = parse_date(today)
    if clock is None:
        raise ValueError("Report date must be YYYY-MM-DD.")
    cal = Calendar(settings)
    dt = {key: parse_date(item.get(key)) for key in DATES}
    days = {key: duration(item.get(key)) for key in DURATIONS}
    missing, flags = [], []

    def flag(kind, reason):
        flags.append({"kind": kind, "reason": reason})

    review = None
    if days["reviewDays"] is not None and days["resubmitDays"] is not None:
        review = days["reviewDays"] + days["resubmitDays"]
    manufacturing, shipping = days["manufacturingDays"], days["shippingDays"]
    required = dt["required"]
    plan_end = cal.adjust(required, -1)
    ship = cal.shift(plan_end, shipping, -1)
    release = cal.shift(ship, manufacturing, -1)
    submission = cal.shift(release, review, -1)
    for field in DATES:
        if item.get(field) and not dt[field]:
            missing.append(f"Correct the {field} date; use YYYY-MM-DD.")
    if required is None:
        missing.append("Required onsite date is needed for planning deadlines and lateness checks.")
    for value, label, result in (
        (shipping, "Shipping duration", "latest shipment, release and submission"),
        (manufacturing, "Manufacturing duration", "latest release and submission"),
        (days["reviewDays"], "Review allowance", "latest submission"),
        (days["resubmitDays"], "Resubmission allowance", "latest submission"),
    ):
        if value is None:
            missing.append(f"{label} is needed for {result}. Enter 0 if no time is required.")

    actuals = [(key, dt[key]) for key in ("submitted", "approved", "released", "delivered") if dt[key]]
    inconsistent = False
    for (ka, a), (kb, b) in zip(actuals, actuals[1:]):
        if b < a:
            flag("sequence", f"{kb.capitalize()} {b} precedes {ka} {a}. Verify actual milestones.")
            inconsistent = True
    for key, day in actuals:
        if day > clock:
            flag("sequence", f"Actual {key} date {day} is after report date {clock}.")
            inconsistent = True

    # Plans and commitments never replace missing actual milestones.
    forecast, action_date = None, None
    basis = ""
    if dt["delivered"]:
        action = "Delivery recorded"
        basis = "Actual delivery recorded; no outstanding arrival forecast."
        flag("delivered", f"Actual delivery recorded on {dt['delivered']}.")
    else:
        if dt["released"]:
            start = dt["released"]
            action = "Confirm manufacturing and delivery"
            basis = f"Actual release {start} + manufacturing and shipping."
        elif dt["approved"]:
            start = cal.adjust(max(clock, dt["approved"]), 1)
            action, action_date = "Release purchase order", release
            basis = f"Approved {dt['approved']}; forecast release {start} + manufacturing and shipping."
        else:
            start_review = dt["submitted"] or cal.adjust(clock, 1)
            end_review = cal.shift(start_review, review, 1)
            start = cal.adjust(max(clock, end_review), 1) if end_review else None
            if dt["submitted"]:
                action, action_date = "Obtain submittal approval", release
                basis = f"Actual submission {start_review}; forecast release after review and no earlier than {clock}."
            else:
                action, action_date = "Submit product for review", submission
                basis = f"Assumed submission {start_review}; review, manufacturing and shipping remain."
        forecast = cal.shift(cal.shift(start, manufacturing, 1), shipping, 1)
        if inconsistent:
            forecast = None
            basis = "Forecast withheld until inconsistent actual milestones are corrected."
        if dt["released"]:
            action_date = dt["promised"] or forecast or required
        if item.get("stage", "").casefold() == "delivered":
            missing.append("Stage says Delivered. Enter the actual delivery date to close the item.")
        if item.get("stage", "").casefold() == "on hold":
            flag("hold", "Item is marked On hold. Confirm the hold disposition with the action owner.")
        if forecast and required and forecast > required:
            flag("forecast", f"Forecast arrival {forecast} is after required onsite {required}. {basis}")
        if dt["promised"] and required and dt["promised"] > required:
            flag("promise", f"Supplier commitment {dt['promised']} is after required onsite {required}.")
        due_soon = duration(settings.get("dueSoon", 7))
        followup = dt["followup"]
        for day, reason in ((action_date, action), (followup, "Recorded follow-up")):
            if day is None:
                continue
            delta = (day - clock).days
            if delta < 0:
                flag("overdue", f"{reason} was due {day}, {abs(delta)} calendar day(s) before {clock}.")
            elif due_soon is not None and delta <= due_soon:
                flag("soon", f"{reason} is due {day}, within {due_soon} calendar day(s) of {clock}.")
        if followup:
            action_date = min(action_date, followup) if action_date else followup
    if missing:
        flag("missing", " ".join(missing))
    def iso(day):
        return day.isoformat() if day else ""
    return {"latestShipment": iso(ship), "latestRelease": iso(release), "latestApproval": iso(release),
            "latestSubmission": iso(submission), "forecast": iso(forecast), "forecastBasis": basis,
            "actionDate": iso(action_date), "nextAction": item.get("nextAction") or action,
            "flags": flags, "missing": missing, "planningOnsite": iso(plan_end), "assumptions": ASSUMPTIONS}
