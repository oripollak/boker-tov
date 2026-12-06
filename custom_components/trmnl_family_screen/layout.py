"""Render the same 800×480 monochrome frame for the panel and the HA view."""

from base64 import b85decode
from datetime import datetime, timedelta
from io import BytesIO
from math import cos, pi, sin
from pathlib import Path
from unicodedata import bidirectional
from zoneinfo import ZoneInfo
from zlib import decompress

from PIL import Image, ImageDraw, ImageFont, features
from pyluach.dates import GregorianDate
try:
    from .calendar_icons import calendar_icon
    from .personal_agenda import day_heading, day_data, upcoming_school_events
    from .shabbat_mode import shabbat_bounds, shabbat_display_bounds, shabbat_view
    from .content import portion_extended
except ImportError:
    from calendar_icons import calendar_icon
    from personal_agenda import day_heading, day_data, upcoming_school_events
    from shabbat_mode import shabbat_bounds, shabbat_display_bounds, shabbat_view
    from content import portion_extended


SIZE = (800, 480)
CLOCK_WINDOW = (64, 32, 160, 124)  # Exclusive right and bottom. X edges align to panel bytes.
BATTERY_BOX = (20, 454, 89, 471)  # Exclusive right and bottom.
ISRAEL = ZoneInfo("Asia/Jerusalem")
DAY_NAMES = ("יום שני", "יום שלישי", "יום רביעי", "יום חמישי", "יום שישי", "שבת", "יום ראשון")
WEATHER_NAMES = {
    "sunny": "שמש", "clear-night": "לילה בהיר", "partlycloudy": "מעונן חלקית",
    "cloudy": "מעונן", "rainy": "גשם", "light-rain": "טפטוף", "pouring": "גשם חזק",
    "lightning": "ברקים", "lightning-rainy": "סופת רעמים", "snowy": "שלג",
    "snowy-rainy": "גשם ושלג", "fog": "ערפל", "windy": "רוחות", "windy-variant": "רוחות ועננים",
    "hail": "ברד", "exceptional": "מזג אוויר חריג",
}


def israel_time(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value.astimezone(ISRAEL)


def white_shirt_today(now: datetime, child: dict) -> bool:
    now = israel_time(now)
    if now.weekday() == 5:
        return False
    incomplete = child.get("incomplete") or []
    if incomplete is True or not any(row.get("source") not in incomplete for row in child.get("lessons", [])):
        return False
    hebrew = GregorianDate.from_pydate(now.date()).to_heb()
    # Day 30 opens a two-day Rosh Chodesh. 1 Tishrei is Rosh Hashana.
    rosh_chodesh = hebrew.day == 30 or (hebrew.day == 1 and hebrew.month != 7)
    return now.weekday() == 4 or rosh_chodesh


def forecast_for_display(now: datetime, forecasts: list[dict]) -> tuple[str, dict]:
    now = israel_time(now)
    tomorrow = now.hour >= 12
    target = now.date() + timedelta(days=tomorrow)
    for forecast in forecasts:
        try:
            timestamp = datetime.fromisoformat(forecast["datetime"])
            if israel_time(timestamp).date() == target:
                return ("מחר" if tomorrow else "היום"), forecast
        except (KeyError, TypeError, ValueError):
            continue
    return ("מחר" if tomorrow else "היום"), {}


class FamilyScreen:
    def __init__(self, regular: Path, bold: Path, *, variable=False, firmware_renderer=None):
        self.regular, self.bold = regular, bold
        self.variable = variable
        self.firmware_renderer = firmware_renderer
        self.fonts: dict[tuple[int, bool, bool], ImageFont.FreeTypeFont] = {}
        # Do not reorder twice: RAQM already applies the Unicode BiDi algorithm.
        self.raqm = features.check_feature("raqm")

    def font(self, size: int, bold: bool = False, *, basic: bool = False) -> ImageFont.FreeTypeFont:
        key = size, bold, basic
        if key not in self.fonts:
            path = self.bold if bold else self.regular
            source = path
            if not path.is_file():
                encoded = path.with_suffix(".ttf.b85").read_text(encoding="ascii")
                source = BytesIO(decompress(b85decode("".join(encoded.split()))))
            font = ImageFont.truetype(
                source, size, layout_engine=ImageFont.Layout.RAQM if self.raqm and not basic else ImageFont.Layout.BASIC
            )
            if self.variable:
                font.set_variation_by_axes([700 if bold else 500])
            self.fonts[key] = font
        return self.fonts[key]

    def wrap_text(self, draw, value, width, size, *, bold=False, ltr=False):
        font = self.font(size, bold)

        direction = "ltr" if ltr else "rtl"
        options = {"direction": direction} if self.raqm else {}

        def visual(value):
            if self.raqm:
                return value
            from bidi import get_display
            # The fallback BiDi engine retains direction controls in its visual string.
            # Remove them after reordering so BASIC cannot paint missing-glyph boxes.
            ordered = get_display(value, base_dir="L" if ltr else "R")
            controls = {"LRI", "RLI", "FSI", "PDI", "LRE", "RLE", "LRO", "RLO", "PDF"}
            return "".join(ch for ch in ordered if bidirectional(ch) not in controls
                           and ch not in "\u200e\u200f\u061c")

        lines = []
        for paragraph in str(value).splitlines() or [""]:
            line = ""
            for word in paragraph.split():
                combined = f"{line} {word}" if line else word
                if line and draw.textlength(visual(combined), font=font, **options) > width:
                    lines.append(line)
                    line = word
                else:
                    line = combined
            lines.append(line)

        return lines, font, visual, options

    def text(self, draw, value, x, y, width, size, *, bold=False, align="right", rows=1, ltr=False):
        lines, font, visual, options = self.wrap_text(draw, value, width, size, bold=bold, ltr=ltr)
        visible = lines[:rows]
        for index, line in enumerate(visible):
            suffix = "…" if index == rows - 1 and len(lines) > rows else ""
            while draw.textlength(visual(line + suffix), font=font, **options) > width and line:
                line = line[:-1].rstrip()
                suffix = "…"
            draw.text((x, y + index * (size + 5)), visual(line + suffix), font=font, fill=0,
                      anchor="mt" if align == "center" else "rt", **options)

    def fitted_size(self, draw, value, width, preferred, minimum, *, rows=1, bold=False):
        """Choose largest font that fits without ellipsis. Return None if impossible."""
        for size in range(preferred, minimum - 1, -1):
            lines, font, visual, options = self.wrap_text(draw, value, width, size, bold=bold)
            if len(lines) <= rows and all(draw.textlength(visual(line), font=font, **options) <= width for line in lines):
                return size
        return None

    def fitted_text(self, draw, value, x, y, width, preferred, minimum, *, rows=1, bold=False, align="right"):
        size = self.fitted_size(draw, value, width, preferred, minimum, rows=rows, bold=bold)
        self.text(draw, value, x, y, width, size or minimum, bold=bold, align=align, rows=rows)
        return size is not None

    @staticmethod
    def rule(draw, start, end, width=1):
        draw.line((*start, *end), fill=0, width=width)

    def clock_face(self, draw, now):
        # Keep the existing flashed clock bitmap byte-compatible.
        if self.firmware_renderer is not None:
            return self.firmware_renderer.clock_face(draw, now)
        cx, cy = 109, 78

        def point(angle, distance):
            return cx + round(distance * sin(angle)), cy - round(distance * cos(angle))

        for step in range(60):
            angle = step * pi / 30
            self.rule(draw, point(angle, 53 if step % 5 == 0 else 57), point(angle, 61), 2 if step % 5 == 0 else 1)
        for step, label in ((0, "12"), (15, "3"), (30, "6"), (45, "9")):
            x, y = point(step * pi / 30, 44)
            self.text(draw, label, x, y - 6, 25, 12, bold=True, align="center", ltr=True)
        hour_angle = ((now.hour % 12) + now.minute / 60) * pi / 6
        self.rule(draw, (cx, cy), point(hour_angle, 29), 5)
        self.rule(draw, (cx, cy), point(now.minute * pi / 30, 44), 3)
        draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=0)

    def clock(self, draw, now, hebrew_date):
        self.clock_face(draw, now)
        cx = 109
        self.text(draw, DAY_NAMES[now.weekday()], cx, 152, 185, 18, bold=True, align="center")
        self.text(draw, hebrew_date or "התאריך העברי מתעדכן", cx, 177, 186, 15, align="center")
        self.text(draw, now.strftime("%d/%m/%Y"), cx, 197, 185, 14, align="center", ltr=True)

    @staticmethod
    def weather_icon(draw, x, y, condition):
        def sun(sx, sy, radius=11):
            draw.ellipse((sx-radius, sy-radius, sx+radius, sy+radius), fill=255, outline=0, width=2)
            for i in range(8):
                a = i * pi / 4
                draw.line((sx+(radius+4)*cos(a), sy+(radius+4)*sin(a),
                           sx+(radius+9)*cos(a), sy+(radius+9)*sin(a)), fill=0, width=2)

        def cloud():
            draw.polygon([(x+17,y+33), (x+19,y+25), (x+26,y+21), (x+32,y+21), (x+38,y+15),
                          (x+48,y+14), (x+56,y+19), (x+58,y+24), (x+65,y+27), (x+67,y+34),
                          (x+62,y+39), (x+22,y+39)], fill=255, outline=0, width=2)

        if condition == "sunny":
            sun(x + 42, y + 26, 15)
        elif condition == "clear-night":
            draw.ellipse((x+25,y+9,x+58,y+45), fill=0)
            draw.ellipse((x+34,y+3,x+61,y+34), fill=255)
        elif condition in WEATHER_NAMES:
            if condition == "partlycloudy":
                sun(x + 24, y + 16)
            cloud()
            if condition in {"rainy", "light-rain", "pouring", "lightning-rainy", "snowy-rainy", "hail"}:
                drops = (27, 51) if condition == "light-rain" else (25, 36, 47, 58)
                for drop in drops:
                    draw.line((x+drop,y+43,x+drop-4,y+53), fill=0, width=3 if condition == "pouring" else 2)
            if condition in {"lightning", "lightning-rainy"}:
                draw.polygon([(x+48,y+33),(x+38,y+46),(x+46,y+46),(x+39,y+57),(x+56,y+42),(x+48,y+42)], fill=0)
            if condition in {"fog", "windy", "windy-variant"}:
                for yy in (45, 51):
                    draw.line((x+24,y+yy,x+62,y+yy), fill=0, width=2)
            if condition == "snowy":
                for drop in (28,42,56):
                    draw.ellipse((x+drop-2,y+46,x+drop+2,y+50), fill=0)

    def weather(self, draw, now, forecasts):
        label, data = forecast_for_display(now, forecasts)
        self.rule(draw, (20, 221), (197, 221))
        self.text(draw, f"תחזית {label}", 197, 232, 175, 17, bold=True)
        condition = data.get("condition")
        self.weather_icon(draw, 15, 250, condition)
        if not data:
            self.text(draw, "אין תחזית זמינה", 197, 261, 166, 14)
            return
        self.text(draw, WEATHER_NAMES.get(condition, "תחזית חלקית"), 197, 254, 121, 14)
        high, low = data.get("temperature"), data.get("templow")
        temperatures = " / ".join(f"{n:.0f}°" for n in (low, high) if isinstance(n, (int, float)))
        if temperatures:
            self.text(draw, temperatures, 197, 275, 115, 16, bold=True, ltr=True)
        probability, rain = data.get("precipitation_probability"), data.get("precipitation")
        if isinstance(probability, (int, float)) and probability > 0:
            self.text(draw, f"סיכוי לגשם {probability:.0f}%", 197, 298, 120, 14)
        elif isinstance(rain, (int, float)) and rain > 0:
            self.text(draw, f"גשם {rain:g} מ״מ", 197, 298, 120, 14)

    @staticmethod
    def personal_day(agenda, name, day):
        return agenda.get(name, {}).get(day.isoformat(), {})

    @staticmethod
    def event_label(event):
        # LRM isolates the time range in the RTL sentence, also with python-bidi.
        clock = event.get("time", "")
        return (f"\u200e{clock}\u200e · " if clock else "") + event.get("title", "")

    @staticmethod
    def day_rows(child, day, today, personal):
        data = day_data(child, day, today)
        lessons = data.get("lessons", [])
        regular = [row for row in lessons if row.get("source") != "מחוננים"]
        gifted = [row for row in lessons if row.get("source") == "מחוננים"]
        school_rows = []
        if lessons:
            for label, rows in (("מחוננים", gifted), ("בית ספר", regular)):
                if rows and gifted:
                    school_rows.append((label, True))
                for row in rows:
                    school_rows.append((f"{row.get('period', '')} · {row.get('name', '')}", False))
            if data.get("incomplete"):
                school_rows.insert(0, ("מידע לא מלא", True))
        else:
            key = day.isoformat()
            holiday = any(e.get("type") == "holiday" and not e.get("stale")
                          and e.get("date", "") <= key <= e.get("end", "")
                          for e in data.get("events", []))
            status = "חופש" if holiday else ("מתעדכן" if data.get("incomplete") else "אין שיעורים")
            school_rows.append((status, False))

        events = personal.get("events", [])
        notice = {"stale": "יומן לא עדכני", "unavailable": "יומן לא זמין"}.get(personal.get("status"))
        groups = [[(event["title"], False, False)] +
                  ([(event["time"], True, True)] if event.get("time") else []) for event in events]
        return school_rows, notice, groups

    @staticmethod
    def split_width(width, demands, minimum):
        """Share the available width while keeping both columns readable."""
        first = min(width - minimum, max(minimum, round(width / 2 + (demands[0] - demands[1]) / 3)))
        return first, width - first

    def measured_width(self, draw, value, size, *, bold=False, ltr=False):
        lines, font, visual, options = self.wrap_text(draw, value, float("inf"), size, bold=bold, ltr=ltr)
        return max(draw.textlength(visual(line), font=font, **options) for line in lines)

    def day_demand(self, draw, heading, rows):
        school, notice, agenda = rows
        widths = [self.measured_width(draw, value, 16, bold=bold) for value, bold in school]
        widths.extend(self.measured_width(draw, value, 16, bold=bold, ltr=ltr)
                      for group in agenda for value, bold, ltr in group)
        widths.append(self.measured_width(draw, heading, 17, bold=True))
        if notice:
            widths.append(self.measured_width(draw, notice, 15, bold=True))
        widest = sorted((min(250, width) for width in widths), reverse=True)[:3]
        return sum(widest) / len(widest)

    def school_day(self, draw, child, right, width, top, bottom, day, today, offset, personal, *, prepared=None):
        heading = day_heading(day, offset)
        self.fitted_text(draw, heading, right, top, width, 17, 14, bold=True)
        school_rows, notice, groups = prepared if prepared is not None else self.day_rows(child, day, today, personal)
        y = top + 22
        # Reserve room for calendar data and an overflow marker; never split a time/title pair.
        total = sum(len(group) for group in groups) + bool(notice)
        labels = [(value, bold, False) for value, bold in school_rows]
        labels += [row for group in groups for row in group]
        if notice:
            labels.append((notice, True, False))
        # Keep the preferred type in light columns; only dense columns shrink.
        for size in range(17, 13, -1):
            step = size + 4
            capacity = max(0, (bottom - y) // step)
            wide = sum(self.measured_width(draw, value, size - ltr, bold=bold, ltr=ltr) > width
                       for value, bold, ltr in labels)
            if capacity >= len(labels) and (not wide or size <= 15):
                break
        first_event = len(groups[0]) + (len(groups) > 1) if groups else 0
        reserved = min(total, max(first_event + bool(notice), capacity - len(school_rows)), max(0, capacity - 1))
        school_budget = capacity - reserved
        visible = school_rows[:school_budget]
        if len(school_rows) > school_budget and school_budget:
            visible[-1] = ("עוד שיעורים…", False)
        for value, bold in visible:
            self.text(draw, value, right, y, width, size, bold=bold)
            y += step
        remaining = capacity - len(visible)
        if notice and remaining:
            self.text(draw, notice, right, y, width, min(size, 15), bold=True)
            y += step
            remaining -= 1
        for i, group in enumerate(groups):
            more = len(groups) - i
            if len(group) + (1 if more > 1 else 0) > remaining:
                if remaining:
                    self.text(draw, f"עוד {more} אירועים", right, y, width, min(size, 15), bold=True)
                break
            for value, bold, ltr in group:
                self.text(draw, value, right, y, width, size - ltr, bold=bold, ltr=ltr)
                y += step
                remaining -= 1

    def school_layout(self, draw, children, now, notes, agenda, bottom):
        if not children:
            return
        today = now.date()
        days = [today, today + timedelta(days=1)]
        profiles = []
        for child in children[:2]:
            personal = [self.personal_day(agenda, child["name"], day) for day in days]
            tables = [self.day_rows(child, day, today, items) for day, items in zip(days, personal)]
            demand = [self.day_demand(draw, day_heading(day, offset), table)
                      for offset, (day, table) in enumerate(zip(days, tables))]
            note = notes.get(child["name"])
            events = upcoming_school_events(child.get("events", []), today)
            notices = [self.school_event(event) for event in events]
            if note:
                notices.insert(0, note)
            wide = max((self.measured_width(draw, value, 16) for value in notices), default=0)
            demand_width = max(sum(demand), min(310, wide))
            profiles.append((child, personal, tables, demand, note, notices, demand_width))
        widths = self.split_width(528, [p[-1] for p in profiles], 221) if len(profiles) == 2 else (546,)
        edge = 780
        for index, (profile, width) in enumerate(zip(profiles, widths)):
            child, personal, tables, demand, note, notices, _ = profile
            left = edge - width
            shirt = white_shirt_today(now, child)
            self.fitted_text(draw, child["name"], edge, 17, width - 114 if shirt else width,
                             30, 21, bold=True)
            if shirt:
                draw.rounded_rectangle((left, 19, left + 101, 42), radius=5, outline=0)
                self.text(draw, "חולצה לבנה", left + 50, 24, 93, 13, bold=True, align="center")
            self.rule(draw, (left, 52), (edge, 52))
            day_width, next_width = self.split_width(width - 12, demand, 94)
            mid = edge - day_width - 6
            # Start notices earlier when the tables have spare rows; leave room for several notices on busy days.
            row_demand = max(len(rows) + bool(notice) + sum(map(len, groups)) for rows, notice, groups in tables)
            wrap_note = note and row_demand <= 14 and self.measured_width(draw, note, 15) > width
            notice_rows = min(3 if row_demand > 14 else 4, len(notices) + bool(wrap_note))
            table_end = min(bottom - 20 - 21 * notice_rows, max(146, 81 + 20 * row_demand)) if notices else bottom
            self.rule(draw, (mid, 58), (mid, table_end - 3))
            for offset, (day, right, room) in enumerate(zip(days, (edge, mid - 6), (day_width, next_width))):
                self.school_day(draw, child, right, room, 57, table_end - 1, day, today, offset, personal[offset],
                                prepared=tables[offset])
            if notices:
                self.rule(draw, (left, table_end), (edge, table_end))
                self.text(draw, "אירועים והודעות", edge, table_end + 4, width, 15, bold=True)
                limit = notice_rows - bool(wrap_note)
                if len(notices) > limit:
                    notices = notices[:limit - 1] + [f"עוד {len(notices) - limit + 1} הודעות…"]
                y = table_end + 20
                for i, value in enumerate(notices):
                    rows = 2 if i == 0 and wrap_note else 1
                    self.fitted_text(draw, value, edge, y, width, 16, 13, rows=rows)
                    y += 21 * rows
            if index + 1 < len(profiles):
                self.rule(draw, (left - 9, 17), (left - 9, bottom))
            edge = left - 18

    @staticmethod
    def school_event(event):
        date = event.get("date", "")
        stamp = f"{date[8:10]}/{date[5:7]} · " if len(date) == 10 else ""
        return stamp + event.get("name", "")

    def agenda_line(self, agenda, name, day, offset):
        data = self.personal_day(agenda, name, day)
        events = data.get("events", [])
        status = data.get("status")
        if events:
            value = self.event_label(events[0])
            if len(events) > 1:
                value = f"({len(events)} אירועים) " + value
            if status == "stale":
                value = "ישן · " + value
        elif status in ("stale", "unavailable"):
            value = "יומן לא עדכני" if status == "stale" else "יומן לא זמין"
        else:
            value = "אין אירועים" if status == "ok" else "יומן לא מוגדר"
        return ("היום" if offset == 0 else "מחר") + " · " + value

    def torah(self, draw, portion, notes, children, now, agenda=None):
        name = portion.get("name")
        summary, question = portion_extended(name or "")
        summary = summary or portion.get("summary") or "אין פרשת שבוע רגילה בשבת זו."
        question = question or "מה למדנו מקריאת התורה השבוע?"
        title = "שבת שלום · " + (f"פרשת {name}" if name else "קריאת השבת")
        self.fitted_text(draw, title, 507, 25, 540, 27, 22, bold=True, align="center")
        self.fitted_text(draw, summary, 780, 58, 542, 19, 16, rows=5)
        self.fitted_text(draw, "שאלה לשולחן שבת · " + question, 780, 174, 542, 17, 15, bold=True, rows=2)
        self.rule(draw, (234, 213), (780, 213))
        self.text(draw, "אירועים והודעות", 507, 217, 540, 17, bold=True, align="center")
        self.rule(draw, (501, 239), (501, 327))
        for x, child in zip((534, 234), children):
            edge, width = x + 246, 246
            name = child["name"]
            self.text(draw, name, edge, 239, width, 18, bold=True)
            for offset in (0, 1):
                day = now.date() + timedelta(days=offset)
                self.text(draw, self.agenda_line(agenda or {}, name, day, offset),
                          edge, 261 + offset * 18, width, 15)
            note = notes.get(name)
            event = next(iter(upcoming_school_events(child.get("events", []), now.date())), None)
            if note:
                self.text(draw, note, edge, 297, width, 15)
            if event:
                d = event.get("date", "")
                stamp = f"{d[8:10]}/{d[5:7]}" if len(d) == 10 else ""
                self.text(draw, f"{stamp} · {event.get('name', '')}", edge,
                          315 if note else 297, width, 14)

    @staticmethod
    def child_icon(draw, x, y, kind):
        # Original monochrome vector artwork, 40 x 40 pixels.
        if kind == "bear":
            draw.ellipse((x+1,y+1,x+15,y+15), fill=255, outline=0, width=2)
            draw.ellipse((x+25,y+1,x+39,y+15), fill=255, outline=0, width=2)
            draw.ellipse((x+5,y+5,x+12,y+12), outline=0)
            draw.ellipse((x+28,y+5,x+35,y+12), outline=0)
            draw.ellipse((x+4,y+7,x+36,y+38), fill=255, outline=0, width=2)
            for dx in (13,24):
                draw.ellipse((x+dx,y+17,x+dx+3,y+21), fill=0)
            draw.ellipse((x+11,y+23,x+29,y+34), outline=0, width=1)
            draw.ellipse((x+17,y+24,x+23,y+28), fill=0)
            draw.line((x+20,y+28,x+20,y+30), fill=0)
            draw.arc((x+15,y+26,x+20,y+32), 0, 180, fill=0)
            draw.arc((x+20,y+26,x+25,y+32), 0, 180, fill=0)
        else:
            # Butterfly: legacy smile mapping remains valid for existing HA YAML.
            for dx in (0,20):
                draw.ellipse((x+dx+1,y+5,x+dx+19,y+25), fill=255, outline=0, width=2)
                draw.ellipse((x+dx+4,y+22,x+dx+18,y+36), fill=255, outline=0, width=2)
                draw.ellipse((x+dx+7,y+10,x+dx+14,y+17), outline=0, width=2)
                draw.ellipse((x+dx+9,y+26,x+dx+13,y+30), fill=0)
            draw.ellipse((x+17,y+10,x+23,y+35), fill=0)
            draw.line((x+18,y+12,x+12,y+2), fill=0, width=2)
            draw.line((x+22,y+12,x+28,y+2), fill=0, width=2)
            draw.ellipse((x+10,y,x+14,y+4), fill=0)
            draw.ellipse((x+26,y,x+30,y+4), fill=0)

    def younger_layout(self, draw, children, notes, weekend, agenda, now):
        profiles = []
        for child in children[:2]:
            name, place = child["name"], child.get("place", "")
            title = name if weekend or not place else f"{name} · {place}"
            note = notes.get(name)
            days = [self.agenda_line(agenda, name, now.date() + timedelta(days=offset), offset)
                    for offset in (0, 1)] if name in agenda else []
            profiles.append((child, title, note, days))
        if len(profiles) == 2:
            demands = [max(self.measured_width(draw, value, size)
                           for value, size in [(title, 18), (note or "", 15), *((day, 15) for day in days)])
                       for _, title, note, days in profiles]
            widths = self.split_width(742, [min(420, value) for value in demands], 298)
        else:
            widths = (760,)
        rows = max((bool(note) + len(days) for _, _, note, days in profiles), default=0)
        top = 385 if not profiles else max(319, min(340, 389 - (27 + 18 * rows)))
        return profiles, widths, max(332, top) if weekend else top

    def younger_children(self, draw, profiles, widths, top):
        if not profiles:
            return
        self.rule(draw, (20, top), (780, top))
        if len(profiles) == 2:
            mid = 780 - widths[0] - 9
            self.rule(draw, (mid, top + 6), (mid, 382))
        edge = 780
        for (child, title, note, days), width in zip(profiles, widths):
            self.child_icon(draw, edge - width, min(343, top + 6), child.get("icon", "smile"))
            room, y = width - 47, top + 4
            # Shabbat keeps the Torah/event area above the younger children's divider.
            compact = top < 332 and note and days
            inline_note = top >= 332 and note and days
            title_width = min(room - 90, max(100, round(self.measured_width(draw, title, 18, bold=True)))) if inline_note else room
            self.fitted_text(draw, title, edge, y, title_width, 19, 15, bold=True)
            if inline_note:
                self.fitted_text(draw, note, edge - title_width - 7, y + 3, room - title_width - 7, 15, 13)
            y += 19 if compact else 22
            for line in ([note] if note and not inline_note else []) + days:
                self.fitted_text(draw, line, edge, y, room, 15 if compact else 16, 13)
                y += 16 if compact else 18
            edge -= width + 18

    def battery(self, draw, percent, *, box=BATTERY_BOX):
        from math import isfinite
        valid = isinstance(percent, (int, float)) and isfinite(percent) and 0 <= percent <= 100
        left, top, right, _ = box
        draw.rectangle((left, top + 3, left + 23, top + 14), outline=0, width=2)
        draw.rectangle((left + 24, top + 6, left + 26, top + 11), fill=0)
        if valid:
            fill = round(19 * percent / 100)
            if fill:
                draw.rectangle((left + 3, top + 6, left + 2 + fill, top + 11), fill=0)
        self.text(draw, f"{round(percent)}%" if valid else "--%", right - 1, top + 1,
                  right - left - 30, 13, bold=True, ltr=True)

    def render(self, payload: dict, instant: datetime) -> Image.Image:
        now = israel_time(instant)
        image = Image.new("L", SIZE, 255)
        draw = ImageDraw.Draw(image)
        notes = payload.get("notes", {})
        children = payload.get("children", [])
        weekend = payload['shabbat_mode'] if 'shabbat_mode' in payload else shabbat_view(now)
        agenda = payload.get("personal_agenda", {})
        battery = "battery_percent" in payload
        younger, widths, younger_top = self.younger_layout(draw, payload.get("younger", []), notes, weekend, agenda, now)
        self.rule(draw, (217, 17), (217, min(younger_top - 9, 343) if not weekend else 322))
        self.clock(draw, now, payload.get("hebrew_date"))
        self.weather(draw, now, payload.get("forecasts", []))
        if weekend:
            self.torah(draw, payload.get("portion", {}), notes, children, now, agenda)
        else:
            self.school_layout(draw, children, now, notes, agenda, younger_top - 6)
        self.younger_children(draw, younger, widths, younger_top)
        self.rule(draw, (20, 389), (780, 389))
        calendar = payload.get("calendar", {})
        if any(calendar.get(key) for key in ("icon", "events", "times", "omer")):
            battery = self.calendar_footer(image, draw, calendar, payload, battery)
        else:
            if payload.get("fact"):
                self.fitted_text(draw, f"עובדת היום · {payload['fact']}", 780, 398, 760, 18, 15, bold=True, rows=2)
            if payload.get("joke"):
                self.rule(draw, (20, 445), (780, 445))
                self.fitted_text(draw, f"בדיחת היום · {payload['joke']}", 780, 451,
                                 self.footer_width(451, 20, battery), 16, 13)
        if battery:
            self.battery(draw, payload["battery_percent"])
        return self.monochrome(image)

    @staticmethod
    def footer_width(y, height, battery, icon_size=0):
        left = 20
        if icon_size and y < 397 + icon_size and y + height > 397:
            left = 18 + icon_size + 8
        if battery and y < BATTERY_BOX[3] and y + height > BATTERY_BOX[1]:
            left = max(left, BATTERY_BOX[2] + 6)
        return 780 - left

    def calendar_lines(self, draw, groups, size, battery, icon_size):
        rows, y = [], 394
        for value, bold in groups:
            while value:
                width = self.footer_width(y, size + 4, battery, icon_size)
                lines, font, visual, options = self.wrap_text(draw, value, width, size, bold=bold)
                if y + size + 4 > 479 or draw.textlength(visual(lines[0]), font=font, **options) > width:
                    return None
                rows.append((lines[0], y, width, bold))
                y += size + 4
                value = " ".join(lines[1:])
        return rows

    def calendar_footer(self, image, draw, cal, payload, battery=False):
        icon = cal.get("icon", "")
        # Keep the icon's top and left fixed. Shrink it only when sharing the corner.
        icon_size = (53 if battery else 72) if icon else 0
        events = cal.get("events", [])
        event_line = [(" · ".join(events), True)] if events else []
        required = []
        times = cal.get("times", [])
        if times:
            prefix = "זמנים מקומיים · " if cal.get("verified_times") else "זמנים משוערים · "
            required.append((prefix + " | ".join(times), False))
        if cal.get("omer"):
            required.append((cal["omer"], True))
        groups = event_line + required
        for size in range(16, 11, -1):
            rows = self.calendar_lines(draw, groups, size, battery, icon_size)
            if rows is not None:
                break
        if rows is None and battery:
            battery = False
            rows = self.calendar_lines(draw, groups, size, battery, icon_size)
        if rows is None:
            # Calendar times and Omer get the first rows. Mark any omitted information.
            rows = self.calendar_lines(draw, required + [("עוד פרטי לוח…", True)], size, False, icon_size)
            if rows is None:
                rows = [(value + " …", 394 + 16 * i, self.footer_width(394 + 16 * i, 16, False, icon_size), bold)
                        for i, (value, bold) in enumerate(required or event_line)]
        if icon:
            calendar_icon(image, icon, 18, 397, icon_size, cal.get("candles", 0))
        for value, y, width, bold in rows:
            self.text(draw, value, 780, y, width, size, bold=bold)
        y = rows[-1][1] + size + 4 if rows else 394
        if y+17 <= 479:
            if cal.get("memorial"):
                extra="נזכור את הנספים ונכבד את זכרם."
            else:
                extra="עובדת היום · " + payload.get("fact", "") if payload.get("fact") else ""
            width = self.footer_width(y, 17, battery, icon_size)
            if extra and self.fitted_size(draw,extra,width,13,12) is not None:
                self.fitted_text(draw,extra,780,y,width,13,12)
                y+=17
        if not cal.get("memorial") and payload.get("joke") and y+17 <= 479:
            joke="בדיחת היום · "+payload["joke"]
            self.fitted_text(draw, joke, 780, y, self.footer_width(y, 17, battery, icon_size), 13, 12)
        return battery

    def refresh_clock(self, background: Image.Image, instant: datetime) -> Image.Image:
        face = Image.new("L", (217, 148), 255)
        self.clock_face(ImageDraw.Draw(face), israel_time(instant))
        frame = background.copy()
        frame.paste(self.monochrome(face.crop(CLOCK_WINDOW)), CLOCK_WINDOW)
        return frame

    @staticmethod
    def monochrome(image: Image.Image) -> Image.Image:
        return image.point(lambda pixel: 255 if pixel >= 145 else 0, mode="1")


def preferred_renderer(fonts: Path) -> FamilyScreen:
    """Rubik for HA text; retain V4 firmware's Noto clock and night assets."""
    legacy = FamilyScreen(fonts / "NotoSansHebrew-Regular.ttf", fonts / "NotoSansHebrew-Bold.ttf")
    path = fonts / "Rubik.ttf"
    return FamilyScreen(path, path, variable=True, firmware_renderer=legacy)


def encode_png(image: Image.Image) -> bytes:
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()
