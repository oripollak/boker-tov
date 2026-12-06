from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import sys, unittest
from PIL import Image,ImageDraw,ImageChops
C=Path(__file__).resolve().parents[1]/'custom_components'/'trmnl_family_screen'
sys.path.append(str(C));sys.path.insert(0,str(C.parents[1]/'tools'))
from calendar_layer import *
from layout import FamilyScreen,CLOCK_WINDOW,SIZE
from render_preview import demo_payload
from calendar_icons import calendar_icon

class CalendarTest(unittest.TestCase):
    def test_chanukah(self):
        for year in range(5786,5806):
            first=civil(dates.HebrewDate(year,9,25))
            for i in range(-1,8):
                d=first+i*DAY
                for hour,minute,want in [(15,59,i+1),(16,0,i+2 if i<7 else 0),(19,0,i+2 if i<7 else 0)]:
                    actual,label=chanukah(datetime.combine(d,time(hour,minute),TZ))
                    self.assertEqual(actual,want,(d,hour,minute,label))
        self.assertEqual(civil(dates.HebrewDate(5787,9,25)),date(2026,12,5))
    def test_omer(self):
        cfg=ZmanimConfig()
        for year in range(5786,5806):
            first=civil(dates.HebrewDate(year,1,16))
            for i in range(49):
                d=first+i*DAY
                self.assertEqual(omer_count(datetime.combine(d,time(12),TZ)),i+1)
                evening=solar(d,cfg,cfg.omer_angle)
                self.assertEqual(omer_count(evening-timedelta(seconds=1)),i+1)
                self.assertEqual(omer_count(evening),i+2 if i<48 else 0)
        self.assertEqual(omer_text(1),'היום יום אחד לעומר')
        self.assertEqual(omer_text(2),'היום שני ימים לעומר')
        self.assertIn('שבועיים',omer_text(14));self.assertIn('ארבעה שבועות וחמישה ימים',omer_text(33))
        self.assertNotIn('ואפס',omer_text(49))
    def test_modern_external_fixtures(self):
        # Hebcal Israel year tables 2026–2030, daytime dates.
        for year,shoah,ind in [(5786,'2026-04-14','2026-04-22'),(5787,'2027-05-04','2027-05-12'),(5788,'2028-04-24','2028-05-02'),(5789,'2029-04-12','2029-04-19'),(5790,'2030-04-30','2030-05-08')]:
            self.assertEqual(modern(year)[date.fromisoformat(shoah)][0],'יום השואה והגבורה')
            self.assertEqual(modern(year)[date.fromisoformat(ind)][0],'יום העצמאות')
            self.assertEqual(modern(year)[date.fromisoformat(ind)-DAY][0],'יום הזיכרון')
    def test_fast_and_shabbat(self):
        cfg=ZmanimConfig()
        self.assertEqual(stamp(solar(date(2026,11,27),cfg,.833)-timedelta(minutes=20)),'16:15')
        # Different calendars have different nightfall conventions. Keep these angles separate.
        self.assertGreater(solar(date(2026,11,28),cfg,8.5),solar(date(2026,11,28),cfg,4.8))
        self.assertEqual(fast_name(date(2027,7,22)),'צום י״ז בתמוז')
        for year in range(5786,5806):
            t=civil(dates.HebrewDate(year,5,9))
            self.assertEqual(fast_name(t+DAY if t.weekday()==5 else t),'צום ט׳ באב')
            r=civil(dates.HebrewDate(year,7,3))
            self.assertEqual(fast_name(r+DAY if r.weekday()==5 else r),'צום גדליה')
            p=civil(dates.HebrewDate(year,1,14))
            self.assertEqual(fast_name(p-2*DAY if p.weekday()==5 else p),'תענית בכורות')
            self.assertTrue(range_lines(civil(dates.HebrewDate(year,7,1)),cfg))
        self.assertEqual(solar(date(2026,3,26),cfg,.833).utcoffset(),timedelta(hours=2))
        self.assertEqual(solar(date(2026,3,27),cfg,.833).utcoffset(),timedelta(hours=3))
    def test_shabbat_times_friday_and_saturday_only(self):
        cfg=ZmanimConfig()
        for thursday in (date(2026,11,26), date(2027,7,1)):
            for offset in range(4):
                d=thursday+offset*DAY
                lines=range_lines(d,cfg)
                if offset in (1,2):
                    self.assertEqual(len(lines),1)
                    self.assertIn('כניסת שבת',lines[0])
                else:
                    self.assertEqual(lines,[])
                for hour in (6,12,19):
                    cal=calendar_payload(datetime.combine(d,time(hour),TZ),cfg)
                    self.assertEqual(cal['times'],lines)

    def test_adjacent_yom_tov_and_shabbat_preserved(self):
        cfg=ZmanimConfig()
        # Shavuot 2027 falls on Friday; the combined range starts Thursday.
        eve=date(2027,6,10)
        self.assertEqual(range_lines(eve-DAY,cfg),[])
        expected=range_lines(eve,cfg)
        self.assertTrue(any('מעבר לשבת' in line for line in expected))
        self.assertEqual(range_lines(eve+DAY,cfg),expected)
        self.assertEqual(range_lines(eve+2*DAY,cfg),expected)
        # Separate fast still appears on the previous civil day.
        fast_eve=date(2027,7,21)
        payload=calendar_payload(datetime.combine(fast_eve,time(12),TZ),cfg)
        self.assertTrue(any('מחר' in s and 'צום' in s for s in payload['times']))

    def test_leap_rosh_chodesh_and_holiday(self):
        d=civil(dates.HebrewDate(5787,12,14));self.assertIn('פורים קטן',[x[0] for x in day_events(d)])
        d=civil(dates.HebrewDate(5787,13,14));self.assertIn('פורים',[x[0] for x in day_events(d)])
        for d in (date(2026,12,10),date(2026,12,11)):
            self.assertTrue(any(x[0].startswith('ראש חודש') for x in day_events(d)))
        self.assertFalse(yom_tov(dates.HebrewDate(5787,1,16)))
        self.assertTrue(yom_tov(dates.HebrewDate(5787,1,21)))
    def test_clock_and_render_fit(self):
        r=FamilyScreen(C/'fonts/NotoSansHebrew-Regular.ttf',C/'fonts/NotoSansHebrew-Bold.ttf')
        draw=ImageDraw.Draw(Image.new('L',SIZE,255));cfg=ZmanimConfig()
        # Every daytime date for 4 years, plus the 16:00/19:00 transitions.
        for i in range(366*4):
            d=date(2026,1,1)+i*DAY
            for hour in (8,16,19):
                now=datetime.combine(d,time(hour),TZ); cal=calendar_payload(now,cfg)
                width=682 if cal['icon'] else 760
                groups=[(' · '.join(cal['events']),True),('זמנים משוערים · '+' | '.join(cal['times']) if cal['times'] else '',False),(cal['omer'],True)]
                groups=[(v,b) for v,b in groups if v]
                height=sum(len(r.wrap_text(draw,v,width,11,bold=b)[0])*15 for v,b in groups)
                self.assertLessEqual(height,84,(d,hour,cal))
            if i%31==0:
                payload=demo_payload(now);payload['calendar']=cal
                out=r.render(payload,now);old=r.render(demo_payload(now),now)
                self.assertEqual(out.size,SIZE);self.assertEqual(out.mode,'1')
                self.assertEqual(out.crop(CLOCK_WINDOW).tobytes(),old.crop(CLOCK_WINDOW).tobytes())
    def test_icons(self):
        for k in {v[1] for v in FESTIVALS.values()}|{'hanukkah','memorial','fast','mask','shabbat','omer','moon'}:
            im=Image.new('L',SIZE,255);calendar_icon(im,k,18,397,72,4)
            self.assertIsNotNone(ImageChops.difference(im,Image.new('L',SIZE,255)).getbbox())
        images=[]
        for n in range(9):
            im=Image.new('L',SIZE,255);calendar_icon(im,'hanukkah',18,397,72,n);images.append(im.tobytes())
        self.assertEqual(len(set(images)),9)

if __name__=='__main__':unittest.main()
