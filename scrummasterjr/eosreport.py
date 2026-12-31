import re
from datetime import date, timedelta

PENDING_PREFIX = '[PENDING METRICS] '
SPRINT_LENGTH = timedelta(days=14)


def closestDate(month_day, today):
    """Report titles only have a month and day, so assume the year that puts the date closest to today"""
    month, day = (int(part) for part in month_day.split('/'))
    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            # 02/29 outside of a leap year
            pass

    return min(candidates, key=lambda candidate: abs(candidate - today))


class EosReport:
    """The sprint that an End of Sprint report covers"""

    def __init__(self, number, start, end, pending=False):
        self.number = number
        self.start = start
        self.end = end
        self.pending = pending

    @classmethod
    def fromTitle(cls, title, today):
        """Returns None if this isn't the title of an End of Sprint report"""
        match = re.match(r'(\[PENDING METRICS\] )?End of Sprint (\d+) Report - (\d+/\d+) to (\d+/\d+)', title)
        if not match:
            return None

        end = closestDate(match.group(4), today)
        return cls(int(match.group(2)), closestDate(match.group(3), end), end, bool(match.group(1)))

    @property
    def label(self):
        """The sprint's prefix in Jira, like 26.25. The year is the one the sprint starts in."""
        return f"{self.start.strftime('%y')}.{self.number:02}"

    @property
    def title(self):
        prefix = PENDING_PREFIX if self.pending else ''
        return f"{prefix}End of Sprint {self.number} Report - {self.start.strftime('%m/%d')} to {self.end.strftime('%m/%d')}"

    def next(self):
        # Sprint numbers restart with the first sprint that starts in a new year
        number = self.number + 1 if self.end.year == self.start.year else 1
        return EosReport(number, self.end, self.end + SPRINT_LENGTH, pending=True)
