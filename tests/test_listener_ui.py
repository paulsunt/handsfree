import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import queue
from handsfree.listener import VoiceListener

class MockRecognizer:
    def accept(self, pcm): return "саня запись"
    def reset(self): pass

class MockMatcher:
    def matches(self, text): return "саня" in text

class MockEndpointer:
    def start(self, now): pass
    def update(self, now, has_speech): pass
    def should_stop(self, now): return True

class MockFb:
    def start(self): pass
    def stop(self): pass
    def error(self): pass

class MockBusy:
    def acquire(self, blocking=False): return True
    def release(self): pass
    def locked(self): return False

def test_listener_sends_ui_messages():
    q = queue.Queue()
    v = VoiceListener(
        recognizer=MockRecognizer(),
        matcher=MockMatcher(),
        endpointer=MockEndpointer(),
        fb=MockFb(),
        busy=MockBusy(),
        on_capture=lambda x: None,
        ui_queue=q
    )
    v.feed(b"\x00" * 480) # Triggers matches() -> starts capturing
    assert q.get_nowait() == "show"
    
    v.feed(b"\x00" * 480) # Capturing block, endpointer says stop -> processing
    msg1 = q.get_nowait()
    assert msg1.startswith("volume:")
    assert q.get_nowait() == "processing"

def test_listener_abort_sends_hide():
    q = queue.Queue()
    v = VoiceListener(
        recognizer=MockRecognizer(),
        matcher=MockMatcher(),
        endpointer=MockEndpointer(),
        fb=MockFb(),
        busy=MockBusy(),
        on_capture=lambda x: None,
        ui_queue=q
    )
    v.feed(b"\x00" * 480) # Triggers matches() -> starts capturing
    assert q.get_nowait() == "show"
    v.abort()
    assert q.get_nowait() == "hide"
