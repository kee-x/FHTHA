from calendar import monthrange
from datetime import date, timedelta


def month_shift(first: date, months: int) -> date:
    ordinal = first.year * 12 + first.month - 1 + months
    year, month = divmod(ordinal, 12)
    return date(year, month + 1, min(first.day, monthrange(year, month + 1)[1]))


def previous_months(as_of: date, n: int) -> tuple[date, date]:
    if not 1 <= n <= 120:
        raise ValueError('Completed month count must be between 1 and 120.')
    end = as_of.replace(day=1)
    return month_shift(end, -n), end


def previous_quarter(as_of: date) -> tuple[date, date]:
    end = date(as_of.year, (as_of.month - 1) // 3 * 3 + 1, 1)
    return month_shift(end, -3), end


def month_starts(start: date, end: date) -> list[str]:
    result = []
    cursor = start.replace(day=1)
    while cursor < end:
        result.append(cursor.isoformat())
        cursor = month_shift(cursor, 1)
    return result


def date_context(as_of: date) -> dict:
    """All business dates derive from this explicit argument, never the clock."""
    if not 1901 <= as_of.year <= 9998:
        raise ValueError('as-of year must be between 1901 and 9998.')
    def period(start: date, end: date) -> dict:
        return {'start': start.isoformat(), 'end_exclusive': end.isoformat(),
                'month_starts': month_starts(start, end)}
    context = {'as_of': as_of.isoformat(), 'snapshot_end_exclusive': (as_of + timedelta(days=1)).isoformat(),
               'last_quarter': period(*previous_quarter(as_of)),
               'this_month': period(as_of.replace(day=1), as_of + timedelta(days=1)),
               'year_to_date': period(date(as_of.year, 1, 1), as_of + timedelta(days=1))}
    context['completed_month_periods'] = {str(n): period(*previous_months(as_of, n)) for n in range(1, 25)}
    context['last_month'] = context['completed_month_periods']['1']
    return context
