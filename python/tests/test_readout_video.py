import numpy as np
import pytest

from mvis_site import readout_video as R


def test_row_time_spans_readout():
    assert R.row_time_ms(0, 1920, 14.565) == 0
    assert R.row_time_ms(960, 1920, 14.565) == pytest.approx(7.2825)
    assert R.row_time_ms(1920, 1920, 14.565) == pytest.approx(14.565)


def test_line_row_lead_sweep_hold():
    tm = R.Timing(fps=10, lead_s=0.5, sweep_s=2.0, hold_s=1.0)
    assert tm.n_frames == 35
    assert R.line_row(0, 100, tm) == -1          # lead: nothing read yet
    assert R.line_row(5, 100, tm) == 0           # sweep starts at the top row
    assert R.line_row(15, 100, tm) == 50         # halfway
    assert R.line_row(25, 100, tm) == 100        # bottom reached
    assert R.line_row(34, 100, tm) == 100        # hold


def test_compose_splits_old_and_new():
    old, new = np.full((4, 3), 200, np.uint8), np.full((4, 3), 10, np.uint8)
    out = R.compose(old, new, 2)
    assert (out[:2] == 10).all() and (out[2:] == round(200 * R.OLD_DIM)).all()
    assert (R.compose(old, new, -1) == round(200 * R.OLD_DIM)).all()
    assert (R.compose(old, new, 4) == 10).all()
    assert (R.compose(old, new, 1.2)[:2] == 10).all()      # a partly passed row counts as read
    with pytest.raises(ValueError):
        R.compose(old, new[:3], 1)


def test_guide_rows_every_ms_inside_the_image():
    g = R.guide_rows(1920, 14.565)
    assert [ms for ms, _ in g] == list(range(1, 15))
    assert g[0][1] == pytest.approx(1920 / 14.565) and g[-1][1] < 1920
    assert [ms for ms, _ in R.guide_rows(100, 4.0, 2.0)] == [2.0]   # no guide on the bottom edge


def test_tag_centres_group_four_corners():
    ids = [0, 1, 2, 3, 4, 5, 6]                                # tag 0 complete, tag 1 three corners
    uv = [[0, 0], [2, 0], [2, 2], [0, 2], [10, 10], [12, 10], [11, 13]]
    c = R.tag_centres(ids, uv)
    assert c.shape == (2, 2) and c[0] == pytest.approx([1, 1]) and c[1] == pytest.approx([11, 11])
    with pytest.raises(ValueError):
        R.tag_centres([0, 1], [[0, 0]])


def test_ruler_away_from_board_and_clamp():
    assert R.ruler_right([[100, 5], [300, 9]], 1920)          # board left -> ruler right
    assert not R.ruler_right([[1500, 5], [1700, 9]], 1920)
    assert R.clamp(-5, 10, 100) == 10 and R.clamp(99, 10, 100) == 90 and R.clamp(50, 10, 100) == 50


def test_degrees_per_readout():
    t = np.linspace(0, 0.1, 101)
    gyro = np.tile([0.0, 0.0, 2.0], (101, 1))                 # 2 rad/s about z
    assert R.degrees_per_readout(t, gyro, 0.02, 0.015) == pytest.approx(np.degrees(0.03))
    with pytest.raises(ValueError):
        R.degrees_per_readout(t, gyro, 1.0, 0.015)


def _board(right_side=False):
    uv = np.array([[40.0, 80.0], [60.0, 80.0], [60.0, 120.0], [40.0, 120.0]])
    if right_side:
        uv[:, 0] += 120
    return R.Board(uv=uv, tags=R.tag_centres([0, 1, 2, 3], uv), deg_per_readout=4.2)


@pytest.mark.parametrize("right_side", [False, True])
def test_render_frame_line_and_old_new(right_side):
    old = np.zeros((200, 200), np.uint8); new = np.full((200, 200), 128, np.uint8)
    tm = R.Timing(readout_ms=10.0, fps=10, lead_s=0.0, sweep_s=1.0, hold_s=0.0)
    im = np.asarray(R.render_frame(old, new, 5, tm, _board(right_side), 400))
    assert im.shape == (400, 400, 3)
    x = 300 if right_side else 100                            # inside the guide area, off the ruler and labels
    assert tuple(im[200, x]) == R.BLUE                        # line at row 100 of 200 -> y 200 of 400
    assert im[30, x].mean() > 100 and im[250, x].mean() < 60   # read rows bright (new), rows below still old


def test_dots_only_for_read_tags():
    old = np.zeros((200, 200), np.uint8)
    tm = R.Timing(readout_ms=10.0, fps=10, lead_s=0.0, sweep_s=1.0, hold_s=0.0)
    b = _board()                                              # one tag centred at (50, 100)
    before = np.asarray(R.render_frame(old, old, 4, tm, b, 400))   # line at row 80: tag not read
    after = np.asarray(R.render_frame(old, old, 6, tm, b, 400))    # line at row 120: tag read
    assert tuple(after[200, 100]) == R.AMBER and tuple(before[200, 100]) != R.AMBER
