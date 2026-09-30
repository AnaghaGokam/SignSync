import math
import time
import threading
import queue


class AirTouchController:
    """Dwell + pinch controller for real Tkinter button activation."""
    def __init__(self, dwell_seconds=0.55, pinch_distance=0.065, cooldown=0.9):
        self.dwell_seconds = dwell_seconds
        self.pinch_distance = pinch_distance
        self.cooldown = cooldown
        self.hover_widget = None
        self.hover_since = None
        self.last_click = 0.0
        self.pinch_was_down = False

    @staticmethod
    def distance(a, b):
        if a is None or b is None:
            return 999.0
        return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))

    def reset(self):
        self.hover_widget = None
        self.hover_since = None
        self.pinch_was_down = False

    def update(self, widget, fingertip, thumb_tip, now=None):
        now = time.monotonic() if now is None else now
        if widget is None:
            self.reset()
            return False, 0.0
        if widget is not self.hover_widget:
            self.hover_widget = widget
            self.hover_since = now
            self.pinch_was_down = False
        dwell = max(0.0, now - (self.hover_since or now))
        pinch = self.distance(fingertip, thumb_tip) <= self.pinch_distance
        activated = False
        if pinch and not self.pinch_was_down and dwell >= self.dwell_seconds and now - self.last_click >= self.cooldown:
            try:
                state = str(widget.cget("state"))
            except Exception:
                state = "normal"
            if state != "disabled":
                try:
                    widget.invoke()
                    self.last_click = now
                    activated = True
                except Exception:
                    pass
        self.pinch_was_down = pinch
        ratio = min(1.0, dwell / self.dwell_seconds) if self.dwell_seconds else 1.0
        return activated, ratio


class AirTouchWorker(threading.Thread):
    """Runs MediaPipe hand tracking off the Tkinter/UI thread.

    The worker receives the latest camera frame and reports fingertip/thumb
    coordinates in normalized 0..1 camera coordinates. It intentionally uses
    the existing project HandTracker so the recognition model is untouched.
    """
    def __init__(self, frame_queue, result_queue, task_stop_event):
        super().__init__(daemon=True)
        self.frame_queue = frame_queue
        self.result_queue = result_queue
        self.task_stop_event = task_stop_event

    def run(self):
        try:
            from hand_tracker import HandTracker
            tracker = HandTracker(num_hands=1, min_detection_confidence=0.45, min_tracking_confidence=0.45)
        except Exception as exc:
            self._put({"error": exc})
            return

        while not self.task_stop_event.is_set():
            try:
                frame = self.frame_queue.get(timeout=0.15)
            except queue.Empty:
                continue
            if frame is None:
                continue
            try:
                hands = tracker.detect(frame)
                if not hands:
                    self._put({"hand": False})
                    continue
                hand = hands[0]
                if len(hand) < 21:
                    self._put({"hand": False})
                    continue
                index = hand[8]
                thumb = hand[4]
                # Require the two landmarks to have valid normalized coordinates.
                fx = float(index.x); fy = float(index.y)
                tx = float(thumb.x); ty = float(thumb.y)
                if not all(math.isfinite(v) for v in (fx, fy, tx, ty)):
                    self._put({"hand": False})
                    continue
                self._put({
                    "hand": True,
                    "fingertip": (max(0.0, min(1.0, fx)), max(0.0, min(1.0, fy))),
                    "thumb": (max(0.0, min(1.0, tx)), max(0.0, min(1.0, ty))),
                    "pinch_distance": math.hypot(fx-tx, fy-ty),
                })
            except Exception as exc:
                self._put({"error": exc})

        try:
            tracker.close()
        except Exception:
            pass

    def _put(self, value):
        try:
            self.result_queue.put_nowait(value)
        except queue.Full:
            try:
                self.result_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.result_queue.put_nowait(value)
            except queue.Full:
                pass
