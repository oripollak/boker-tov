from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "trmnl_family_screen"))
from personal_agenda import upcoming_school_events
from layout import forecast_for_display, ISRAEL


class UpcomingDisplayTest(unittest.TestCase):
    def test_week_inclusive_deduplication_and_sort(self):
        today = date(2026, 11, 26)
        def event(offset, name, **extra):
            return dict(date=(today + timedelta(days=offset)).isoformat(), name=name, **extra)
        rows = [event(10, "holiday"), event(7, "next week"), event(1, " trip ", source="A"),
                event(1, "trip", source="B"), event(0, "today"), event(2, "trip"),
                event(-1, "expired"), event(8, "too late"), event(3, "stale", stale=True),
                event(-2, "ongoing", end=today.isoformat()), {"date": "invalid", "name": "invalid"}]
        self.assertEqual([e["name"] for e in upcoming_school_events(rows, today)],
                         ["ongoing", "today", "trip", "trip", "next week"])
        self.assertEqual(len(rows), 11)

    def test_forecast_switch_at_local_noon(self):
        for month in (1, 7, 11):
            day = datetime(2026, month, 26, tzinfo=ISRAEL)
            forecasts = [{"datetime": (day + timedelta(days=i)).isoformat(), "temperature": i} for i in (0, 1)]
            for hour, minute, target in ((9, 0, 0), (10, 0, 0), (11, 59, 0), (12, 0, 1), (23, 59, 1)):
                label, forecast = forecast_for_display(day.replace(hour=hour, minute=minute), forecasts)
                self.assertEqual(label, "מחר" if target else "היום")
                self.assertEqual(forecast["temperature"], target)
