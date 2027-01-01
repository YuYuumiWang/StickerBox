from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QImage

paths = {
    "shuffle": "M3 6h2c5 0 8 12 13 12h3m-3-3 3 3-3 3M3 18h2c2 0 3.5-1.8 5-4.1M14 10c1.4-2.4 2.8-4 4-4h3m-3-3 3 3-3 3",
    "grid": "M4 3h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1V4q0-1 1-1 M15 3h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1V4q0-1 1-1 M4 14h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1v-5q0-1 1-1 M15 14h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1v-5q0-1 1-1",
    "time": "M21.5 12a9.5 9.5 0 1 0-19 0a9.5 9.5 0 1 0 19 0 M12 6.5V12l3.5 2.5",
    "star": "M12 2.5L15 8.6L21.8 9.6L16.9 14.4L18 21L12 17.8L6 21L7.1 14.4L2.2 9.6L9 8.6Z",
    "play": "M21.5 12a9.5 9.5 0 1 0-19 0a9.5 9.5 0 1 0 19 0 M10 8l6 4-6 4z",
    "note": "M15.5 4.5l4 4 M5 16L17.7 3.3a1.6 1.6 0 0 1 2.3 0l1 1a1.6 1.6 0 0 1 0 2.3L8 19.5L3 21Z M13 21h8",
    "tag": "M3 4Q3 3 4 3h7l10 10q1 1 0 2l-6 6q-1 1-2 0L3 11z M8 7a1 1 0 1 0 0 2a1 1 0 1 0 0-2",
    "trash": "M3 6h18M9 6V3h6v3M5 7l1 12q0 2 2 2h8q2 0 2-2l1-12M10 10v7M14 10v7",
    "db": "M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
    "help": "M21.5 12a9.5 9.5 0 1 0-19 0a9.5 9.5 0 1 0 19 0 M9.2 9a2.9 2.9 0 1 1 4.3 2.5Q12 12.4 12 14M12 17v.2",
    "add": "M12 4v16M4 12h16",
    "close": "M6 6l12 12 M6 18L18 6",
    "up": "M6 15l6-6 6 6",
    "down": "M6 9l6 6 6-6",
    "right": "M9 6l6 6-6 6",
    "left": "M15 6l-6 6 6 6",
    "search": "M18.5 10.5a8 8 0 1 0-16 0a8 8 0 1 0 16 0 M16.4 16.4l5 5",
    "camera": "M2 9q0-2 2-2h3l2-3h6l2 3h3q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z M16 13a4 4 0 1 0-8 0 4 4 0 1 0 8 0",
    "sort": "M3 6h11 M3 11h8M3 16h5M17.5 5v14M14 15.5l3.5 3.5 3.5-3.5",
    "copy": "M11 9h8q2 0 2 2v8q0 2-2 2h-8q-2 0-2-2v-8q0-2 2-2 M15 5V4q0-1-2-1H5q-2 0-2 2v8q0 2 2 2h.5",
    "folder": "M3 18V6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2M3 10h18",
    "photo": "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2M3 17l5-5 4 4 5-6 4 5 M10 8a1.4 1.4 0 1 0-2.8 0a1.4 1.4 0 0 0 2.8 0",
    "paste": "M8 5H6q-2 0-2 2v12q0 2 2 2h12q2 0 2-2V7q0-2-2-2h-2M9 3h6q1 0 1 1v2q0 1-1 1H9q-1 0-1-1V4q0-1 1-1M9 12h6M9 16h5",
    "sync": "M20 9a8.5 8.5 0 0 0-15-2L3 10 M3 5v5h5 M4 15a8.5 8.5 0 0 0 15 2l2-3M21 19v-5h-5",
    "save": "M12 3v12 M7 10l5 5 5-5 M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    "restore": "M4 4v6h6M4 10a8.5 8.5 0 1 1 .5 6",
    "check": "M4 12l5 5L20 6",
    "pin": "M7 3h10M9 3l-1 7-3 3v2h14v-2l-3-3-1-7M12 15v6",
    "scan": "M3 9V5q0-2 2-2h4 M15 3h4q2 0 2 2v4 M21 15v4q0 2-2 2h-4 M9 21H5q-2 0-2-2v-4 M8 12h8",
    "face": "M21.5 12a9.5 9.5 0 1 0-19 0a9.5 9.5 0 1 0 19 0M8.5 9v1M15.5 9v1M8 14q4 5 8 0",
    "compact": "M3 5h3 M10 5h4 M18 5h3 M3 12h3 M10 12h4 M18 12h3 M3 19h3 M10 19h4 M18 19h3",
    "zoom": "M3 9V4h5 M16 4h5v5 M3 15v5h5 M16 20h5v-5 M8 12h8M12 8v8",
}

class Symbols(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, name, size, requestedSize):
        icon, color = name.split("/")[:2]
        fill = "#" + color if icon == "starred" else "none"
        if icon == "starred":
            icon = "star"
        svg = f'<svg viewBox="0 0 24 24" width="64" height="64" xmlns="http://www.w3.org/2000/svg"><path d="{paths.get(icon,"")}" fill="{fill}" stroke="#{color}" stroke-width="{2.9 if icon == "compact" else 1.8}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        image = QImage(80, 80, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        QSvgRenderer(svg.encode()).render(painter)
        painter.end()
        size.setWidth(80)
        size.setHeight(80)
        return image
