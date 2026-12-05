"""The mode menu, driven by the helper hand (Phase B, mode-menu).

Open: helper hand OPEN and nearly still for hold_ms (the pause gesture's test, on the helper).
Choose: move the palm MENU_SELECT_DISTANCE hand sizes up / right / down / left of where the menu
opened to highlight an item, then make a fist. A fist with nothing highlighted, Cancel, losing the
helper hand or MENU_TIMEOUT_S close the menu without a change. Sends no input itself.
"""

from __future__ import annotations

from curzor.config import PauseSettings
from curzor.gestures.pause import PauseGesture
from curzor.gestures.pose import Pose
from curzor.hand import HandFeatures

MENU_SELECT_DISTANCE = 0.8  # hand sizes
MENU_TIMEOUT_S = 4.0
ITEMS = {"up": "cursor", "right": "presenter", "down": "pause", "left": "cancel"}
ITEM_TITLES = {"cursor": "Cursor", "presenter": "Presenter", "pause": "Pause", "cancel": "Cancel"}


class ModeMenu:
    def __init__(self, hold_ms: int, still_max: float) -> None:
        self._opener = PauseGesture(PauseSettings(gesture_enabled=True, hold_ms=hold_ms, still_max=still_max))
        self.reset()

    def reset(self) -> None:
        self._opener.reset()
        self.open = False
        self.highlight = ""
        self._origin: tuple[float, float] | None = None
        self._opened_at = 0.0
        self.blocking = False  # True from opening until the helper leaves the choosing fist

    def progress(self, t: float) -> float:
        return 0.0 if self.open else self._opener.progress(t)

    def close(self) -> None:
        """Close the menu. ``blocking`` stays on until the helper hand leaves its fist."""
        self.open, self.highlight, self._origin = False, "", None

    def update(self, helper: HandFeatures | None, pose: Pose, t: float) -> str | None:
        """Returns the chosen item ("cursor", "presenter" or "pause") on the frame it is chosen."""
        if helper is None:
            self.close()
            self._opener.update(None, Pose.NONE, t)
            self.blocking = False
            return None
        if not self.open:
            if self.blocking and pose not in (Pose.FIST, Pose.NONE):  # NONE: pose not confirmed yet
                self.blocking = False
            if self._opener.update(helper, pose, t):
                self.open, self.blocking, self.highlight = True, True, ""
                self._origin = (float(helper.palm_center[0]), float(helper.palm_center[1]))
                self._opened_at = t
            return None
        if t - self._opened_at > MENU_TIMEOUT_S:
            self.close()
            return None
        ox, oy = self._origin  # type: ignore[misc]
        palm = max(helper.palm_size, 1e-6)
        dx, dy = (float(helper.palm_center[0]) - ox) / palm, (float(helper.palm_center[1]) - oy) / palm
        if max(abs(dx), abs(dy)) < MENU_SELECT_DISTANCE:
            self.highlight = ""
        elif abs(dx) >= abs(dy):
            self.highlight = ITEMS["right" if dx > 0 else "left"]
        else:
            self.highlight = ITEMS["down" if dy > 0 else "up"]
        if pose == Pose.FIST:
            choice = self.highlight
            self.close()  # blocking stays on until the fist opens
            return choice if choice in ("cursor", "presenter", "pause") else None
        return None
