"""
collect_data.py
----------------
Records labeled hand-landmark samples for a SINGLE sign. Useful for
quickly re-recording or fixing one sign after your main batch session
(see collect_data_batch.py, which is the recommended tool for
recording your whole vocabulary in one sitting).

Usage:
    python collect_data.py --label HELLO --samples 150

Controls while running:
    s   - start/stop recording samples for the current label
    2   - toggle two-handed mode on/off for this sign
    q   - quit and save

Output:
    Appends rows to data/landmarks.csv. Every row is zero-padded to a
    fixed width covering 2 hands' worth of landmarks, MATCHING
    collect_data_batch.py's format exactly -- so it's safe to use
    both tools on the same landmarks.csv file.

Tips for good data:
    - Record 100-200 samples per sign for a reliable classifier
    - Vary your hand position slightly (closer/farther, slightly
      left/right) during recording so the model generalizes
    - Keep lighting similar to what you expect at the expo booth
    - Prefer one-handed sign forms where ISL allows it -- they record
      faster and more reliably than two-handed signs
"""

import argparse
import csv
import os
import time

import cv2

from hand_features import extract_feature_vector, feature_vector_length
from hand_tracker import HandTracker

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
CSV_PATH = os.path.join(DATA_DIR, "landmarks.csv")
MAX_HANDS = 2  # must match collect_data_batch.py and main_app.py


def ensure_csv_header():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(CSV_PATH):
        with open(CSV_PATH, "w", newline="") as f:
            writer = csv.writer(f)
            n = feature_vector_length() * MAX_HANDS
            header = ["label"] + [f"f{i}" for i in range(n)]
            writer.writerow(header)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="Sign label, e.g. HELLO, A, HELP")
    parser.add_argument("--samples", type=int, default=150, help="Target number of samples to record")
    parser.add_argument("--two-hands", action="store_true", help="Require both hands for this sign")
    parser.add_argument("--camera", type=int, default=0, help="Camera index")
    args = parser.parse_args()

    ensure_csv_header()

    tracker = HandTracker(num_hands=MAX_HANDS)

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera index {args.camera}")

    recording = False
    collected = 0
    two_handed = args.two_hands

    with open(CSV_PATH, "a", newline="") as f:
        writer = csv.writer(f)

        while collected < args.samples:
            ok, frame = cap.read()
            if not ok:
                break

            frame = cv2.flip(frame, 1)
            hands_detected = tracker.detect(frame)

            row_features = []
            for hand_landmarks in hands_detected[:MAX_HANDS]:
                tracker.draw_landmarks(frame, hand_landmarks)
                vec = extract_feature_vector(hand_landmarks)
                if vec is not None:
                    row_features.extend(vec.tolist())

            needed_hands = 2 if two_handed else 1
            have_enough_hands = len(hands_detected) >= needed_hands and len(row_features) >= (
                feature_vector_length() * needed_hands
            )

            # Zero-pad to the fixed 2-hand width, same scheme as
            # collect_data_batch.py and main_app.py's prediction path
            padded = row_features + [0.0] * (feature_vector_length() * MAX_HANDS - len(row_features))

            if recording and have_enough_hands:
                writer.writerow([args.label] + padded)
                collected += 1
                time.sleep(0.05)  # avoid near-duplicate frames

            status = "RECORDING" if recording else "PAUSED"
            hands_mode = "2-HAND" if two_handed else "1-HAND"
            cv2.putText(frame, f"Label: {args.label}  [{status}] [{hands_mode}]", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Samples: {collected}/{args.samples}", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, "s: start/stop   2: toggle hands   q: quit", (10, 90),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

            cv2.imshow("ISL Data Collection", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("s"):
                recording = not recording
            elif key == ord("2"):
                two_handed = not two_handed
            elif key == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()
    tracker.close()
    print(f"Done. Collected {collected} samples for label '{args.label}'.")
    print(f"Saved to {CSV_PATH}")


if __name__ == "__main__":
    main()
