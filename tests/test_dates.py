from datetime import date

import pytest

from src.date_utils import date_context, month_shift, previous_months, previous_quarter


@pytest.mark.parametrize('as_of,n,start,end', [
    ('2026-11-30',1,'2026-10-01','2026-11-01'),
    ('2026-11-30',12,'2025-11-01','2026-11-01'),
    ('2026-11-30',6,'2026-05-01','2026-11-01'),
    ('2027-01-01',1,'2026-12-01','2027-01-01'),
    ('2024-03-01',1,'2024-02-01','2024-03-01'),
    ('2023-03-31',1,'2023-02-01','2023-03-01'),
    ('2026-12-31',1,'2026-11-01','2026-12-01'),
    ('2026-01-31',24,'2024-01-01','2026-01-01'),
])
def test_completed_months(as_of,n,start,end):
    actual = previous_months(date.fromisoformat(as_of),n)
    assert tuple(d.isoformat() for d in actual) == (start,end)


@pytest.mark.parametrize('as_of,start,end', [
    ('2026-11-30','2026-07-01','2026-10-01'),
    ('2026-01-01','2025-10-01','2026-01-01'),
    ('2026-04-01','2026-01-01','2026-04-01'),
    ('2026-07-01','2026-04-01','2026-07-01'),
    ('2026-10-01','2026-07-01','2026-10-01'),
    ('2024-03-31','2023-10-01','2024-01-01'),
])
def test_quarters(as_of,start,end):
    assert tuple(d.isoformat() for d in previous_quarter(date.fromisoformat(as_of))) == (start,end)


@pytest.mark.parametrize('as_of,end', [('2024-02-29','2024-03-01'),('2026-12-31','2027-01-01'),('2026-01-01','2026-01-02')])
def test_current_periods(as_of,end):
    context = date_context(date.fromisoformat(as_of))
    assert context['year_to_date']['start'] == as_of[:4]+'-01-01'
    assert context['year_to_date']['end_exclusive'] == end
    assert context['this_month']['start'] == as_of[:7]+'-01'
    assert context['this_month']['end_exclusive'] == end


def test_arbitrary_completed_period_and_calendar_clipping():
    assert month_shift(date(2024,1,31),1) == date(2024,2,29)
    assert len(date_context(date(2026,11,30))['completed_month_periods']['12']['month_starts']) == 12
    with pytest.raises(ValueError):
        previous_months(date(2026,1,1),0)
    with pytest.raises(ValueError):
        date_context(date(1,1,1))
