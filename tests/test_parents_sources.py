"""Synthetic end-to-end parent source adapter tests, without Home Assistant."""
import sys, types, importlib, unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone

root=Path(__file__).resolve().parents[1]/"custom_components/trmnl_family_screen"
package=types.ModuleType("parent_fixture")
package.__path__=[str(root)]
sys.modules[package.__name__]=package
parent_payload=importlib.import_module("parent_fixture.parents_sources").parent_payload
Cache=importlib.import_module("parent_fixture.personal_agenda").PersonalCalendarCache

class States(dict):
    pass

class SourcesTest(unittest.TestCase):
    def test_native_and_calendars(self):
        now=datetime(2026,11,26,12,tzinfo=timezone.utc)
        today=now.date()
        raw=lambda title: {"summary":title,"start":today.isoformat(),"end":(today+timedelta(days=1)).isoformat()}
        states=States()
        for name,state in (("switch.boiler","off"),("vacuum.robot","docked"),("light.a","on"),("light.b","off")):
            states[name]=types.SimpleNamespace(state=state,attributes={},last_updated=now)
        states["sensor.boi"]=types.SimpleNamespace(state="ok",attributes={"exchangeRates":[{"key":"USD","currentExchangeRate":3.3,"lastUpdate":now.isoformat()}]},last_updated=now)
        cache=Cache(horizon_days=7)
        cache.success("calendar.family",today,today+timedelta(days=7),[raw("Duplicate"),raw("Family event")])
        cache.success("calendar.birthdays",today,today+timedelta(days=7),[raw("Birthday event")])
        screen=types.SimpleNamespace(hass=types.SimpleNamespace(states=states),settings={"weather_entity":"weather.test"},
            parent_config={"names":["Parent A","Parent B"],"family_calendar":"calendar.family","birthdays_calendar":"calendar.birthdays",
                           "sources":{"boiler":"switch.boiler","robot":"vacuum.robot","fx_boi":"sensor.boi"},
                           "light_entities":["light.a","light.b","light.missing"]},
            forecast_at=now,personal_cache=cache,
            children_screen=types.SimpleNamespace(personal_cache=Cache(),personal_mapping={}))
        mapping={"Parent A":"calendar.parent","__family__":"calendar.family","__birthdays__":"calendar.birthdays"}
        cache.success("calendar.parent",today,today+timedelta(days=7),[raw("Duplicate")])
        result=parent_payload(screen,{"personal_agenda":cache.snapshot(mapping,today)},now)
        self.assertEqual(result["fx"],3.3)
        self.assertIsNone(result["fx_eur"])
        self.assertIn("דוד: כבוי",result["home_rows"])
        self.assertIn("רובוט: בתחנה",result["home_rows"])
        self.assertIn("תאורה: 1 דולקות · 1 לא זמין",result["home_rows"])
        self.assertTrue(any("Family event" in row for row in result["family_rows"]))
        self.assertTrue(any("Birthday event" in row for row in result["family_rows"]))
        self.assertFalse(any("Duplicate" in row for row in result["family_rows"]))
        self.assertNotIn("headlines", result)


    def test_parents_only_with_missing_and_stale_sources(self):
        now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
        old = types.SimpleNamespace(state="38", attributes={}, last_updated=now - timedelta(hours=2))
        screen = types.SimpleNamespace(
            hass=types.SimpleNamespace(states={"sensor.example_route": old}),
            settings={},
            parent_config={"names": ["Parent A", "Parent B"], "sources": {"travel": "sensor.example_route"}},
            forecast_at=now - timedelta(hours=4),
            personal_cache=Cache(),
            news=[],
            children_screen=None,
        )
        result = parent_payload(screen, {"forecasts": [{"condition": "sunny"}]}, now)
        self.assertEqual(result["forecasts"], [])
        self.assertEqual(result["travel_row"], "זמן נסיעה: לא זמין")
        self.assertNotIn("headlines", result)
        self.assertIsNone(result["fx"])

if __name__=="__main__":unittest.main()
