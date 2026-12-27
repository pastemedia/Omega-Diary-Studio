import calendar, datetime as dt, math


def interval(c):
    y = c["year"]
    period = c.get("period", "Calendar")
    if period == "Custom":
        start, end = [dt.date.fromisoformat(c[k]) for k in ["start", "end"]]
    elif period == "Calendar":
        start, end = dt.date(y, 1, 1), dt.date(y, 12, 31)
    else:
        if y >= 9999:
            raise ValueError(
                "Choose a starting year of 9998 or earlier for this period."
            )
        month = 4 if period == "Financial" else c.get("academic", 7)
        start = dt.date(y, month, 1)
        end = dt.date(y + 1, month, 1) - dt.timedelta(days=1)
    if end < start:
        raise ValueError("End date must be on or after the start date.")
    if (end - start).days >= 732:
        raise ValueError("Choose at most 732 days, including both dates.")
    return start, end


def groups(c):
    start, end = interval(c)
    days = [start + dt.timedelta(i) for i in range((end - start).days + 1)]
    kind = c["kind"]
    if kind in ["Weekly", "Week spread"]:
        days = [None] * start.weekday() + days
    i = 0
    while i < len(days):
        n = (
            7
            if kind in ["Weekly", "Week spread"]
            else (
                2
                if kind == "Two days" or (c.get("weekends") and days[i].weekday() == 5)
                else 1
            )
        )
        if (
            kind == "Daily"
            and c.get("dividers")
            and n == 2
            and i + 1 < len(days)
            and days[i].month != days[i + 1].month
        ):
            n = 1
        yield days[i : i + n], n
        i += n


def lunar(day):
    age = ((day - dt.date(2000, 1, 6)).days - 0.26) % 29.53058885
    return (
        f"Moon age {age:.1f} d  /  "
        + [
            "New",
            "Waxing crescent",
            "First quarter",
            "Waxing gibbous",
            "Full",
            "Waning gibbous",
            "Last quarter",
            "Waning crescent",
        ][round(age * 8 / 29.53058885) % 8]
    )


def months(c):
    a, b = interval(c)
    return [
        divmod(n, 12) for n in range(a.year * 12 + a.month - 1, b.year * 12 + b.month)
    ]


def planned(c):
    k = c["kind"]
    if k == "Monthly":
        return len(months(c))
    if k == "Annual":
        return math.ceil(len(months(c)) / 12)
    units = list(groups(c))
    result = len(units) * (2 if k == "Week spread" else 1) + (
        2 if k == "Week spread" else 0
    )
    if k == "Daily" and c.get("dividers"):
        result += len(set((g[0].year, g[0].month) for g, n in units)) + 1
    return result
