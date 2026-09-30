import os
import time
from collections import deque

import cv2
import joblib
import numpy as np

from hand_features import extract_feature_vector


class SignRecognitionCamera:
    def __init__(self, tracker, model_path=None, camera_index=0):
        self.tracker = tracker
        self.camera_index = camera_index

        if model_path is None:
            project_root = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            model_path = os.path.join(
                project_root,
                "models",
                "sign_model.joblib",
            )

        self.model_path = model_path

        self.model = None
        self.encoder = None
        self.feature_count = 126
        self.last_error = None

        self.cap = None
        self.running = False

        # ---------------------------------------------------------
        # FAST / HUMAN-FRIENDLY RECOGNITION
        # ---------------------------------------------------------

        self.confidence_threshold = 0.0
        self.stable_frames_required = 3

        # Minimum time before another word can be accepted.
        self.cooldown_seconds = 0.70

        self.prediction_history = deque(maxlen=5)

        self.last_accepted_label = None
        self.last_accept_time = 0.0

        # When the hand disappears for a short period, allow the
        # same sign to be recognized again.
        self.hand_absent_frames = 0
        self.reset_after_absent_frames = 5

        self._load_model()

    # -------------------------------------------------------------
    # MODEL
    # -------------------------------------------------------------

    def _load_model(self):
        try:
            bundle = joblib.load(self.model_path)

            if not isinstance(bundle, dict):
                raise ValueError(
                    "sign_model.joblib is not the expected model bundle."
                )

            self.model = bundle["model"]
            self.encoder = bundle["label_encoder"]

            self.feature_count = int(
                getattr(self.model, "n_features_in_", 126)
            )

            if self.feature_count != 126:
                raise ValueError(
                    f"Expected 126 features, found {self.feature_count}."
                )

        except Exception as exc:
            self.last_error = f"Model load failed: {exc}"

    # -------------------------------------------------------------
    # CAMERA
    # -------------------------------------------------------------

    def start(self):
        if self.running:
            return True

        self.cap = cv2.VideoCapture(
            self.camera_index,
            cv2.CAP_DSHOW
        )

        if not self.cap.isOpened():
            self.cap.release()
            self.cap = cv2.VideoCapture(self.camera_index)

        if not self.cap.isOpened():
            self.last_error = "Could not open the camera."
            self.cap = None
            return False

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)

        self.running = True
        self.last_error = None

        self.prediction_history.clear()
        self.last_accepted_label = None
        self.last_accept_time = 0.0
        self.hand_absent_frames = 0

        return True

    def stop(self):
        self.running = False

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        self.prediction_history.clear()
        self.last_accepted_label = None
        self.hand_absent_frames = 0

    # -------------------------------------------------------------
    # FEATURES
    # -------------------------------------------------------------

    def _make_features(self, hands):
        """
        Exactly 126 features:
        hand 1 = 63
        hand 2 = 63
        missing hand = 63 zeros
        """

        valid_hands = []

        for hand in hands[:2]:

            vector = extract_feature_vector(hand)

            if vector is not None and len(vector) == 63:
                wrist_x = float(hand[0].x)
                valid_hands.append((wrist_x, vector))

        # Stable left-to-right ordering.
        valid_hands.sort(key=lambda item: item[0])

        vectors = [item[1] for item in valid_hands[:2]]

        while len(vectors) < 2:
            vectors.append(
                np.zeros(63, dtype=np.float32)
            )

        return np.concatenate(vectors).astype(
            np.float32
        )

    # -------------------------------------------------------------
    # PREDICTION
    # -------------------------------------------------------------

    def _predict(self, features):

        if self.model is None or self.encoder is None:
            return None, 0.0

        x = features.reshape(1, -1)

        encoded_prediction = self.model.predict(x)[0]

        try:
            label = self.encoder.inverse_transform(
                [encoded_prediction]
            )[0]
        except Exception:
            label = str(encoded_prediction)

        confidence = 0.0

        if hasattr(self.model, "predict_proba"):
            try:
                probabilities = self.model.predict_proba(x)[0]
                confidence = float(
                    np.max(probabilities)
                )
            except Exception:
                confidence = 0.0

        return str(label).upper(), confidence

    # -------------------------------------------------------------
    # FAST STABILIZATION
    # -------------------------------------------------------------

    def _accept_prediction(self, label, confidence):

        # Not confident enough.
        if not label or confidence < self.confidence_threshold:
            return None

        self.prediction_history.append(label)

        # Need 3 matching frames.
        if len(self.prediction_history) < self.stable_frames_required:
            return None

        recent = list(self.prediction_history)[
            -self.stable_frames_required:
        ]

        # All recent predictions must agree.
        if not all(
            prediction == label
            for prediction in recent
        ):
            return None

        now = time.monotonic()

        # Short cooldown.
        if (
            now - self.last_accept_time
            < self.cooldown_seconds
        ):
            return None

        # Don't repeatedly accept a held sign.
        if label == self.last_accepted_label:
            return None

        # Accept!
        self.last_accepted_label = label
        self.last_accept_time = now

        return label

    # -------------------------------------------------------------
    # FRAME PROCESSING
    # -------------------------------------------------------------

    def process(self):

        if not self.running or self.cap is None:
            return {
                "frame": None,
                "label": None,
                "confidence": 0.0,
                "accepted_word": None,
                "hand_count": 0,
                "error": self.last_error,
            }

        ok, frame = self.cap.read()

        if not ok:
            return {
                "frame": None,
                "label": None,
                "confidence": 0.0,
                "accepted_word": None,
                "hand_count": 0,
                "error": "Could not read camera frame.",
            }

        # Mirror camera.
        frame = cv2.flip(frame, 1)

        try:
            hands = self.tracker.detect(frame) or []

            # -----------------------------------------------------
            # No hands
            # -----------------------------------------------------

            if len(hands) == 0:

                self.hand_absent_frames += 1

                self.prediction_history.clear()

                # After the user removes their hand, allow the
                # same sign to be recognized again.
                if (
                    self.hand_absent_frames
                    >= self.reset_after_absent_frames
                ):
                    self.last_accepted_label = None

                return {
                    "frame": frame,
                    "label": None,
                    "confidence": 0.0,
                    "accepted_word": None,
                    "hand_count": 0,
                    "error": None,
                }

            self.hand_absent_frames = 0

            # -----------------------------------------------------
            # Draw landmarks
            # -----------------------------------------------------

            self.tracker.draw_landmarks(
                frame,
                hands
            )

            # -----------------------------------------------------
            # Model
            # -----------------------------------------------------

            features = self._make_features(hands)

            label, confidence = self._predict(
                features
            )

            accepted_word = self._accept_prediction(
                label,
                confidence
            )

            # -----------------------------------------------------
            # On-screen prediction
            # -----------------------------------------------------

            if label:

                box_color = (
                    (0, 255, 0)
                    if confidence >= self.confidence_threshold
                    else (0, 180, 255)
                )

                cv2.rectangle(
                    frame,
                    (18, 18),
                    (430, 82),
                    (11, 16, 32),
                    -1,
                )

                cv2.putText(
                    frame,
                    label,
                    (34, 52),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.82,
                    box_color,
                    2,
                    cv2.LINE_AA,
                )

                cv2.putText(
                    frame,
                    f"{confidence * 100:.0f}%",
                    (335, 52),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    box_color,
                    2,
                    cv2.LINE_AA,
                )

            # -----------------------------------------------------
            # Hand count
            # -----------------------------------------------------

            cv2.putText(
                frame,
                f"Hands: {len(hands)}",
                (18, frame.shape[0] - 22),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.60,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )

            # -----------------------------------------------------
            # Accepted indicator
            # -----------------------------------------------------

            if accepted_word:

                cv2.rectangle(
                    frame,
                    (
                        18,
                        frame.shape[0] - 80
                    ),
                    (
                        390,
                        frame.shape[0] - 35
                    ),
                    (20, 70, 35),
                    -1,
                )

                cv2.putText(
                    frame,
                    f"✓ ACCEPTED: {accepted_word}",
                    (
                        32,
                        frame.shape[0] - 50
                    ),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (80, 255, 150),
                    2,
                    cv2.LINE_AA,
                )

            return {
                "frame": frame,
                "label": label,
                "confidence": confidence,
                "accepted_word": accepted_word,
                "hand_count": len(hands),
                "error": None,
            }

        except Exception as exc:

            return {
                "frame": frame,
                "label": None,
                "confidence": 0.0,
                "accepted_word": None,
                "hand_count": 0,
                "error": f"Recognition error: {exc}",
            }