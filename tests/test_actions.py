from curzor.actions import Button, ButtonDown, ButtonUp, Click, GuardedSink, MoveTo, RecordingSink


def test_guarded_sink_drops_duplicates_and_releases():
    rec = RecordingSink()
    g = GuardedSink(rec)
    g.send([ButtonDown(Button.LEFT), ButtonDown(Button.LEFT), MoveTo(1, 2), ButtonUp(Button.RIGHT)])
    assert rec.actions == [ButtonDown(Button.LEFT), MoveTo(1, 2)]
    g.release_all()
    assert rec.actions[-1] == ButtonUp(Button.LEFT)
    g.release_all()  # nothing more to release
    assert len(rec.actions) == 3


def test_click_while_held_becomes_release():
    rec = RecordingSink()
    g = GuardedSink(rec)
    g.send([ButtonDown(Button.LEFT), Click(Button.LEFT)])
    assert rec.actions == [ButtonDown(Button.LEFT), ButtonUp(Button.LEFT)]
    assert not g.held
