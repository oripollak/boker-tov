"""Canonical Kit B Rubik digital clock. All geometry is byte-aligned."""
from PIL import Image, ImageDraw
from functools import lru_cache

WINDOW = (8, 4, 616, 180)
WIDTH, HEIGHT = 608, 176
DIGIT_WIDTH = 144  # Use all four fixed cells; eight-pixel glyph margins keep digits separate.
POSITIONS = (0, 144, 320, 464)
COLON_X = 288

@lru_cache(maxsize=40)
def digit(renderer, value):
    image = Image.new("L", (DIGIT_WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(image)
    for size in range(240, 80, -1):
        # Use the same single-glyph rasterization when generating firmware assets.
        font = renderer.font(size, True, basic=True)
        boxes = [draw.textbbox((0, 0), str(n), font=font) for n in range(10)]
        top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
        if max(b[2]-b[0] for b in boxes) <= DIGIT_WIDTH-8 and bottom-top <= HEIGHT-8:
            break
    box = boxes[value]
    draw.text(((DIGIT_WIDTH-(box[2]-box[0]))//2-box[0], (HEIGHT-(bottom-top))//2-top),
              str(value), font=font, fill=0)
    return renderer.monochrome(image)

@lru_cache(maxsize=1)
def colon():
    image = Image.new("1", (32, HEIGHT), 1)
    draw = ImageDraw.Draw(image)
    for y in (58, 114):
        draw.ellipse((6, y, 25, y+19), fill=0)
    return image

def clock_window(renderer, hour, minute):
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError("Invalid clock")
    image = Image.new("1", (WIDTH, HEIGHT), 1)
    for x, ch in zip(POSITIONS, f"{hour:02d}{minute:02d}"):
        image.paste(digit(renderer, int(ch)), (x, 0))
    image.paste(colon(), (COLON_X, 0))
    return image

def patch(renderer, image, instant):
    result = image.copy()
    result.paste(clock_window(renderer, instant.hour, instant.minute), WINDOW[:2])
    return result
