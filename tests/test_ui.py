import multiprocessing
from handsfree.ui import run_ui

def test_ui_importable():
    # Just verify we can import and the function exists
    assert callable(run_ui)

from PyQt6.QtWidgets import QApplication
from handsfree.ui import CardiogramOrb
import queue

def test_cardiogram_orb_creation():
    app = QApplication.instance() or QApplication([])
    q = queue.Queue()
    orb = CardiogramOrb(q)
    assert orb.isHidden()  # should start hidden
