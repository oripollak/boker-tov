import sys, unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"custom_components/trmnl_family_screen"))
from parents_data import market_row, daily_weather, headlines, yahoo_chart, boi_rates, home_state, light_summary, event_key

class ParentsDataTests(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,11,26,16,tzinfo=timezone.utc)
    def test_rolling_return(self):
        rows=[["2026-10-26",100],["2026-11-25",108],["2026-11-26",110]]
        r=market_row(rows,self.now)
        self.assertAlmostEqual(r["daily"],100*(110/108-1))
        self.assertAlmostEqual(r["monthly"],10)
        self.assertEqual(r["points"],[108,110])
    def test_missing_is_not_zero(self):
        r=market_row([["2026-11-26",100]],self.now)
        self.assertIsNone(r["monthly"]);self.assertIsNone(r["daily"])
        self.assertIsNone(market_row([],self.now)["daily"])
    def test_quote_and_future(self):
        rows=[["2026-10-26",100],["2026-11-25",108]]
        r=market_row(rows,self.now,110,108,self.now.isoformat())
        self.assertAlmostEqual(r["monthly"],10)
        self.assertEqual(r["points"],[108,110])
        r=market_row(rows,self.now,999,108,(self.now+timedelta(days=1)).isoformat())
        self.assertAlmostEqual(r["monthly"],8)
    def test_chart_uses_previous_session(self):
        ts=[int(datetime(2026,10,26,14,tzinfo=timezone.utc).timestamp()),int(datetime(2026,11,25,14,tzinfo=timezone.utc).timestamp())]
        raw={"chart":{"result":[{"meta":{"exchangeTimezoneName":"America/New_York","regularMarketPrice":110,"regularMarketTime":int(self.now.timestamp()),"chartPreviousClose":80},"timestamp":ts,"indicators":{"quote":[{"close":[100,108]}]}}]}}
        r=yahoo_chart(raw,self.now)
        self.assertAlmostEqual(r["daily"],100*(110/108-1))
        self.assertAlmostEqual(r["monthly"],10)
    def test_weather_date_alignment(self):
        data=[{"datetime":(self.now+timedelta(days=2)).isoformat(),"temperature":22}]
        self.assertEqual([r.get("temperature") for r in daily_weather(data,self.now)],[None,None,22,None,None,None,None])
    def test_boi_rates_and_staleness(self):
        usd={"key":"USD","currentExchangeRate":3.3,"unit":1,"lastUpdate":self.now.isoformat()}
        eur=dict(usd,key="EUR",currentExchangeRate=3.6,lastUpdate=(self.now-timedelta(days=3)).isoformat())
        self.assertEqual(boi_rates([usd,eur],self.now),{"USD":3.3,"EUR":3.6})
        self.assertEqual(boi_rates([dict(usd,unit=100),dict(eur,lastUpdate=(self.now-timedelta(days=8)).isoformat())],self.now),{})
        self.assertEqual(boi_rates([dict(usd,lastUpdate=(self.now+timedelta(seconds=1)).isoformat())],self.now),{})
    def test_home_values(self):
        self.assertEqual(home_state("boiler","off"),"כבוי")
        self.assertEqual(home_state("robot","docked"),"בתחנה")
        self.assertIsNone(home_state("boiler","unknown"))
        self.assertEqual(light_summary(["on","off",None]),"1 דולקות · 1 לא זמין")
        self.assertEqual(light_summary([None]),"לא זמין")
        self.assertEqual(event_key("2026-11-26","  Test  Event "),("2026-11-26","test event"))
    def test_news_old_future_duplicates(self):
        item={"title":"test","source":"example","published":self.now.isoformat()}
        self.assertEqual(len(headlines([item,item,dict(item,title="old",published=(self.now-timedelta(days=2)).isoformat()),dict(item,title="future",published=(self.now+timedelta(seconds=1)).isoformat())],self.now)),1)

if __name__=="__main__":unittest.main()
