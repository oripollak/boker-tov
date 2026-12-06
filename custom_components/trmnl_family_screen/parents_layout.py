"""800x480 parent profile. Uses the existing Rubik, RTL, battery and weather helpers."""
from datetime import timedelta
from PIL import Image, ImageDraw
try:
    from .layout import FamilyScreen, SIZE, DAY_NAMES, WEATHER_NAMES, israel_time
    from .parents_clock import patch, clock_window, WINDOW
    from .parents_data import daily_weather, MARKETS, number
except ImportError:
    from layout import FamilyScreen, SIZE, DAY_NAMES, WEATHER_NAMES, israel_time
    from parents_clock import patch, clock_window, WINDOW
    from parents_data import daily_weather, MARKETS, number

MONTHS = ("ינואר","פברואר","מרץ","אפריל","מאי","יוני","יולי","אוגוסט","ספטמבר","אוקטובר","נובמבר","דצמבר")
AGENDA_TOP = 212
AGENDA_HEADER = 17
AGENDA_MIN_FONT = 14
AGENDA_MIN_STEP = AGENDA_MIN_FONT + 2

def pct(value):
    n = number(value)
    return f"{n:+.2f}%" if n is not None else "—"

class ParentsScreen(FamilyScreen):
    def refresh_clock(self, background, instant):
        return patch(self, background, israel_time(instant))

    def row(self, d, value, right, y, width, size=15, bold=False, ltr=False):
        self.text(d, value, right, y, width, size, bold=bold, ltr=ltr)

    def adaptive_rows(self, d, rows, width, height, preferred=16, minimum=13):
        """Largest readable body size which fits both the row budget and line width."""
        for size in range(preferred,minimum-1,-1):
            step=size+2
            slots=max(0,height//step)
            if len(rows)<=slots and all(self.measured_width(d,v,size)<=width for v in rows):
                return size,step,slots
        return minimum,minimum+2,max(0,height//(minimum+2))

    def sparkline(self, d, points, x, y, w=66, h=12):
        vals = [number(v) for v in points] if isinstance(points, list) else []
        if len(vals)<2 or None in vals:
            self.row(d,"—",x+w,y,w,12,ltr=True)
            return
        lo, hi = min(vals), max(vals)
        xy = [(x+round(i*(w-1)/(len(vals)-1)),
               y+(h//2 if hi==lo else round((hi-v)*(h-1)/(hi-lo)))) for i,v in enumerate(vals)]
        d.line(xy, fill=0, width=1)

    @staticmethod
    def agenda_day(agenda, day):
        data = agenda.get(day.isoformat(), {})
        status = data.get("status", "unavailable")
        if status == "unavailable":
            return status, [("יומן לא זמין", "")]
        events = data.get("events", [])
        return status, [(event.get("title", ""), (event.get("time") or "").split("–")[0])
                        for event in events] or [("אין אירועים", "")]

    def draw_agenda_column(self, d, sections, right, width, height):
        # Count every visible event before assigning space to wrapped titles.
        row_count = sum(len(rows) for _, rows in sections)
        budget = height - AGENDA_HEADER * len(sections)
        best = None
        for size in range(17, AGENDA_MIN_FONT - 1, -1):
            step = size + 2
            if row_count * step > budget:
                continue
            time_size = max(12, size - 2)
            time_width = round(self.measured_width(d, "00:00", time_size, bold=True, ltr=True)) + 5
            spare = budget - row_count * step
            choices = []
            complete = 0
            for _, rows in sections:
                for title, time in rows:
                    offset = time_width if time else 0
                    available = width - offset
                    lines = 1
                    fits = self.fitted_size(d, title, available, size, size) is not None
                    if not fits and spare >= size + 5:
                        fits = self.fitted_size(d, title, available, size, size, rows=2) is not None
                        if fits:
                            lines = 2
                            spare -= size + 5
                    choices.append((offset, lines))
                    complete += int(fits)
            score = (complete, size)
            if best is None or score > best[0]:
                best = (score, time_size, time_width, choices)
            if complete == row_count:
                break
        (_, size), time_size, time_width, choices = best
        positions = iter(choices)
        y = AGENDA_TOP
        for label, rows in sections:
            self.row(d, label, right, y, width, 14, True)
            y += AGENDA_HEADER
            for title, time in rows:
                offset, lines = next(positions)
                if time:
                    self.row(d, time, right, y, time_width - 2, time_size, True, True)
                if lines == 1:
                    self.row(d, title, right - offset, y, width - offset, size)
                else:
                    self.text(d, title, right - offset, y, width - offset, size, rows=lines)
                y += size + 2 + (lines - 1) * (size + 5)
        return y

    def draw_agendas(self, d, payload, today, max_bottom):
        names = payload.get("parents", ("הורה א׳", "הורה ב׳"))
        agendas = payload.get("personal_agenda", {})
        statuses, today_rows = zip(*(self.agenda_day(agendas.get(name, {}), today) for name in names))
        height = max_bottom - AGENDA_TOP - 3
        capacity = (height - AGENDA_HEADER) // AGENDA_MIN_STEP
        visible = [rows[:capacity] for rows in today_rows]
        remaining = [rows[capacity:] for rows in today_rows]
        continuations = [[], []]
        # A busy parent can continue in unused rows under the other parent's day.
        for index in range(2):
            other = 1 - index
            spare = (height - 2 * AGENDA_HEADER) // AGENDA_MIN_STEP - len(visible[other])
            if spare > 0 and remaining[index]:
                continuations[other] = remaining[index][:spare]
                remaining[index] = remaining[index][spare:]
        tomorrow_allowed = not any(remaining) and "unavailable" not in statuses
        columns = []
        for index, name in enumerate(names):
            sections = []

            def heading(label, status, omitted):
                stale = " · לא מעודכן" if status == "stale" else ""
                overflow = f" · +{omitted} אירועים" if omitted else ""
                return label + stale + overflow

            sections.append((heading("היום", statuses[index], len(remaining[index])), visible[index]))
            if continuations[index]:
                other = 1 - index
                sections.append((heading(f"המשך היום · {names[other]}", statuses[other], 0),
                                 continuations[index]))
            if tomorrow_allowed:
                spare = (height - (len(sections) + 1) * AGENDA_HEADER) // AGENDA_MIN_STEP
                spare -= sum(len(rows) for _, rows in sections)
                if spare > 0:
                    status, rows = self.agenda_day(agendas.get(name, {}), today + timedelta(days=1))
                    sections.append((heading("מחר", status, max(0, len(rows) - spare)), rows[:spare]))
            columns.append(sections)
        demand = []
        for sections in columns:
            widths = [self.measured_width(d, title, 16) + (49 if time else 0)
                      for _, rows in sections for title, time in rows]
            demand.append(sum(sorted((min(530, width) for width in widths), reverse=True)[:3]))
        right_width, _ = self.split_width(760, demand, 266)
        boundary = 788 - right_width
        ends = []
        for name, sections, right, left in zip(names, columns, (780, boundary - 8), (boundary + 8, 12)):
            self.fitted_text(d, name, right, 187, right - left, 23, 18, bold=True)
            ends.append(self.draw_agenda_column(d, sections, right, right - left, height))
        bottom = max(266, max(ends) + 3)
        self.rule(d, (boundary, 188), (boundary, bottom - 4))
        return bottom

    def render(self, payload, instant):
        now=israel_time(instant)
        im=Image.new("L", SIZE, 255)
        d=ImageDraw.Draw(im)
        im.paste(clock_window(self,now.hour,now.minute).convert("L"), WINDOW[:2])
        # Double-size clock at left; compact five-day forecast at right.
        self.fitted_text(d,DAY_NAMES[now.weekday()],788,5,164,24,16,bold=True)
        date=f"{now.day} ב{MONTHS[now.month-1]}"
        self.fitted_text(d,date,788,29,164,22,15,bold=True)
        self.fitted_text(d,payload.get("hebrew_date") or "תאריך עברי לא זמין",788,52,164,15,13)
        current=number(payload.get("temperature"))
        cond=WEATHER_NAMES.get(payload.get("condition"),"")
        self.fitted_text(d," · ".join(v for v in (f"כעת {current:.0f}°" if current is not None else "",cond) if v) or "מזג אוויר לא זמין",788,69,164,15,12)
        self.rule(d,(620,5),(620,179))
        for i,day in enumerate(daily_weather(payload.get("forecasts"),now)[:5]):
            y=85+i*19
            label="היום" if not i else DAY_NAMES[(now.weekday()+i)%7].replace("יום ","")
            self.fitted_text(d,label,788,y,53,15,13,bold=i==0)
            if day:
                tile=Image.new("L",(84,58),255)
                self.weather_icon(ImageDraw.Draw(tile),0,0,day.get("condition"))
                im.paste(tile.resize((28,19),Image.Resampling.LANCZOS),(704,y))
                hi,lo=number(day.get("temperature")),number(day.get("templow"))
                temps="/".join(f"{v:.0f}°" if v is not None else "—" for v in (hi,lo))
                self.row(d,temps,701,y,77,15,True,True)
            else:
                self.row(d,"—",701,y,77,15,ltr=True)
            if i<4:self.rule(d,(624,y+18),(788,y+18))
        self.rule(d,(12,183),(788,183),2)
        shabbat = bool(payload.get("shabbat_mode"))
        bottom = 474
        # Reserve the FX line and room for at least the weekday rows that could
        # fit with the former footer. Keep the dedicated Shabbat footer.
        modules_height = max(104, 24 + 15 * min(6, max(len(payload.get("home_rows", [])),
                                                     len(payload.get("family_rows", [])))))
        cal_bottom = self.draw_agendas(d, payload, now.date(), 327 if shabbat else bottom - 5 - modules_height)
        self.rule(d,(12,cal_bottom),(788,cal_bottom),2)
        top=cal_bottom+5
        # Shabbat uses the reclaimed market/traffic space for calendar and family.
        if shabbat:
            self.row(d,"שבת וחג",780,top,378,20,True)
            self.row(d,"משפחה",388,top,370,20,True)
            self.rule(d,(400,top),(400,432))
            left_rows = payload.get("family_rows", [])
            right_rows=payload.get("shabbat_rows",[]) or ["שבת שלום"]
            for right,width,rows in ((780,372,right_rows),(388,365,left_rows)):
                slots=max(1,(432-top-26)//19)
                shown=rows if len(rows)<=slots else rows[:max(0,slots-1)]
                for i,v in enumerate(shown):
                    self.row(d,v,right,top+26+i*19,width,15)
                if len(shown)<len(rows):
                    self.row(d,f"+{len(rows)-len(shown)} פריטים",right,top+26+len(shown)*19,width,13)
            self.rule(d,(12,435),(788,435),2)
            self.row(d,"שבת שלום",780,442,678,22,True)
            self.battery(d,payload.get("battery_percent"), box=(12, 456, 81, 473))
            return self.monochrome(im)
        # Compact market block: only daily/monthly change and a monthly sparkline.
        market=payload.get("markets",{})
        # Market occupies the central column; family occupies the left column.
        self.rule(d,(274,top),(274,bottom-3))
        self.row(d,"שוק ההון",518,top,145,15,True)
        if payload.get("fx_representative"):
            self.row(d,"מט״ח יציג",369,top+3,90,10)
        self.row(d,"יומי",397,top+18,53,11,True)
        self.row(d,"חודשי",456,top+18,57,11,True)
        self.row(d,"30 יום",518,top+18,58,11,True)
        labels={"Russell 2000":"R2000"}
        for i,name in enumerate(MARKETS):
            y=top+32+i*15
            row=market.get(name,{})
            label=labels.get(name,name)+("*" if row.get("stale") else "")
            self.row(d,label,344,y,65,11,True,True)
            self.row(d,pct(row.get("daily")),397,y,53,12,ltr=True)
            self.row(d,pct(row.get("monthly")),456,y,57,12,ltr=True)
            self.sparkline(d,row.get("points",[]),464,y+1,54,11)
        # Both currencies share a single compact line, even with a busy calendar.
        usd,eur=number(payload.get("fx")),number(payload.get("fx_eur"))
        def rate(v):
            return f"{v:.2f}" if v is not None and v>0 else "—"
        self.row(d,f"$ {rate(usd)} ₪   |   € {rate(eur)} ₪",518,top+90,239,11,True,True)
        self.battery(d, payload.get("battery_percent"), box=(12, 456, 81, 473))
        # Only the small battery rectangle (plus a six-pixel buffer) is reserved.
        # Family rows that reach its height can still use the rest of that column.
        family_rows = payload.get("family_rows", [])
        if travel := payload.get("travel_row"):
            family_rows = [travel, *family_rows]
        for right,left,title,rows in ((263,12,"משפחה ודרך",family_rows),
                                     (780,536,"מצב הבית",payload.get("home_rows",[]))):
            if left != 12:
                self.rule(d,(left-5,top),(left-5,bottom-3))
            self.row(d,title,right,top,right-left,19,True)
            size,step,slots=self.adaptive_rows(d,rows,right-left,bottom-top-24)
            slots=max(1,slots)
            shown=rows if len(rows)<=slots else rows[:max(0,slots-1)]
            def module_row(value, i):
                y = top + 23 + i * step
                row_left = 87 if left == 12 and y + size + 5 > 456 else left
                self.row(d,value,right,y,right-row_left,size)
            for i,v in enumerate(shown):
                module_row(v, i)
            if len(shown)<len(rows):
                module_row(f"+{len(rows)-len(shown)} פריטים", len(shown))
        return self.monochrome(im)

def parent_renderer(fonts):
    legacy=FamilyScreen(fonts/"NotoSansHebrew-Regular.ttf",fonts/"NotoSansHebrew-Bold.ttf")
    rubik=fonts/"Rubik.ttf"
    return ParentsScreen(rubik,rubik,variable=True,firmware_renderer=legacy)
