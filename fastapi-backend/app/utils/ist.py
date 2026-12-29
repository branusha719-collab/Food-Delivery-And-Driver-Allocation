"""India time helpers. The database stores UTC; reports and charts use Indian days."""
from datetime import date, datetime, time, timedelta, timezone

from app.utils.common import now
from app.utils.errors import ApiError

IST = timezone(timedelta(hours=5, minutes=30))


def to_ist(value: datetime) -> datetime:
    # PyMongo returns naive datetimes that are already UTC.
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(IST)


def today() -> date:
    return to_ist(now()).date()


def day_start(day: date) -> datetime:
    """Midnight in India, as a UTC time ready for a database query."""
    return datetime.combine(day, time.min, IST).astimezone(timezone.utc)


def parse(text: str) -> datetime:
    """Read an ISO date-time as UTC. Without a time zone it is taken as India time."""
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=IST)
    return value.astimezone(timezone.utc)


def query_bound(text: str | None, label: str, end: bool = False) -> datetime | None:
    """A from/to filter. A plain date used as the end includes that whole day."""
    if not text:
        return None
    try:
        value = parse(text)
        if end and len(text) == 10:
            value += timedelta(days=1, milliseconds=-1)
    except (ValueError, OverflowError):
        raise ApiError(422, f"'{label}' must be an ISO date or date-time", "VALIDATION_ERROR")
    return value
