"""
Line icons drawn with QPainter (no icon files to ship). All take a 20x20 box.
"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainter, QPainterPath, QPen


def _pen(p: QPainter, color, w=1.6):
    pen = QPen(color, w)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def draw_icon(p: QPainter, name: str, box: QRectF, color):
    p.save()
    p.translate(box.center())
    s = min(box.width(), box.height()) / 20.0
    p.scale(s, s)
    p.translate(-10, -10)
    _pen(p, color)
    fn = _ICONS.get(name)
    if fn:
        fn(p, color)
    p.restore()


def _eye(p, c):
    path = QPainterPath()
    path.moveTo(2, 10)
    path.cubicTo(5, 4.5, 15, 4.5, 18, 10)
    path.cubicTo(15, 15.5, 5, 15.5, 2, 10)
    p.drawPath(path)
    p.drawEllipse(QPointF(10, 10), 2.6, 2.6)


def _eye_off(p, c):
    _eye(p, c)
    p.drawLine(QPointF(3.5, 16.5), QPointF(16.5, 3.5))


def _copy(p, c):
    p.drawRoundedRect(QRectF(7, 7, 9.5, 9.5), 2, 2)
    path = QPainterPath()
    path.moveTo(3.5, 12.5)
    path.lineTo(3.5, 5.5)
    path.quadTo(3.5, 3.5, 5.5, 3.5)
    path.lineTo(12.5, 3.5)
    p.drawPath(path)


def _dice(p, c):
    p.drawRoundedRect(QRectF(3.5, 3.5, 13, 13), 3, 3)
    p.setBrush(c)
    p.setPen(Qt.PenStyle.NoPen)
    for x, y in ((7, 7), (13, 13), (10, 10), (13, 7), (7, 13)):
        p.drawEllipse(QPointF(x, y), 1.15, 1.15)


def _more(p, c):
    p.setBrush(c)
    p.setPen(Qt.PenStyle.NoPen)
    for x in (4.5, 10, 15.5):
        p.drawEllipse(QPointF(x, 10), 1.5, 1.5)


def _lock(p, c):
    p.drawRoundedRect(QRectF(4.5, 9, 11, 8), 2, 2)
    p.drawArc(QRectF(6.5, 3.5, 7, 9), 0, 180 * 16)


def _unlock(p, c):
    p.drawRoundedRect(QRectF(4.5, 9, 11, 8), 2, 2)
    path = QPainterPath()
    path.moveTo(6.5, 9)
    path.lineTo(6.5, 6)
    path.arcTo(QRectF(6.5, 2.5, 7, 7), 180, -165)
    p.drawPath(path)


def _close(p, c):
    p.drawLine(QPointF(5, 5), QPointF(15, 15))
    p.drawLine(QPointF(15, 5), QPointF(5, 15))


def _minimize(p, c):
    p.drawLine(QPointF(5, 10.5), QPointF(15, 10.5))


def _maximize(p, c):
    p.drawRoundedRect(QRectF(5, 5, 10, 10), 1.5, 1.5)


def _restore(p, c):
    p.drawRoundedRect(QRectF(5, 7, 8, 8), 1.5, 1.5)
    p.drawLine(QPointF(7, 5), QPointF(15, 5))
    p.drawLine(QPointF(15, 5), QPointF(15, 13))


def _image(p, c):
    p.drawRoundedRect(QRectF(2.5, 4, 15, 12), 2.5, 2.5)
    path = QPainterPath()
    path.moveTo(3, 14.5)
    path.lineTo(8, 9.5)
    path.lineTo(11.5, 13)
    path.lineTo(13.5, 11)
    path.lineTo(17, 14.5)
    p.drawPath(path)
    p.drawEllipse(QPointF(13, 7.5), 1.3, 1.3)


def _arrow(p, c):
    p.drawLine(QPointF(3, 10), QPointF(16, 10))
    p.drawLine(QPointF(11.5, 5.5), QPointF(16, 10))
    p.drawLine(QPointF(11.5, 14.5), QPointF(16, 10))


def _check(p, c):
    p.drawLine(QPointF(4.5, 10.5), QPointF(8.5, 14.5))
    p.drawLine(QPointF(8.5, 14.5), QPointF(15.5, 5.5))


def _alert(p, c):
    p.drawEllipse(QPointF(10, 10), 7.5, 7.5)
    p.drawLine(QPointF(10, 6), QPointF(10, 11))
    p.drawPoint(QPointF(10, 14))


def _chevron_down(p, c):
    p.drawLine(QPointF(5, 8), QPointF(10, 13))
    p.drawLine(QPointF(10, 13), QPointF(15, 8))


def _save(p, c):
    p.drawLine(QPointF(10, 3.5), QPointF(10, 12.5))
    p.drawLine(QPointF(6, 8.5), QPointF(10, 12.5))
    p.drawLine(QPointF(14, 8.5), QPointF(10, 12.5))
    path = QPainterPath()
    path.moveTo(3.5, 12.5)
    path.lineTo(3.5, 15)
    path.quadTo(3.5, 16.5, 5, 16.5)
    path.lineTo(15, 16.5)
    path.quadTo(16.5, 16.5, 16.5, 15)
    path.lineTo(16.5, 12.5)
    p.drawPath(path)


def _folder(p, c):
    path = QPainterPath()
    path.moveTo(2.5, 15)
    path.lineTo(2.5, 5.5)
    path.quadTo(2.5, 4, 4, 4)
    path.lineTo(7.5, 4)
    path.lineTo(9.5, 6)
    path.lineTo(16, 6)
    path.quadTo(17.5, 6, 17.5, 7.5)
    path.lineTo(17.5, 15)
    path.quadTo(17.5, 16.5, 16, 16.5)
    path.lineTo(4, 16.5)
    path.quadTo(2.5, 16.5, 2.5, 15)
    p.drawPath(path)


def _expand(p, c):
    for (a, b, d) in (((3.5, 8), (3.5, 3.5), (8, 3.5)), ((12, 3.5), (16.5, 3.5), (16.5, 8)),
                      ((16.5, 12), (16.5, 16.5), (12, 16.5)), ((8, 16.5), (3.5, 16.5), (3.5, 12))):
        path = QPainterPath()
        path.moveTo(*a)
        path.lineTo(*b)
        path.lineTo(*d)
        p.drawPath(path)


def _swap_left(p, c):
    # result -> original
    p.drawLine(QPointF(16.5, 10), QPointF(4, 10))
    p.drawLine(QPointF(8.5, 5.5), QPointF(4, 10))
    p.drawLine(QPointF(8.5, 14.5), QPointF(4, 10))


def _trash(p, c):
    p.drawLine(QPointF(3.5, 5.5), QPointF(16.5, 5.5))
    p.drawLine(QPointF(8, 5.5), QPointF(8.5, 3.5))
    p.drawLine(QPointF(8.5, 3.5), QPointF(11.5, 3.5))
    p.drawLine(QPointF(11.5, 3.5), QPointF(12, 5.5))
    path = QPainterPath()
    path.moveTo(5, 5.5)
    path.lineTo(6, 16.5)
    path.lineTo(14, 16.5)
    path.lineTo(15, 5.5)
    p.drawPath(path)


def _gear(p, c):
    import math
    p.drawEllipse(QPointF(10, 10), 2.6, 2.6)
    path = QPainterPath()
    for i in range(16):
        a = i * math.pi / 8
        r = 7 if i % 2 == 0 else 5.4
        pt = QPointF(10 + r * math.cos(a), 10 + r * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.drawPath(path)


_ICONS = {
    "chevron-down": _chevron_down, "save": _save, "folder": _folder, "expand": _expand,
    "swap-left": _swap_left, "trash": _trash, "gear": _gear,
    "eye": _eye, "eye-off": _eye_off, "copy": _copy, "dice": _dice, "more": _more,
    "lock": _lock, "unlock": _unlock, "close": _close, "minimize": _minimize, "maximize": _maximize,
    "restore": _restore, "image": _image, "arrow": _arrow, "check": _check, "alert": _alert,
}
