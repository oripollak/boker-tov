from datetime import date,timedelta
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw
from pyluach import dates, parshios
C=Path(__file__).resolve().parents[1]/'custom_components'/'trmnl_family_screen'
sys.path.append(str(C))
from content import FACTS,JOKES,PORTIONS,COMBINED_PORTIONS,portion_summary
from layout import FamilyScreen,SIZE

class ContentTest(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(FACTS),365); self.assertEqual(len(set(FACTS)),365)
        self.assertEqual(len(JOKES),100); self.assertEqual(len(set(JOKES)),100)
        self.assertEqual(len(PORTIONS),54); self.assertEqual(len(COMBINED_PORTIONS),7)
        self.assertTrue(all(x.strip() and '\n' not in x for x in (*FACTS,*JOKES,*PORTIONS.values(),*COMBINED_PORTIONS.values())))
        start=date(2026,1,1).toordinal()
        self.assertEqual(len({FACTS[i%len(FACTS)] for i in range(start,start+365)}),365)
    def test_fit_all(self):
        r=FamilyScreen(C/'fonts/NotoSansHebrew-Regular.ttf',C/'fonts/NotoSansHebrew-Bold.ttf')
        draw=ImageDraw.Draw(Image.new('L',SIZE,255))
        for values, width, preferred, minimum, rows, bold in [(['עובדת היום · '+v for v in FACTS],760,18,15,2,True),(['בדיחת היום · '+v for v in JOKES],760,16,13,1,False),(list(PORTIONS.values())+list(COMBINED_PORTIONS.values()),480,20,16,4,False)]:
            for value in values:
                self.assertIsNotNone(r.fitted_size(draw,value,width,preferred,minimum,rows=rows,bold=bold),value)
    def test_calendar(self):
        start=date(2026,1,3)
        for israel in (True,False):
            for week in range(53*20):
                day=start+timedelta(weeks=week)
                name=parshios.getparsha_string(dates.GregorianDate.from_pydate(day),israel=israel,hebrew=True)
                if name:
                    self.assertTrue(portion_summary(name), (day,name))
                    for part in name.split(','):
                        self.assertTrue(portion_summary(part.strip()), (day,part))

if __name__=='__main__': unittest.main()
