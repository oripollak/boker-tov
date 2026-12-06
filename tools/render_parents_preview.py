"""Render synthetic, actual monochrome Kit B frames. Never access HA."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[1]
COMP=ROOT/"custom_components/trmnl_family_screen"
sys.path.insert(0,str(COMP))
from parents_layout import parent_renderer
from calendar_layer import calendar_payload
from parents_data import MARKETS

def scenario(now,count,shabbat=False,stale=False):
    names=["הורה א׳","הורה ב׳"]
    payload={"parents":names,"personal_agenda":{},"calendar":calendar_payload(now)}
    payload["hebrew_date"]=payload["calendar"]["hebrew_date"]
    titles = (
        "פגישה עם צוות התכנון", "Project review and roadmap discussion",
        "תיאום תכנית העבודה לרבעון הבא עם צוותי הפיתוח והתפעול",
        "בדיקת מסמכים", "Design review", "שיחת תיאום", "הגשת טופס",
        "Budget and planning workshop", "איסוף ציוד", "סיכום העבודה השבועית",
    )
    for index,name in enumerate(names):
        payload["personal_agenda"][name]={}
        for i in (0,1):
            d=now.date()+timedelta(days=i)
            total = (2 + index if i else count - index * 10) if count >= 15 else count
            events = [{"title": titles[(k + index + i) % len(titles)],
                       "time": "" if not k else f"{8 + k // 2:02d}:{30 * (k % 2):02d}"}
                      for k in range(total)]
            payload["personal_agenda"][name][d.isoformat()]={"status":"stale" if stale else "ok","events":events}
    payload.update(temperature=19,condition="partlycloudy",forecasts=[{"datetime":(now+timedelta(days=i)).isoformat(),"condition":("partlycloudy","rainy","rainy","sunny","cloudy","sunny","pouring")[i],"temperature":21+i%3,"templow":13-i%2,"precipitation_probability":70 if i in (1,2,6) else 0} for i in range(7)],battery_percent=78,fx=3.25,fx_eur=3.73,fx_representative=True,
                   markets={n:{"daily":(-1 if i==2 else 1)*0.82,"monthly":(-1 if i==2 else 1)*4.35,"points":[10,12,11,13,12,16,14,15,16,18] if i!=2 else [20,18,19,16,18,14,12,15,10],"stale":stale} for i,n in enumerate(MARKETS)},
                   home_rows=["צפי דוד: חימום ב־16:00","דוד: כבוי","בבית 23° · לחות 48%","רובוט: סיים","תאורה: 2 אורות"],
                   travel_row="זמן נסיעה: 34 דק׳", family_rows=["יום הולדת בעוד 3 ימים","איסוף 16:00 · חוג 17:30","כניסת שבת: 16:15"],
                   shabbat_mode=shabbat,shabbat_rows=["שבת שלום · פרשת השבוע","זמני כניסה ויציאה לדוגמה"])
    if stale:payload.update(forecasts=[],markets={},fx=None,fx_eur=None,battery_percent=None,travel_row="זמן נסיעה: לא זמין")
    return payload

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    renderer=parent_renderer(COMP/"fonts")
    now=datetime(2026,11,26,12,25,tzinfo=timezone.utc)
    for name,count,delta,shabbat,stale in (("weekday",2,0,False,False),("busy",15,0,False,False),("empty",0,0,False,False),("shabbat",1,2,True,False),("unavailable",1,0,False,True)):
        instant=now+timedelta(days=delta)
        renderer.render(scenario(instant,count,shabbat,stale),instant).save(a.output/(name+".png"))
    print("5 synthetic Kit B previews generated")
if __name__=="__main__":main()
