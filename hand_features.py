"""
hand_features.py
-----------------
Shared utility for turning a MediaPipe Hands detection result into a
fixed-length, scale- and position-invariant feature vector suitable
for a classifier.

Why normalize:
  Raw landmark (x, y, z) coordinates from MediaPipe are in image space,
  so the same sign performed closer to the camera, farther away, or in
  a different part of the frame produces very different raw numbers.
  We fix this by:
    1. Making every point relative to the wrist (landmark 0)
    2. Scaling so the largest distance from the wrist is 1.0

This keeps the classifier robust to hand position/distance from the
camera, which matters a lot at a busy expo booth where visitors won't
hold their hand in exactly the same spot each time.
"""

import numpy as np

NUM_LANDMARKS = 21  # MediaPipe Hands always returns 21 landmarks per hand


def extract_feature_vector(hand_landmarks):
    """
    Convert one hand's landmarks into a normalized, flat feature
    vector of length 63 (21 landmarks x, y, z).

    Args:
        hand_landmarks: a list of 21 landmark objects (each with
            .x, .y, .z), as returned by HandTracker.detect()[i]

    Returns:
        numpy array of shape (63,) or None if input is invalid
    """
    if not hand_landmarks:
        return None

    points = np.array(
        [[lm.x, lm.y, lm.z] for lm in hand_landmarks],
        dtype=np.float32,
    )

    if points.shape[0] != NUM_LANDMARKS:
        return None

    # Step 1: make every point relative to the wrist
    wrist = points[0].copy()
    points -= wrist

    # Step 2: scale so the furthest point from the wrist has distance 1.0
    distances = np.linalg.norm(points, axis=1)
    max_distance = distances.max()
    if max_distance > 1e-6:
        points /= max_distance

    return points.flatten()


def feature_vector_length():
    return NUM_LANDMARKS * 3
