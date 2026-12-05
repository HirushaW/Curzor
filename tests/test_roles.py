"""Two-hand mode: which hand is dominant and which is the helper (curzor/roles.py)."""

import pytest

from curzor.hand import HandFeatures
from curzor.roles import RoleTracker
from tests.handgen import make_hand

DT = 1 / 30


def hand(label, x, score=0.95, y=0.6):
    return HandFeatures.from_observation(make_hand(x=x, y=y, handedness=label, score=score), mirror=False)


def test_roles_follow_the_labels():
    rt = RoleTracker("Right")
    right, left = hand("Right", 0.3), hand("Left", 0.7)
    r = rt.update([left, right], 0.0)
    assert r.dominant is right and r.helper is left
    assert rt.update([], 1.0) == type(r)()  # nothing seen: both roles empty


def test_left_handed_user():
    rt = RoleTracker("Left")
    right, left = hand("Right", 0.3), hand("Left", 0.7)
    r = rt.update([right, left], 0.0)
    assert r.dominant is left and r.helper is right


def test_single_hand_takes_the_role_of_its_label():
    assert RoleTracker("Right").update([hand("Left", 0.5)], 0.0).dominant is None
    assert RoleTracker("Right").update([hand("Left", 0.5)], 0.0).helper is not None
    assert RoleTracker("Right").update([hand("Right", 0.5)], 0.0).helper is None


def test_label_flicker_does_not_move_the_roles():
    rt = RoleTracker("Right")
    t = 0.0
    for _ in range(5):
        rt.update([hand("Right", 0.3), hand("Left", 0.7)], t)
        t += DT
    # For three frames the model calls the dominant hand "Left" (seen edge-on, say).
    for _ in range(3):
        d, h = hand("Left", 0.3), hand("Left", 0.7)
        r = rt.update([d, h], t)
        assert r.dominant is d and r.helper is h
        t += DT
    # And a single frame where both labels are the wrong way round.
    d, h = hand("Left", 0.3), hand("Right", 0.7)
    r = rt.update([d, h], t)
    assert r.dominant is d and r.helper is h


def test_roles_follow_moving_hands_that_cross_sides():
    rt = RoleTracker("Right")
    t = 0.0
    for i in range(40):  # the hands swap sides slowly, labels stay correct
        xd, xh = 0.3 + 0.01 * i, 0.7 - 0.01 * i
        d, h = hand("Right", xd, y=0.4), hand("Left", xh, y=0.8)
        r = rt.update([h, d], t)
        assert r.dominant is d and r.helper is h
        t += DT


def test_two_hands_with_the_same_label_get_two_roles():
    rt = RoleTracker("Right")
    a, b = hand("Right", 0.3, score=0.9), hand("Right", 0.7, score=0.6)
    r = rt.update([b, a], 0.0)
    assert r.dominant is a and r.helper is b  # the more confident "Right" drives the cursor
    # They keep those roles while the labels stay the same (continuity), however long it lasts.
    t = DT
    for _ in range(60):
        a, b = hand("Right", 0.3, score=0.6), hand("Right", 0.7, score=0.9)
        r = rt.update([a, b], t)
        assert r.dominant is a and r.helper is b
        t += DT


def test_wrong_first_guess_is_corrected_after_a_while():
    rt = RoleTracker("Right")
    t = 0.0
    r = rt.update([hand("Left", 0.5)], t)  # first frame mislabelled: taken for the helper
    assert r.helper is not None and r.dominant is None
    switched_at = None
    for _ in range(30):
        t += DT
        r = rt.update([hand("Right", 0.5)], t)
        if r.dominant is not None and switched_at is None:
            switched_at = t
    assert switched_at is not None and RoleTracker.RELABEL_S <= switched_at <= RoleTracker.RELABEL_S + 3 * DT
    assert r.dominant is not None and r.helper is None  # and it stays corrected


def test_both_wrong_swap_together():
    rt = RoleTracker("Right")
    t = 0.0
    rt.update([hand("Right", 0.3), hand("Left", 0.7)], t)
    for _ in range(20):  # from now on the labels say the opposite, consistently
        t += DT
        a, b = hand("Left", 0.3), hand("Right", 0.7)
        r = rt.update([a, b], t)
    assert r.dominant is b and r.helper is a


def test_brief_dropout_keeps_the_role_and_a_long_one_frees_it():
    rt = RoleTracker("Right", hold_s=0.2)
    t = 0.0
    for _ in range(5):
        rt.update([hand("Right", 0.5)], t)
        t += DT
    rt.update([], t)                       # one missing frame
    t += DT
    r = rt.update([hand("Left", 0.5)], t)  # back, mislabelled: still the dominant hand
    assert r.dominant is not None
    t += 1.0                               # gone for a second: the role is free again
    assert rt.update([], t).dominant is None
    t += DT
    assert rt.update([hand("Left", 0.5)], t).helper is not None


def test_hand_far_from_the_old_position_is_a_new_hand():
    rt = RoleTracker("Right")
    rt.update([hand("Right", 0.2)], 0.0)
    r = rt.update([hand("Left", 0.9)], DT)  # the right hand left, the left hand came in elsewhere
    assert r.dominant is None and r.helper is not None


def test_near_both_tracks_the_label_decides():
    rt = RoleTracker("Right", hold_s=0.5)
    t = 0.0
    for _ in range(5):  # hands close together
        rt.update([hand("Right", 0.48), hand("Left", 0.52)], t)
        t += DT
    left = hand("Left", 0.50)  # one hand hides the other; what is left is between both old positions
    r = rt.update([left], t)
    assert r.helper is left and r.dominant is None


def test_unknown_labels_and_third_hands_are_ignored():
    rt = RoleTracker("Right")
    assert rt.update([hand("Unknown", 0.5)], 0.0) == rt.update([], 0.0)
    a, b, c = hand("Right", 0.2), hand("Left", 0.5), hand("Left", 0.8, score=0.5)
    r = RoleTracker("Right").update([a, b, c], 0.0)
    assert r.dominant is a and r.helper is b


def test_bad_arguments():
    with pytest.raises(ValueError):
        RoleTracker("Both")
    rt = RoleTracker("Right")
    rt.update([hand("Right", 0.5)], 5.0)
    assert rt.update([hand("Left", 0.5)], 1.0).helper is not None  # time went backwards: start afresh


def test_helper_does_not_inherit_a_missing_dominant_role_by_moving_near_it():
    rt = RoleTracker("Right", hold_s=0.2)
    t = 0.0
    for _ in range(5):
        rt.update([hand("Right", 0.40), hand("Left", 0.60)], t)
        t += DT
    # The dominant hand drops out and, in the same frame, the helper jumps most of the way
    # toward where it was (a fast swipe, or the tracker re-detecting the hand).
    left = hand("Left", 0.47)
    r = rt.update([left], t)
    assert r.helper is left and r.dominant is None
    r = rt.update([hand("Left", 0.42)], t + DT)
    assert r.dominant is None


def test_helper_appearing_as_the_dominant_hand_leaves_stays_the_helper():
    rt = RoleTracker("Right")
    t = 0.0
    for _ in range(5):
        rt.update([hand("Right", 0.40)], t)
        t += DT
    left = hand("Left", 0.56)  # 1.4 hand sizes from where the right hand just was
    r = rt.update([left], t)
    assert r.helper is left and r.dominant is None


def test_flickering_label_on_a_moving_hand_keeps_the_role():
    rt = RoleTracker("Right")
    t, x = 0.0, 0.3
    for i in range(30):  # 0.5 hand sizes per frame is a fast cursor movement
        x += 0.5 * 0.15 / (640 / 480)
        h = hand("Left" if i in (10, 11, 20) else "Right", x)
        assert rt.update([h], t).dominant is h
        t += DT
