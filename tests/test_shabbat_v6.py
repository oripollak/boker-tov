from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw

C = Path(__file__).resolve().parents[1]/'custom_components'/'trmnl_family_screen'
sys.path.append(str(C))
from calendar_layer import ZmanimConfig, range_lines
from content import PORTIONS, COMBINED_PORTIONS, PORTION_EXTRAS, COMBINED_EXTRAS, portion_extended
from layout import FamilyScreen, preferred_renderer, shabbat_bounds, shabbat_display_bounds, shabbat_view, ISRAEL

class ShabbatTest(unittest.TestCase):
    def test_entry_exit_winter_summer_and_custom_config(self):
        for saturday in (date(2026,11,28), date(2027,7,3)):
            for cfg in (ZmanimConfig(), ZmanimConfig(candle_minutes=40, havdalah_angle=9)):
                entry,exit=shabbat_bounds(saturday,cfg)
                start,end=shabbat_display_bounds(saturday,cfg)
                self.assertFalse(shabbat_view(start-timedelta(seconds=1),cfg))
                self.assertTrue(shabbat_view(start,cfg))
                self.assertTrue(shabbat_view(end-timedelta(seconds=1),cfg))
                self.assertFalse(shabbat_view(end,cfg))
                self.assertIn(entry.strftime('%H:%M'),range_lines(saturday,cfg)[0])
                self.assertIn(exit.strftime('%H:%M'),range_lines(saturday,cfg)[0])
        self.assertFalse(shabbat_view(datetime(2026,11,27,11,tzinfo=ISRAEL)))
        self.assertFalse(shabbat_view(datetime(2026,11,29,11,tzinfo=ISRAEL)))

    def test_all_readings_have_details_and_questions(self):
        self.assertEqual(set(PORTIONS),set(PORTION_EXTRAS))
        self.assertEqual(set(COMBINED_PORTIONS),set(COMBINED_EXTRAS))
        for name in (*PORTIONS,*COMBINED_PORTIONS):
            summary,question=portion_extended(name)
            self.assertGreater(len(summary),len((PORTIONS|COMBINED_PORTIONS)[name]))
            self.assertTrue(question.endswith('?'))

    def test_no_lessons_during_shabbat_and_agenda_retained(self):
        class Recorder(FamilyScreen):
            def __init__(self): self.calls=[]
            def clock(self,*args): pass
            def weather(self,*args): pass
            def text(self,draw,value,*args,**kwargs): self.calls.append(str(value))
            def fitted_text(self,draw,value,*args,**kwargs): self.calls.append(str(value));return True
        r=Recorder()
        now=datetime(2026,11,28,11,tzinfo=ISRAEL)
        child={'name':'תלמיד','lessons':[{'name':'חשבון','period':1}],
               'events':[{'date':'2026-12-01','name':'טיול'}]}
        agenda={'תלמיד':{now.date().isoformat():{'status':'ok','events':[{'title':'מפגש'}]}}}
        p={'children':[child],'portion':{'name':'וישלח'},'personal_agenda':agenda,'notes':{'תלמיד':'הודעה'}}
        r.render(p,now)
        text=' '.join(r.calls)
        self.assertNotIn('חשבון',text)
        for value in ('שאלה לשולחן שבת','יעקב','אירועים והודעות','מפגש','טיול','הודעה'):
            self.assertIn(value,text)

    def test_zero_precipitation_hidden(self):
        class Recorder(FamilyScreen):
            def __init__(self): self.calls=[]
            def weather_icon(self,*args): pass
            def text(self,draw,value,*args,**kwargs): self.calls.append(str(value))
        r=Recorder();d=ImageDraw.Draw(Image.new('L',(800,480),255))
        now=datetime(2026,11,25,9,tzinfo=ISRAEL)
        for amount in (0,0.0,None):
            r.calls=[]
            r.weather(d,now,[{'datetime':now.isoformat(),'precipitation':amount}])
            self.assertFalse(any('מ״מ' in line for line in r.calls))
        r.calls=[]
        r.weather(d,now,[{'datetime':now.isoformat(),'precipitation':2.5}])
        self.assertIn('גשם 2.5 מ״מ',r.calls)

    def test_rubik_readings_fit(self):
        r=preferred_renderer(C/'fonts')
        d=ImageDraw.Draw(Image.new('L',(800,480),255))
        self.assertIn('Rubik',r.font(16).getname()[0])
        for name in (*PORTIONS,*COMBINED_PORTIONS):
            summary,question=portion_extended(name)
            self.assertIsNotNone(r.fitted_size(d,summary,542,19,16,rows=5),name)
            self.assertIsNotNone(r.fitted_size(d,'שאלה לשולחן שבת · '+question,542,17,15,rows=2,bold=True),name)

if __name__=='__main__': unittest.main()
