"""Write-mode spike benchmark: how often are air-written letters recognised?

``python -m curzor.write_bench`` writes each letter many times as a simulated hand would (wobble,
lean, uneven width, shaky pen, strokes in any order and direction) and reports accuracy. The
go/no-go for Write mode is measured on the user's own writing during the hands-on test; this
synthetic score is an upper bound used to tune the recogniser.
"""

from __future__ import annotations

import math
import random

from curzor.gestures.letters import LETTERS, LetterRecognizer, letter_skeletons


def scrawl(strokes, rng: random.Random, noise: float = 0.02, lean: float = 12.0, squash: float = 0.2):
    """One simulated hand-written copy of a letter (y down, any position and size)."""
    a = math.radians(rng.uniform(-lean, lean))
    sx, sy = 1 + rng.uniform(-squash, squash), 1 + rng.uniform(-squash, squash)
    shear = rng.uniform(-0.15, 0.15)
    scale, ox, oy = rng.uniform(0.05, 0.3), rng.uniform(0.2, 0.8), rng.uniform(0.2, 0.8)
    c, s = math.cos(a), math.sin(a)
    wob = [(rng.uniform(0, 2 * math.pi), rng.uniform(0, 0.03)) for _ in range(2)]
    out = []
    for st in rng.sample(list(strokes), len(strokes)):
        pts = list(st) if rng.random() < 0.5 else list(reversed(st))
        new = []
        for k, (x, y) in enumerate(pts):
            x, y = (x - 0.5) * sx + shear * (y - 0.7), (y - 0.7) * sy
            x, y = c * x - s * y, s * x + c * y
            ph = k / max(1, len(pts) - 1) * 2 * math.pi
            x += wob[0][1] * math.sin(ph + wob[0][0]) + rng.gauss(0, noise)
            y += wob[1][1] * math.sin(ph + wob[1][0]) + rng.gauss(0, noise)
            new.append((ox + scale * x, oy + scale * y))
        out.append(new)
    return out


def benchmark(per_letter: int = 40, seed: int = 1, rec: LetterRecognizer | None = None):
    rng = random.Random(seed)
    rec = rec or LetterRecognizer()
    sk = letter_skeletons()
    right: dict[str, int] = {}
    confusions: dict[tuple[str, str | None], int] = {}
    for letter in LETTERS:
        ok = 0
        for _ in range(per_letter):
            m = rec.recognize(scrawl(sk[letter], rng))
            if m.letter == letter:
                ok += 1
            else:
                confusions[(letter, m.letter)] = confusions.get((letter, m.letter), 0) + 1
        right[letter] = ok
    return right, confusions


def main() -> None:  # pragma: no cover - manual tool
    right, conf = benchmark()
    total = sum(right.values()) / (len(right) * 40)
    print(f"letter accuracy {total:.1%}")
    for k, v in sorted(right.items(), key=lambda kv: kv[1]):
        print(k, v)
    for (a, b), n in sorted(conf.items(), key=lambda kv: -kv[1])[:15]:
        print(f"{a} -> {b}: {n}")


if __name__ == "__main__":  # pragma: no cover
    main()
