from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QRadialGradient

from app.ui.icons import rounded_pen


ART_WIDTH = 140
ART_HEIGHT = 116


def _curve(points: tuple, *, closed: bool = False) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for start, control, end in points[1:]:
        path.cubicTo(QPointF(*start), QPointF(*control), QPointF(*end))
    if closed:
        path.closeSubpath()
    return path


BODY = _curve((
    (21, 72),
    ((19, 49), (35, 29), (55, 25)),
    ((71, 21), (89, 27), (101, 44)),
    ((110, 53), (118, 62), (118, 73)),
    ((118, 92), (100, 101), (72, 101)),
    ((43, 102), (21, 94), (21, 72)),
), closed=True)
TAIL = _curve((
    (104, 69),
    ((110, 62), (121, 62), (128, 54)),
    ((132, 50), (137, 56), (134, 62)),
    ((132, 67), (128, 71), (123, 74)),
    ((132, 74), (137, 77), (134, 81)),
    ((131, 87), (115, 85), (106, 82)),
), closed=True)
LEFT_FLIPPER = _curve((
    (39, 76),
    ((32, 79), (20, 87), (14, 88)),
    ((8, 89), (8, 95), (15, 96)),
    ((29, 98), (40, 93), (45, 88)),
), closed=True)
RIGHT_FLIPPER = _curve((
    (94, 79),
    ((102, 80), (111, 87), (119, 88)),
    ((127, 89), (126, 95), (119, 96)),
    ((105, 97), (94, 91), (92, 87)),
), closed=True)
SMILE = _curve((
    (64, 70),
    ((63, 75), (59, 77), (56, 74)),
    ((59, 78), (63, 77), (64, 72)),
    ((65, 77), (69, 78), (72, 74)),
))


def paint_seal(painter: QPainter, *, blinking: bool, hovering: bool, dark: bool) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    outline = QColor("#304A64" if not dark else "#37516C")
    shadow = QColor("#192D43")
    painter.setPen(Qt.PenStyle.NoPen)
    for x, y, width, height, alpha in ((9, 95, 123, 15, 22), (21, 98, 99, 9, 24)):
        shadow.setAlpha(alpha)
        painter.setBrush(shadow)
        painter.drawEllipse(QRectF(x, y, width, height))

    painter.setPen(rounded_pen(outline, 2.4))
    painter.setBrush(QColor("#8BAFC2"))
    painter.drawPath(TAIL)
    body_color = QRadialGradient(QPointF(50, 49), 75)
    body_color.setColorAt(0, QColor("#F8FBFC"))
    body_color.setColorAt(.55, QColor("#DDEDFA"))
    body_color.setColorAt(1, QColor("#9FBDCF"))
    painter.setBrush(body_color)
    painter.drawPath(BODY)
    painter.setBrush(QColor("#D0E4ED"))
    painter.drawPath(LEFT_FLIPPER)
    painter.setBrush(QColor("#B9D5E3"))
    painter.drawPath(RIGHT_FLIPPER)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#F9FCFD"))
    painter.drawEllipse(QRectF(45, 61, 37, 24))
    painter.setBrush(QColor("#F2ADAF" if hovering else "#EFBDC0"))
    painter.drawEllipse(QRectF(32, 66, 13, 8))
    painter.drawEllipse(QRectF(83, 66, 13, 8))

    for x in (47, 81):
        if blinking:
            painter.setPen(rounded_pen(outline, 2.4))
            painter.drawLine(QPointF(x - 3, 60), QPointF(x + 3, 60))
            painter.setPen(Qt.PenStyle.NoPen)
        else:
            painter.setBrush(QColor("#263E55"))
            painter.drawEllipse(QRectF(x - 4, 54, 8, 11))
            painter.setBrush(QColor("#FAFDFE"))
            painter.drawEllipse(QRectF(x - 2, 55.5, 2.6, 2.7))

    painter.setBrush(QColor("#42637E"))
    painter.drawRoundedRect(QRectF(59.4, 65, 9.2, 5.5), 2.6, 2.6)
    painter.setPen(rounded_pen(outline, 1.4))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(SMILE)
    painter.setPen(Qt.PenStyle.NoPen)
    for x, y in ((94, 44), (101, 48), (96, 51), (103, 55), (109, 58)):
        painter.setBrush(QColor("#A5C3D2"))
        painter.drawEllipse(QRectF(x, y, 3.6, 2.7))


# The original sprite is drawn on a pixel grid, with transparent pixels marked by dots.
MUSHROOM_PIXELS = (
    ".................................",
    ".............kkkkkkk.............",
    "..........kkkrrrrrrrkkk..........",
    "........kkrrhoooohhrrrrkk........",
    ".......krhhoooohcwwcrrrrrk....n..",
    "......krhooohhhcwwwccrrrRRkk.nnn.",
    ".....krhoohhhhhccccccrorrRRRk.n..",
    "....krhoocchhrrrccccrrrrrrRRRk...",
    "...krhhhcwwwcrrrrrorrrrccRRRRk...",
    "...krhhhccccrrrrrrrrrrcwwcRRRRk..",
    "..krhhhhrccrrrrrrrrrrrcccccRRRRk.",
    "..krrrhrrrrrrrccrrrrrRRcccRhRRRk.",
    ".krrrrrrrrrRRRRcRRRRRRRRRRRRRRRk.",
    ".krrrRRRRRRRRRRRRRRRRRRRRRRRRRk..",
    "..kttnnnntnnntnnnntnnntntntttk...",
    "...ktttccncccnccccncccntnttk.....",
    "......ktttttttttttttttttk........",
    ".........kkkkkkkkkkkkkk..........",
    "...........kcccccccctk...........",
    "...........kccccccectk...........",
    "..........kcceccccectk...........",
    "..........kccecccccpptk..........",
    ".........kcppcceccecttk..........",
    "......G.ktcccccceeccttk......G...",
    "....GGG.ktcccccccccttttk...GGGG..",
    "..ggggggsktcwwwwwwctnntksgggggg..",
    "...sggggggskkkkkkkkkkkssgggggss..",
    ".....ssssssssssssssssssssssss....",
    ".................................",
)
MUSHROOM_PALETTE = {
    "k": "#522B3A", "r": "#D24049", "R": "#A92E42", "h": "#EF5B56",
    "o": "#FE826B", "w": "#FFF6D9", "c": "#FFE3B3", "t": "#C79570",
    "n": "#EAB579", "e": "#4C302B", "p": "#EF9F93", "g": "#557B49",
    "G": "#91AD5B", "s": "#38223127",
}


@lru_cache(maxsize=4)
def mushroom_frame(blinking: bool, hovering: bool) -> QImage:
    frame = QImage(len(MUSHROOM_PIXELS[0]), len(MUSHROOM_PIXELS), QImage.Format.Format_ARGB32)
    frame.fill(Qt.GlobalColor.transparent)
    palette = {key: QColor(value) for key, value in MUSHROOM_PALETTE.items()}
    for y, row in enumerate(MUSHROOM_PIXELS):
        for x, pixel in enumerate(row):
            if pixel != ".":
                frame.setPixelColor(x, y, palette[pixel])
    if blinking:
        frame.setPixelColor(13, 20, palette["c"])
        frame.setPixelColor(18, 19, palette["c"])
        frame.setPixelColor(14, 21, palette["e"])
        frame.setPixelColor(17, 20, palette["e"])
    if hovering:
        for x, y in ((11, 22), (12, 22), (19, 21), (20, 21)):
            frame.setPixelColor(x, y, QColor("#E78485"))
    return frame


def paint_mushroom(painter: QPainter, *, blinking: bool, hovering: bool) -> None:
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    painter.drawImage(QRectF(12, 6, 116, 102), mushroom_frame(blinking, hovering))
