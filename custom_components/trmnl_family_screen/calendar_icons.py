"""Original monochrome line drawings; no emoji/font or network dependency."""
from PIL import Image, ImageDraw
import math


def calendar_icon(image, kind, x, y, size=72, candles=0):
    im=Image.new('L',(100,100),255); p=ImageDraw.Draw(im)
    def line(points,w=3): p.line(points,fill=0,width=w,joint='curve')
    def rect(box,fill=None,w=2): p.rectangle(box,fill=fill,outline=0,width=w)
    def ellipse(box,fill=None,w=2): p.ellipse(box,fill=fill,outline=0,width=w)
    def poly(points,fill=None,w=2): p.polygon(points,fill=fill,outline=0,width=w)
    def flame(cx,cy,r=6): poly([(cx,cy-r*2),(cx-r,cy),(cx-r//2,cy+r),(cx+r//2,cy+r),(cx+r,cy)],0)
    def candle(cx,top,bottom,lit=True):
        rect((cx-3,top,cx+3,bottom));
        if lit: flame(cx,top-9,4)
    if kind=='hanukkah':
        # Four arms on either side; the rightmost N are lit. Shamash separate.
        for j,cx in enumerate((7,18,29,40,60,71,82,93)):
            candle(cx,37,54,j>=8-candles and candles>0)
            line([(cx,54),(cx,62),(50,79)],2)
        candle(50,22,62,candles>0); line([(50,62),(50,90)],4);line([(29,90),(71,90)],4)
    elif kind=='shabbat':
        for cx in (30,70):
            candle(cx,30,74);line([(cx,74),(cx,90)],4);line([(cx-15,90),(cx+15,90)],4)
    elif kind=='memorial':
        rect((30,44,70,89));flame(50,26,12);line([(42,50),(58,50)])
    elif kind=='fast':
        poly([(28,24),(72,24),(65,80),(35,80)]);line([(35,54),(65,54)]);ellipse((8,8,92,92),w=4);line([(20,20),(80,80)],5)
    elif kind=='flag':
        rect((10,19,90,81));line([(10,30),(90,30)],5);line([(10,70),(90,70)],5)
        for a in (0,math.pi):
            poly([(50+18*math.sin(a+i*math.tau/3),50-18*math.cos(a+i*math.tau/3)) for i in range(3)],w=2)
    elif kind=='moon':
        ellipse((15,12,85,88),0);p.ellipse((41,2,92,72),fill=255)
    elif kind=='bonfire':
        flame(50,48,20);p.polygon([(50,42),(40,65),(50,77),(60,65)],fill=255);line([(18,90),(82,75)],6);line([(18,75),(82,90)],6)
    elif kind=='matzah':
        rect((12,17,70,77));
        for yy in range(24,75,10):
            for xx in range(19,68,10): ellipse((xx,yy,xx+2,yy+2),0)
        poly([(70,40),(93,40),(88,62),(75,62)]);line([(81,62),(81,86)],3);line([(70,86),(92,86)],3)
    elif kind in ('book','scroll'):
        for a,b in ((10,49),(51,90)):
            rect((a,20,b,82));
            for yy in (33,45,57,69): line([(a+7,yy),(b-7,yy)],2)
        if kind=='scroll':
            for cx in (10,90):line([(cx,9),(cx,94)],5)
    elif kind=='shofar':
        poly([(12,70),(23,85),(45,75),(75,50),(89,12),(66,18),(58,47),(39,64)],0);ellipse((65,8,92,24),255);line([(25,73),(46,63)],2)
    elif kind=='sukkah':
        rect((13,34,87,88));rect((40,54,64,88));
        for k in range(8,94,12):line([(k,15),(k+8,31)],4)
        line([(8,34),(92,34)],4)
    elif kind=='lulav':
        line([(50,92),(50,9)],4)
        for yy in range(23,77,12):line([(50,yy),(30,yy-16)],3);line([(50,yy),(70,yy-16)],3)
        ellipse((68,64,92,91));line([(80,63),(85,55)],2)
    elif kind=='tree':
        rect((44,58,56,90),0);ellipse((12,12,65,67));ellipse((38,10,88,67));
        for cx,cy in ((28,36),(54,22),(72,46)):ellipse((cx-4,cy-4,cx+4,cy+4),0)
    elif kind=='mask':
        poly([(6,30),(24,20),(50,31),(76,20),(94,30),(87,62),(67,68),(50,54),(33,68),(13,62)],0)
        p.ellipse((17,35,42,49),fill=255);p.ellipse((58,35,83,49),fill=255)
    elif kind=='heart':
        ellipse((10,16,54,60),0);ellipse((46,16,90,60),0);poly([(12,45),(88,45),(50,90)],0)
    elif kind=='walls':
        poly([(9,88),(9,27),(23,27),(23,42),(36,42),(36,27),(50,27),(50,42),(64,42),(64,27),(78,27),(78,42),(91,42),(91,88)]);p.arc((38,55,62,83),180,360,fill=0,width=3);line([(38,69),(38,88)],3);line([(62,69),(62,88)],3)
    elif kind=='mountain':
        poly([(5,86),(38,18),(55,48),(72,29),(95,86)]);line([(28,39),(38,48),(47,36)])
    elif kind=='family':
        for cx,cy,r in ((25,24,12),(75,24,12),(50,50,9)):
            ellipse((cx-r,cy-r,cx+r,cy+r));p.arc((cx-r-9,cy+r+3,cx+r+9,94),180,360,fill=0,width=3)
    else:
        rect((12,14,88,91));line([(12,34),(88,34)],3)
        for yy in (43,56,69,82):
            for xx in (23,36,49,62,75):ellipse((xx-2,yy-2,xx+2,yy+2),0)
    image.paste(im.resize((size,size),Image.Resampling.LANCZOS),(x,y))
