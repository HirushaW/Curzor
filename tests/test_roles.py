"""Two-hand role assignment: dominant hand drives the cursor, the other is the helper."""

from curzor.hand import HandFeatures
from curzor.roles import RoleTracker
from tests.handgen import make_hand


def hand(label, x, pose="relaxed", score=0.9):
    return HandFeatures.from_observation(make_hand(pose, x=x, handedness=label, score=score), mirror=False)


def test_no_hands_no_roles():
    r = RoleTracker("right", confirm_frames=2).update([])
    assert r.dominant is None and r.helper is None


def test_single_hand_is_dominant_whatever_its_label():
    rt = RoleTracker("right", confirm_frames=2)
    left_only = hand("Left", 0.5)
    roles = rt.update([left_only])
    assert roles.dominant is left_only and roles.helper is None


def test_two_hands_dominant_by_label():
    rt = RoleTracker("right", confirm_frames=2)
    r_hand, l_hand = hand("Right", 0.3, score=0.6), hand("Left", 0.7, score=0.99)
    roles = rt.update([l_hand, r_hand])
    assert roles.dominant is r_hand and roles.helper is l_hand


def test_left_handed_setting():
    rt = RoleTracker("left", confirm_frames=2)
    r_hand, l_hand = hand("Right", 0.3), hand("Left", 0.7)
    roles = rt.update([r_hand, l_hand])
    assert roles.dominant is l_hand and roles.helper is r_hand


def test_brief_label_swap_does_not_flip_roles():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    # the model swaps labels for one frame while the hands stay put
    roles = rt.update([hand("Left", 0.3), hand("Right", 0.7)])
    assert roles.dominant.norm_points[0, 0] < 0.5  # still the hand at x=0.3
    roles = rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    assert roles.dominant.norm_points[0, 0] < 0.5


def test_lasting_label_disagreement_follows_the_label_after_confirm_frames():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    xs = []
    for _ in range(4):
        roles = rt.update([hand("Left", 0.3), hand("Right", 0.7)])
        xs.append(roles.dominant.norm_points[0, 0])
    assert xs[0] < 0.5  # first disagreeing frame: continuity
    assert all(x > 0.5 for x in xs[2:])  # within confirm_frames + 1 frames: the label wins
    # and once switched it does not flip back while the labels stay
    assert rt.update([hand("Left", 0.3), hand("Right", 0.7)]).dominant.norm_points[0, 0] > 0.5


def test_hands_crossing_keep_roles():
    rt = RoleTracker("right", confirm_frames=2)
    for i in range(10):  # hands move past each other, labels stay with the hands
        a = 0.3 + 0.04 * i
        b = 0.7 - 0.04 * i
        roles = rt.update([hand("Right", a), hand("Left", b)])
        assert roles.dominant.handedness == "Right"


def test_same_label_pair_keeps_the_hand_nearest_the_previous_dominant():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    roles = rt.update([hand("Right", 0.72), hand("Right", 0.31)])
    assert roles.dominant.norm_points[0, 0] < 0.5
    assert roles.helper.norm_points[0, 0] > 0.5


def test_same_label_pair_without_history_takes_higher_score():
    rt = RoleTracker("right", confirm_frames=2)
    a, b = hand("Left", 0.3, score=0.6), hand("Left", 0.7, score=0.9)
    roles = rt.update([a, b])
    assert roles.dominant is b and roles.helper is a


def test_one_to_two_hands_keeps_the_first_hand_dominant_even_if_it_is_the_other_label():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Left", 0.3)])  # alone: it drives the cursor
    roles = rt.update([hand("Left", 0.3), hand("Right", 0.7)])
    assert roles.dominant.norm_points[0, 0] < 0.5  # no jump on the frame the 2nd hand appears


def test_helper_alone_after_dominant_drops_out_stays_helper():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    roles = rt.update([hand("Left", 0.7)])  # dominant missed for a frame
    assert roles.dominant is None and roles.helper is not None
    roles = rt.update([hand("Right", 0.31), hand("Left", 0.7)])
    assert roles.dominant.norm_points[0, 0] < 0.5


def test_after_reset_a_lone_hand_becomes_dominant():
    rt = RoleTracker("right", confirm_frames=2)
    rt.update([hand("Right", 0.3), hand("Left", 0.7)])
    rt.reset()  # the engine resets once the dominant hand is really lost
    assert rt.update([hand("Left", 0.7)]).dominant is not None


def test_handedness_verdict():
    from curzor.roles import handedness_verdict

    assert handedness_verdict(["Right"] * 3, "Right") == "retry"  # fewer than 5 frames
    assert handedness_verdict(["Right"] * 20, "Right") == "ok"
    assert handedness_verdict(["Left"] * 16 + ["Right"] * 4, "Right") == "swap"  # 80 % wrong
    assert handedness_verdict(["Left"] * 15 + ["Right"] * 5, "Right") == "unsure"  # 75 %: don't touch
    assert handedness_verdict(["Right"] * 10 + ["Left"] * 10, "Right") == "unsure"


def test_handedness_verdict_boundary_80_percent_right_is_ok():
    from curzor.roles import handedness_verdict

    assert handedness_verdict(["Right"] * 16 + ["Left"] * 4, "Right") == "ok"
