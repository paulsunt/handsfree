import multiprocessing
from PyQt6.QtWidgets import QApplication, QWidget

def run_ui(q: multiprocessing.Queue):
    """
    Main entry point for the UI process.
    """
    app = QApplication([])
    window = QWidget()
    window.show()
    # In full implementation, we'd start a QTimer to poll the queue.
    # We will exit immediately for tests if the queue is not passed to run an event loop.
