import sys
import queue
import multiprocessing
import math
import random
import collections
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QTimer, QPointF
from PyQt6.QtGui import QPainter, QPen, QColor, QPolygonF

class CardiogramOrb(QWidget):
    def __init__(self, q):
        super().__init__()
        self.q = q
        self.state = "hidden"  # hidden, capturing, processing
        self.volumes = collections.deque([0] * 50, maxlen=50)
        
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(120, 120)
        
        # Position in top right corner (approximate, adjust as needed)
        # self.move(100, 100) # Let it float top right

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start(50)

    def poll_queue(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
                
            try:
                if msg == "show":
                    self.state = "capturing"
                    self.show()
                elif msg == "hide":
                    self.state = "hidden"
                    self.hide()
                elif msg == "processing":
                    self.state = "processing"
                elif isinstance(msg, str) and msg.startswith("volume:"):
                    if self.state == "capturing":
                        vol = float(msg.split(":")[1])
                        self.volumes.append(vol)
            except (ValueError, IndexError) as e:
                print(f"Error processing message '{msg}': {e}", file=sys.stderr)
            
        if self.state != "hidden":
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw dark orb background
        painter.setBrush(QColor(30, 30, 30, 230))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(10, 10, 100, 100)

        # Draw cardio line or processing animation
        pen = QPen(QColor(255, 50, 100))
        pen.setWidth(3)
        painter.setPen(pen)

        if self.state == "capturing":
            points = []
            width = 80
            for i, vol in enumerate(self.volumes):
                x = 20 + (i / len(self.volumes)) * width
                # Scale volume (0-1 approx) to height jump
                y_offset = (vol * 40) if (i % 2 == 0) else -(vol * 40)
                # Dampen edges
                if i < 5 or i > 45: y_offset = 0
                y = 60 + y_offset
                points.append(QPointF(x, y))
            painter.drawPolyline(QPolygonF(points))
            
        elif self.state == "processing":
            # Just draw a spinning or glowing circle
            pen.setColor(QColor(50, 200, 255))
            painter.setPen(pen)
            painter.drawEllipse(35, 35, 50, 50)


def run_ui(q: multiprocessing.Queue):
    """
    Main entry point for the UI process.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    orb = CardiogramOrb(q)
    # Don't show initially, wait for "show" message
    sys.exit(app.exec())
