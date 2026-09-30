"""
hand_tracker.py
----------------
MediaPipe HandLandmarker wrapper for the ISL Communication Assistant.

This version uses the current MediaPipe Tasks API and supports:
- Up to 2 hands
- VIDEO running mode
- 21 landmarks per detected hand
- Safe drawing of all detected hands
- BGR OpenCV input
- Normalized landmark coordinates (.x, .y, .z)
"""

import os
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision


# ---------------------------------------------------------------------
# MediaPipe hand landmark model
# ---------------------------------------------------------------------

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "hand_landmarker.task",
)


# ---------------------------------------------------------------------
# Hand skeleton connections
# ---------------------------------------------------------------------
# MediaPipe Tasks API provides the official hand connections.
# We convert them into simple (start, end) index pairs for OpenCV.

HAND_CONNECTIONS = [
    (connection.start, connection.end)
    for connection in vision.HandLandmarksConnections.HAND_CONNECTIONS
]


class HandTracker:
    """
    Detects up to two hands using MediaPipe HandLandmarker.

    detect(frame)
        Input:
            BGR OpenCV frame

        Output:
            [
                [21 landmark objects],
                [21 landmark objects]
            ]

            or [] when no hands are detected.
    """

    def __init__(
        self,
        num_hands=2,
        min_detection_confidence=0.6,
        min_tracking_confidence=0.6,
    ):
        # -------------------------------------------------------------
        # Check model file
        # -------------------------------------------------------------

        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(
                f"\nMediaPipe model not found:\n{MODEL_PATH}\n\n"
                "Make sure hand_landmarker.task is in the project root."
            )

        # -------------------------------------------------------------
        # Create MediaPipe HandLandmarker
        # -------------------------------------------------------------

        base_options = mp_python.BaseOptions(
            model_asset_path=MODEL_PATH
        )

        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

        self.landmarker = vision.HandLandmarker.create_from_options(
            options
        )

        # Used to generate timestamps for VIDEO mode.
        self._start_time = time.time()

        self._last_timestamp_ms = -1

    # -----------------------------------------------------------------
    # Detection
    # -----------------------------------------------------------------

    def detect(self, bgr_frame):
        """
        Detect hands in one BGR OpenCV frame.

        Returns:
            list of hands.

        Each hand contains exactly 21 landmark objects with:
            .x
            .y
            .z

        Coordinates are normalized approximately to 0-1.
        """

        if bgr_frame is None:
            return []

        # Convert BGR -> RGB for MediaPipe.
        rgb = cv2.cvtColor(
            bgr_frame,
            cv2.COLOR_BGR2RGB,
        )

        # Create MediaPipe image.
        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb,
        )

        # VIDEO mode requires monotonically increasing timestamps.
        timestamp_ms = int(
            (time.time() - self._start_time) * 1000
        )

        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1

        self._last_timestamp_ms = timestamp_ms

        # Run MediaPipe.
        result = self.landmarker.detect_for_video(
            mp_image,
            timestamp_ms,
        )

        if result is None:
            return []

        # result.hand_landmarks is already:
        #
        # [
        #     [21 landmarks],
        #     [21 landmarks]
        # ]
        #
        # We return it directly.
        return result.hand_landmarks or []

    # -----------------------------------------------------------------
    # Draw landmarks
    # -----------------------------------------------------------------

    @staticmethod
    def draw_landmarks(frame, hand_landmarks_list):
        """
        Draw all detected hands safely.

        IMPORTANT:
        hand_landmarks_list is a list of hands.

        Example:
            [
                hand_1,   # 21 landmarks
                hand_2    # 21 landmarks
            ]

        Each hand is drawn separately.
        """

        if frame is None:
            return frame

        if not hand_landmarks_list:
            return frame

        height, width = frame.shape[:2]

        for hand in hand_landmarks_list:

            # A valid MediaPipe hand should contain 21 landmarks.
            if hand is None:
                continue

            if len(hand) != 21:
                continue

            points = []

            # ---------------------------------------------------------
            # Convert normalized coordinates -> pixel coordinates
            # ---------------------------------------------------------

            for landmark in hand:
                x = int(landmark.x * width)
                y = int(landmark.y * height)

                # Keep points safely inside the frame.
                x = max(0, min(width - 1, x))
                y = max(0, min(height - 1, y))

                points.append((x, y))

            # ---------------------------------------------------------
            # Draw skeleton
            # ---------------------------------------------------------

            for start_idx, end_idx in HAND_CONNECTIONS:

                if start_idx >= len(points):
                    continue

                if end_idx >= len(points):
                    continue

                cv2.line(
                    frame,
                    points[start_idx],
                    points[end_idx],
                    (0, 200, 0),
                    2,
                    cv2.LINE_AA,
                )

            # ---------------------------------------------------------
            # Draw landmark points
            # ---------------------------------------------------------

            for x, y in points:

                # Outer circle
                cv2.circle(
                    frame,
                    (x, y),
                    6,
                    (0, 120, 0),
                    -1,
                    cv2.LINE_AA,
                )

                # Bright green center
                cv2.circle(
                    frame,
                    (x, y),
                    4,
                    (0, 255, 0),
                    -1,
                    cv2.LINE_AA,
                )

        return frame

    # -----------------------------------------------------------------
    # Close MediaPipe
    # -----------------------------------------------------------------

    def close(self):
        """
        Release the MediaPipe landmarker.
        """

        if getattr(self, "landmarker", None) is not None:
            try:
                self.landmarker.close()
            except Exception:
                pass

            self.landmarker = None

    # -----------------------------------------------------------------
    # Context manager support
    # -----------------------------------------------------------------

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()