"""Developer tool: run the real hand model on photos and save landmarks as test fixtures.

Usage: python tools/extract_fixtures.py OUT.json IMAGE[=label] [IMAGE[=label] ...]

The photos themselves are not committed; only the 21 landmark positions per hand are,
so the pose tests run on real model output without needing the model or mediapipe.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from curzor.tracker import HandTracker  # noqa: E402


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    records = []
    with HandTracker(ROOT / "models" / "hand_landmarker.task", num_hands=2) as tracker:
        ts = 0
        for spec in argv[2:]:
            path, _, label = spec.partition("=")
            bgr = cv2.imread(path)
            if bgr is None:
                raise SystemExit(f"cannot read {path}")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            ts += 1000
            hands = tracker.detect(rgb, ts)
            for h in hands:
                records.append({
                    "source": Path(path).name,
                    "label": label or None,
                    "handedness": h.handedness,
                    "score": round(h.score, 4),
                    "width": h.image_width,
                    "height": h.image_height,
                    "landmarks": [[round(v, 6) for v in p] for p in h.landmarks.tolist()],
                })
            print(f"{path}: {len(hands)} hand(s)")
    out.write_text(json.dumps(records, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
