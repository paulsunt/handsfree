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
    assert orb.state == "hidden"

    # Test show
    q.put("show")
    orb.poll_queue()
    assert not orb.isHidden()
    assert orb.state == "capturing"

    # Test processing
    q.put("processing")
    orb.poll_queue()
    assert orb.state == "processing"

    # Test hide
    q.put("hide")
    orb.poll_queue()
    assert orb.isHidden()
    assert orb.state == "hidden"

    # Test volume
    q.put("show")
    q.put("volume:0.5")
    q.put("volume:bad") # bad format shouldn't break the loop
    orb.poll_queue()
    assert orb.state == "capturing"
    assert orb.volumes[-1] == 0.5
