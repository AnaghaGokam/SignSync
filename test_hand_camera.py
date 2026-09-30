import cv2
from hand_tracker import HandTracker

tracker = HandTracker(
    num_hands=2,
    min_detection_confidence=0.30,
    min_tracking_confidence=0.30,
)

cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

if not cap.isOpened():
    cap.release()
    cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("ERROR: Camera could not be opened.")
    raise SystemExit

print("Camera started.")
print("Show your hand clearly.")
print("Press Q to quit.")

while True:
    ok, frame = cap.read()

    if not ok:
        print("Could not read camera frame.")
        break

    frame = cv2.flip(frame, 1)

    hands = tracker.detect(frame) or []

    # Draw safely here instead of using tracker.draw_landmarks()
    h, w = frame.shape[:2]

    for hand_index, hand in enumerate(hands):
        print_once = False

        if len(hand) != 21:
            print(f"Detected hand {hand_index}: {len(hand)} landmarks")
            continue

        points = []

        for lm in hand:
            x = int(lm.x * w)
            y = int(lm.y * h)
            points.append((x, y))

        # MediaPipe hand connections
        connections = [
            (0, 1), (1, 2), (2, 3), (3, 4),
            (0, 5), (5, 6), (6, 7), (7, 8),
            (5, 9), (9, 10), (10, 11), (11, 12),
            (9, 13), (13, 14), (14, 15), (15, 16),
            (13, 17), (17, 18), (18, 19), (19, 20),
            (0, 17),
        ]

        for start_idx, end_idx in connections:
            cv2.line(
                frame,
                points[start_idx],
                points[end_idx],
                (0, 200, 0),
                2,
            )

        for x, y in points:
            cv2.circle(
                frame,
                (x, y),
                5,
                (0, 255, 0),
                -1,
            )

    cv2.putText(
        frame,
        f"Hands detected: {len(hands)}",
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    cv2.imshow("ISL Hand Tracking Test", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()