"""Hand roles for two-hand mode (Phase B, module "two-hands").

One hand is the *dominant* hand (it drives the cursor and primary actions), the other is the
*helper* hand (mode menu, modifiers and commands in later modules). A role is decided in
three steps, in this order:

1. **Continuity.** A hand that is close to where a role's hand was in the last frames keeps
   that role. MediaPipe's Left/Right label can flicker for a frame or two (a hand seen
   edge-on, two hands close together); a flicker must never make the cursor jump to the
   other hand.
2. **Label.** A hand that is new to the picture takes the role its Left/Right label says
   (after any label swap from the calibration). If that role is already taken (the model
   called both hands "Right"), it takes the free role: two visible hands are two roles.
3. **Correction.** If a hand keeps reporting the other role's label for ``RELABEL_S``
   seconds, the first guess was wrong and the hand changes role (or the two hands swap).

Everything here is pure geometry on ``HandFeatures``: no mediapipe, no Win32.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from curzor.hand import HandFeatures

DOMINANT = "dominant"
HELPER = "helper"
_OTHER_ROLE = {DOMINANT: HELPER, HELPER: DOMINANT}
_OTHER_LABEL = {"Left": "Right", "Right": "Left"}


@dataclass(frozen=True)
class Roles:
    """The hands of one frame, by role. Either may be None."""

    dominant: HandFeatures | None = None
    helper: HandFeatures | None = None


@dataclass
class _Track:
    center: np.ndarray               # palm centre, aspect-corrected units
    palm: float                      # hand size, same units
    t: float                         # when the hand was last seen
    disagree_since: float | None = None  # since when its label names the other role
    fresh: bool = True               # seen in the latest frame (False while the hand is briefly missing)


class RoleTracker:
    MAX_JUMP = 2.5   # hand sizes a hand may move between two frames and still be "the same hand"
    RELABEL_S = 0.4  # a hand must report the other label this long before it changes role
    LABEL_PENALTY = 0.75  # hand sizes added to the distance when label and role disagree
    FLICKER_REACH = 1.0   # a tracked hand whose label flickers keeps its role if it moved less than this
    STALE_REACH = 0.75    # a hand with the other label may reclaim a briefly missing role only this close

    def __init__(self, dominant_label: str = "Right", hold_s: float = 0.2) -> None:
        if dominant_label not in _OTHER_LABEL:
            raise ValueError(f"dominant_label must be 'Left' or 'Right', got {dominant_label!r}")
        self.labels = {DOMINANT: dominant_label, HELPER: _OTHER_LABEL[dominant_label]}
        self.hold_s = max(0.0, float(hold_s))
        self._tracks: dict[str, _Track] = {}

    def reset(self) -> None:
        self._tracks.clear()

    def _role_for_label(self, label: str) -> str:
        return DOMINANT if label == self.labels[DOMINANT] else HELPER

    def update(self, hands: Sequence[HandFeatures], t: float) -> Roles:
        """Assign roles to this frame's hands. Hands without a Left/Right label are ignored."""
        usable = [h for h in hands if h.handedness in _OTHER_LABEL]
        for role in [r for r, tr in self._tracks.items() if t - tr.t > self.hold_s or t < tr.t]:
            del self._tracks[role]

        # 1. continuity: nearest (role, hand) pairs first
        pairs = []
        for role, tr in self._tracks.items():
            for i, h in enumerate(usable):
                d = float(np.linalg.norm(h.palm_center - tr.center)) / max(tr.palm, 1e-6)
                if d > self.MAX_JUMP:
                    continue
                agrees = h.handedness == self.labels[role]
                # Continuity beats the label only over a short distance: a flickering label on a
                # hand that barely moved. A hand with the other role's label that shows up
                # further away is a different hand (the helper coming into view as the dominant
                # hand leaves must not inherit the cursor or a drag), and a role whose hand has
                # gone missing is given back only to a hand in nearly the same place.
                if not agrees and d > (self.FLICKER_REACH if tr.fresh else self.STALE_REACH):
                    continue
                # A hand about as near to both roles' last positions: its label breaks the tie.
                pairs.append((d if agrees else d + self.LABEL_PENALTY, role, i))
        pairs.sort(key=lambda p: p[0])
        assigned: dict[str, int] = {}
        taken: set[int] = set()
        for _d, role, i in pairs:
            if role not in assigned and i not in taken:
                assigned[role] = i
                taken.add(i)

        # 2. new hands: by label, most confident first; a taken role sends the hand to the free one
        fresh = sorted((i for i in range(len(usable)) if i not in taken), key=lambda i: -usable[i].score)
        new_roles: set[str] = set()
        for i in fresh:
            want = self._role_for_label(usable[i].handedness)
            role = want if want not in assigned else _OTHER_ROLE[want]
            if role in assigned:
                continue  # a third hand: ignored
            assigned[role] = i
            new_roles.add(role)

        # 3. correction: a hand that keeps naming the other role changes role
        since: dict[str, float | None] = {}
        for role, i in assigned.items():
            agrees = usable[i].handedness == self.labels[role]
            old = None if role in new_roles else self._tracks.get(role)
            since[role] = None if agrees else (old.disagree_since if old and old.disagree_since is not None else t)
        overdue = {r for r, s in since.items() if s is not None and t - s >= self.RELABEL_S}
        kept = {role: tr for role, tr in self._tracks.items() if role not in assigned}
        if overdue:
            if len(assigned) == 1:
                (role, i), = assigned.items()
                assigned, since, kept = {_OTHER_ROLE[role]: i}, {}, {}
            elif overdue == {DOMINANT, HELPER}:
                assigned = {DOMINANT: assigned[HELPER], HELPER: assigned[DOMINANT]}
                since, kept = {}, {}
            # else: two hands with the same label; continuity decides, nothing to correct

        # A role whose hand is missing this frame keeps its last position until hold_s runs out.
        for tr in kept.values():
            tr.fresh = False
        self._tracks = kept | {
            role: _Track(usable[i].palm_center.copy(), usable[i].palm_size, t, since.get(role))
            for role, i in assigned.items()
        }
        return Roles(
            dominant=usable[assigned[DOMINANT]] if DOMINANT in assigned else None,
            helper=usable[assigned[HELPER]] if HELPER in assigned else None,
        )
