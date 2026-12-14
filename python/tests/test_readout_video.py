import numpy as np
import pytest

from mvis_site import readout_video as R


def test_row_time_spans_readout():
    assert R.row_time_ms(0, 1920, 14.6) == 0
    assert R.row_time_ms(960, 1920, 14.6) == pytest.approx(7.3)
    assert R.row_time_ms(1920, 1920, 14.6) == pytest.approx(14.6)


def test_line_row_lead_sweep_hold():
    tm = R.Timing(fps=10, lead_s=0.5, sweep_s=2.0, hold_s=1.0)
    assert tm.n_frames == 35
    assert R.line_row(0, 100, tm) == -1          # lead: nothing read yet
    assert R.line_row(5, 100, tm) == 0           # sweep starts at the top row
    assert R.line_row(15, 100, tm) == 50         # halfway
    assert R.line_row(25, 100, tm) == 100        # bottom reached
    assert R.line_row(34, 100, tm) == 100        # hold
    assert tm.slowdown == pytest.approx(2000 / 14.6)


def test_compose_splits_old_and_new():
    old, new = np.full((4, 3), 200, np.uint8), np.full((4, 3), 10, np.uint8)
    out = R.compose(old, new, 2)
    assert (out[:2] == 10).all() and (out[2:] == round(200 * R.OLD_DIM)).all()
    assert (R.compose(old, new, -1) == round(200 * R.OLD_DIM)).all()
    assert (R.compose(old, new, 4) == 10).all()
    assert (R.compose(old, new, 1.2)[:2] == 10).all()      # a partly passed row counts as read
    with pytest.raises(ValueError):
        R.compose(old, new[:3], 1)


def test_board_rows():
    assert R.board_rows([[5, 30.5], [9, 12.0], [1, 20]]) == (12.0, 30.5)
    with pytest.raises(ValueError):
        R.board_rows([])


def test_render_frame_size_and_line():
    old = np.zeros((200, 200), np.uint8); new = np.full((200, 200), 128, np.uint8)
    tm = R.Timing(fps=10, lead_s=0.0, sweep_s=1.0, hold_s=0.0)
    im = np.asarray(R.render_frame(old, new, 5, tm, (40.0, 80.0), 100))
    assert im.shape == (100, 100, 3)
    assert tuple(im[50, 10]) == R.LINE                      # line at row 100 of 200 -> y 50 of 100
    assert im[20, 10].mean() > 100 and im[80, 10].mean() < 10   # read rows bright (new), rows below still old
