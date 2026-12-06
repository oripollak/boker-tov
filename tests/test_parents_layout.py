import sys,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from PIL import Image, ImageChops, ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"custom_components/trmnl_family_screen"))
from parents_layout import parent_renderer,WINDOW
from personal_agenda import PersonalCalendarCache

class ParentsLayoutTests(unittest.TestCase):
    def test_render_and_clock_patch(self):
        r=parent_renderer(ROOT/"custom_components/trmnl_family_screen/fonts")
        now=datetime(2026,11,26,13,0,tzinfo=timezone.utc)
        names=["הורה א׳","הורה ב׳"]
        days=[(now.date()+timedelta(days=i)).isoformat() for i in (0,1)]
        for count in (0,1,5,25):
            agenda={n:{d:{"status":"ok","events":[{"title":"אירוע ארוך מאוד "*6,"time":"09:00–10:00"}]*count} for d in days} for n in names}
            p={"parents":names,"personal_agenda":agenda,"family_rows":["אירוע "*8]*20,"home_rows":["בדיקה"]*20}
            f=r.render(p,now)
            self.assertEqual((f.mode,f.size),("1",(800,480)))
            g=r.refresh_clock(f,now+timedelta(minutes=1))
            delta=ImageChops.difference(f.convert("L"),g.convert("L"))
            x1,y1,x2,y2=delta.getbbox()
            self.assertGreaterEqual(x1,WINDOW[0]);self.assertGreaterEqual(y1,WINDOW[1])
            self.assertLessEqual(x2,WINDOW[2]);self.assertLessEqual(y2,WINDOW[3])
    def test_adaptive_typography(self):
        r=parent_renderer(ROOT/"custom_components/trmnl_family_screen/fonts")
        d=ImageDraw.Draw(Image.new("L",(800,480),255))
        self.assertEqual(r.adaptive_rows(d,["בדיקה"]*3,240,90),(16,18,5))
        self.assertEqual(r.adaptive_rows(d,["בדיקה"]*6,240,90),(13,15,6))
        self.assertEqual(WINDOW,(8,4,616,180))
        now=datetime(2026,11,26,13,0,tzinfo=timezone.utc)
        names=["א","ב"]
        days=[(now.date()+timedelta(days=i)).isoformat() for i in (0,1)]
        calls=[]
        original=r.row
        def capture(d,value,right,y,width,size=15,bold=False,ltr=False):
            calls.append((value,size,y))
            return original(d,value,right,y,width,size,bold,ltr)
        r.row=capture
        for n in (1,25):
            calls.clear()
            agenda={name:{day:{"status":"ok","events":[{"title":"פגישה","time":"09:00–10:00"}]*n} for day in days} for name in names}
            r.render({"parents":names,"personal_agenda":agenda},now)
            sizes=[size for value,size,y in calls if value=="פגישה"]
            self.assertTrue(sizes)
            self.assertEqual(set(sizes), {17} if n == 1 else {14})
    def test_today_first_and_no_news(self):
        r=parent_renderer(ROOT/"custom_components/trmnl_family_screen/fonts")
        now=datetime(2026,11,30,9,0,tzinfo=timezone.utc)
        names=["א","ב"]
        today=now.date().isoformat()
        tomorrow=(now.date()+timedelta(days=1)).isoformat()
        calls=[]
        original=r.row
        def capture(d,value,right,y,width,size=15,bold=False,ltr=False):
            calls.append((value,y))
            return original(d,value,right,y,width,size,bold,ltr)
        r.row=capture
        def day(prefix,n):
            return {"status":"ok","events":[{"title":f"{prefix}{i}","time":"09:00–10:00"} for i in range(n)]}
        payload={"parents":names,"headlines":[{"title":"NEWS_SENTINEL","source":"TEST","published":now.isoformat()}]}
        for count in (4, 10, 16):
            calls.clear()
            payload["personal_agenda"]={
                "א":{today:day("TODAY_A_",count),tomorrow:day("TOMORROW_A_",3)},
                "ב":{today:day("TODAY_B_",1),tomorrow:day("TOMORROW_B_",1)},
            }
            f=r.render(payload,now)
            without=dict(payload,headlines=[])
            self.assertIsNone(ImageChops.difference(f.convert("L"),r.render(without,now).convert("L")).getbbox())
            vals=[v for v,y in calls[:len(calls)//2]]
            self.assertIn("TODAY_B_0",vals)
            visible = [v for v in vals if v.startswith("TODAY_A_")]
            self.assertEqual(visible, [f"TODAY_A_{i}" for i in range(len(visible))])
            if count <= 10:
                self.assertTrue(all(f"TODAY_A_{i}" in vals for i in range(count)))
                if count == 4:
                    self.assertIn("TOMORROW_B_0",vals)
                else:
                    self.assertTrue(any(v.startswith("המשך היום") for v in vals))
            else:
                self.assertGreater(len(visible), 7)
                self.assertTrue(any(f"+{count - len(visible)} אירועים" in v for v in vals))
                self.assertFalse(any(v.startswith("TOMORROW_") or v.startswith("מחר") for v in vals))
            self.assertFalse(any("NEWS_SENTINEL" in v or "חדשות" in v for v in vals))

    def test_missing_today_and_wrapped_titles(self):
        r = parent_renderer(ROOT / "custom_components/trmnl_family_screen/fonts")
        now = datetime(2026, 11, 30, 9, tzinfo=timezone.utc)
        today = now.date().isoformat()
        tomorrow = (now.date() + timedelta(days=1)).isoformat()
        records = []
        draw_text = r.text

        def capture(draw, value, x, y, width, size, **kwargs):
            records.append((value, x, y, width, kwargs.get("rows", 1)))
            return draw_text(draw, value, x, y, width, size, **kwargs)

        r.text = capture
        long_title = "ישיבת תכנון עם הצוות בנושא מפת הדרכים לרבעון הבא Product Roadmap"
        r.render({"parents": ["א", "ב"], "personal_agenda": {
            "א": {today: {"status": "stale", "events": [{"title": long_title, "time": "09:00"}]},
                  tomorrow: {"status": "ok", "events": [{"title": "TOMORROW_SENTINEL"}]}},
        }}, now)
        self.assertTrue(any(v == "היום · לא מעודכן" for v, *_ in records))
        self.assertTrue(any(v == "יומן לא זמין" for v, *_ in records))
        self.assertFalse(any(v == "TOMORROW_SENTINEL" for v, *_ in records))
        self.assertTrue(any(v == long_title and lines == 2 for v, _, _, _, lines in records))

    def test_battery_is_in_bottom_left_corner(self):
        r = parent_renderer(ROOT / "custom_components/trmnl_family_screen/fonts")
        now = datetime(2026, 11, 30, 9, tzinfo=timezone.utc)
        payload = {"fx": 3.25, "fx_eur": 3.73, "fx_representative": True}
        missing = r.render(payload, now).convert("L")
        full = r.render(dict(payload, battery_percent=100), now).convert("L")
        x1, y1, x2, y2 = ImageChops.difference(missing, full).getbbox()
        self.assertTrue(12 <= x1 < x2 <= 81)
        self.assertTrue(456 <= y1 < y2 <= 473)

    def test_market_center_family_left_and_battery_clearance(self):
        r = parent_renderer(ROOT / "custom_components/trmnl_family_screen/fonts")
        now = datetime(2026, 11, 30, 9, tzinfo=timezone.utc)
        calls = []
        original = r.row
        def capture(d, value, right, y, width, size=15, bold=False, ltr=False):
            calls.append((value, right, y, width, size))
            return original(d, value, right, y, width, size, bold, ltr)
        r.row = capture
        for n in (1, 10, 25):
            calls.clear()
            day = now.date().isoformat()
            agenda = {name: {day: {"status": "ok", "events": [{"title": "פגישה"}] * n}}
                      for name in ("א", "ב")}
            payload = {"parents": ["א", "ב"], "personal_agenda": agenda,
                       "family_rows": ["אירוע משפחתי " * 3] * 20,
                       "home_rows": ["בדיקה"] * 20, "battery_percent": 82,
                       "fx": 3.31, "fx_eur": 3.62}
            r.render(payload, now)
            for value, right, y, width, size in calls:
                if value in ("שוק ההון", "INTC", "Nasdaq", "S&P 500", "R2000") or value.startswith("$ "):
                    self.assertTrue(279 <= right - width < right <= 518, value)
                if value == "משפחה ודרך":
                    self.assertEqual(right, 263)
                if right == 263 and y + size + 5 > 456:
                    self.assertGreaterEqual(right - width, 87)

    def test_calendar_horizons(self):
        now=datetime(2026,11,26,12,tzinfo=timezone.utc)
        a,b=PersonalCalendarCache(),PersonalCalendarCache(horizon_days=7)
        self.assertEqual((a.begin(now,["a"])[1]-now.date()).days,2)
        self.assertEqual((b.begin(now,["b"])[1]-now.date()).days,7)
        self.assertNotEqual(a.attempts,b.attempts)

if __name__=="__main__":unittest.main()
