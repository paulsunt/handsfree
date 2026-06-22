import multiprocessing
from handsfree.ui import run_ui

def test_ui_importable():
    # Just verify we can import and the function exists
    assert callable(run_ui)
