"""board_compare on a synthetic results tree, and the committed /benchmark/boards/ data against the page."""
import json
import re
import subprocess
import sys

import pytest

from mvis_site import REPO, board_compare as B

SCRIPT = REPO / "site/scripts/export_boards.py"
DATA = REPO / "site/src/data/boards/boards.json"
FIGURE = REPO / "site/public/media/benchmark/boards-insight9.svg"
PAGE = REPO / "site/src/content/docs/benchmark/boards.mdx"
IDS = [b[0] for b in B.BOARDS]


def run(i=0, n_cam=3, **kw):
    """An invented solved run; i shifts every value a little."""
    cams = [{"intr": [400.0 + 0.1 * i + c, 400.5, 320.004 + c, 240.0], "p_CinI_mm": [50.0 * c, 0.01 * i, 0.0],
             "td_ms": 2.0 + 0.01 * i, "reproj": 0.3 + 0.1 * c} for c in range(n_cam)]
    return {"ok": True, "reproj_rms_px": 0.3, "reproj_median_px": 0.1504, "reproj_n_corners": 1000 + i, "t_ga_ms": -1.0 + 0.02 * i,
            "cams": cams, "input": {"path": "/home/someone/take"}, "mvisdb": "/home/someone/db", **kw}


def make_tree(tmp, i9=None, x6=None):
    """<tmp>/<run folder>/cam_imu/cam_imu.json for the given {board: run} maps."""
    i9 = {b: run(i) for i, b in enumerate(IDS)} if i9 is None else i9
    x6 = {"aprilgrid": run(0, 2), "charuco": run(3, 2), "dot_big": run(ok=False, reproj_rms_px=float("nan"), reproj_n_corners=0)} if x6 is None else x6
    for sid, runs in (("i9", i9), ("x6", x6)):
        for b, r in runs.items():
            d = B.run_dir(tmp, sid, b) / "cam_imu"
            d.mkdir(parents=True)
            (d / "cam_imu.json").write_text(json.dumps(r))
    return tmp


def test_read_run_missing_is_none(tmp_path):
    assert B.read_run(tmp_path / "cam_imu.json") is None
    make_tree(tmp_path)
    assert B.read_run(B.run_dir(tmp_path, "i9", "charuco") / "cam_imu/cam_imu.json")["ok"] is True
    # the run folders are named in the module: one folder per set, and the later-recorded boards elsewhere
    assert B.run_dir(tmp_path, "x6", "charuco") == tmp_path / B.SETS["x6"]["dir"] / "charuco"
    assert B.run_dir(tmp_path, "x6", "hollow12x7") == tmp_path / B.LATER[("x6", "hollow12x7")]


def test_status():
    assert B.status(None) == "no result"
    assert B.status(run()) == "solved"
    assert B.status(run(ok=False)) == "no valid solve"
    assert B.status(run(reproj_rms_px=float("nan"))) == "no valid solve"
    assert B.status(run(reproj_rms_px=None)) == "no valid solve"
    assert B.status(run(reproj_n_corners=0)) == "no valid solve"
    # a solve with a huge error, in total or on one camera, is not a result
    assert B.status(run(reproj_rms_px=B.MAX_RMS_PX)) == "solved" and B.status(run(reproj_rms_px=290.0)) == "no valid solve"
    wild = run()
    wild["cams"][2]["reproj"] = 132.8
    assert B.status(wild) == "no valid solve"
    # input shapes that used to raise: null count, bool error, one camera, null t_ga, a NaN focal length, no cams
    nan_fx = run()
    nan_fx["cams"][0]["intr"][0] = float("nan")
    no_cams = run()
    del no_cams["cams"]
    for r in (run(reproj_n_corners=None), run(reproj_rms_px=True), run(n_cam=1), run(t_ga_ms=None), nan_fx, no_cams):
        assert B.status(r) == "no valid solve"


def test_dumps_never_writes_nan():
    with pytest.raises(ValueError):
        B.dumps({"a": float("nan")})
    assert B.rounded({"t_ga_ms": -0.0004, "td_ms": [-0.0004]}) == {"t_ga_ms": 0.0, "td_ms": [0.0]}
    assert "-0.0" not in B.dumps(B.rounded({"t_ga_ms": -0.0004}))


def test_values_and_rounding():
    v = B.board_values(run(2))
    assert v["fx"] == pytest.approx([400.2, 401.2, 402.2]) and v["baseline_mm"] == 50.0 and v["n_corners"] == 1002
    assert v["cam_rms_px"] == pytest.approx([0.3, 0.4, 0.5])
    r = B.rounded({**v, "board": "x"})
    assert r["cx"] == [320.0, 321.0, 322.0] and r["median_px"] == 0.15 and r["t_ga_ms"] == -0.96 and r["board"] == "x"
    assert not {"input", "mvisdb", "diagnostics", "board"} & set(v)


def test_rows_and_spread_skip_unsolved_boards(tmp_path):
    d = B.build(make_tree(tmp_path))
    i9, x6 = d["sets"]["i9"], d["sets"]["x6"]
    assert [r["board"] for r in i9["rows"]] == IDS and all(r["status"] == "solved" for r in i9["rows"])
    assert i9["spread"]["fx"][0] == {"min": 400.0, "max": 400.7, "range": 0.7, "n": 8}
    assert i9["spread"]["t_ga_ms"]["range"] == 0.14 and len(i9["spread"]["td_ms"]) == 3
    assert [r["board"] for r in x6["rows"]] == [b for b in IDS if b != "coded10x6"]
    st = {r["board"]: r["status"] for r in x6["rows"]}
    assert st["dot_big"] == "no valid solve" and st["chessboard"] == "no result" and st["charuco"] == "solved"
    # a board recorded later is a row, and stays out of the spread however far off it is
    assert i9["rows"][-1]["board"] == "hollow12x7" and i9["rows"][-1]["later"] is True and "later" not in i9["rows"][0]
    far = B.build(make_tree(tmp_path / "far", i9={b: run(500 if b == "hollow12x7" else i) for i, b in enumerate(IDS)}))
    assert far["sets"]["i9"]["spread"] == i9["spread"] and far["sets"]["i9"]["rows"][-1]["fx"][0] == 450.0
    assert "fx" not in x6["rows"][4] and x6["spread"]["fx"][1]["n"] == 2 and len(x6["spread"]["fx"]) == 2
    assert d["sets"]["x6"]["camera"] == "360° camera"
    rows = B.load_set(tmp_path, "x6")
    with pytest.raises(SystemExit, match="no x6 folder under the results folder"):
        B.load_set(tmp_path / "i9", "x6")
    assert B.spread(rows[:1], "fx", 0) is None and B.spreads(rows[:1]) == {}
    assert "/home/" not in B.dumps(d) and B.check_public(B.dumps(d)) == []


def test_ticks():
    assert B._ticks(329.92, 331.0) == ([329.5, 330.0, 330.5, 331.0], 1)
    assert B._ticks(-1.061, -0.827) == ([-1.1, -1.0, -0.9, -0.8], 1)
    assert B._ticks(0, 40) == ([0, 10, 20, 30, 40], 0)
    assert B._ticks(2.0, 2.0) == ([1.5, 2.0, 2.5], 1)


def test_figure_marks(tmp_path):
    rows = B.same_session(B.load_set(make_tree(tmp_path), "i9"))
    assert len(rows) == 8 and "Hollow" not in B.figure_svg(rows)
    svg = B.figure_svg(rows)
    n_dot = sum(r["kind"] == "dot" for r in rows)
    assert svg.count("<rect") == 3 * n_dot + 1 and svg.count("<circle") == 3 * (8 - n_dot) + 1  # + the key
    assert svg.count("<title>") == 1 + 3 * (8 + 1)  # the figure, then each mark and each mean line
    assert "Size-coded dots 20×11: 400.70" in svg and "Left focal length (px)" in svg
    part = B.panel_svg(B.load_set(tmp_path, "x6"), "baseline_mm", None, "Lens distance", 0, 320)
    assert part.count("<circle") == 2 and part.count("<rect") == 0 and "Big circles" in part
    # the larger value sits higher (smaller y), and negative numbers carry a true minus
    low, high = (float(m) for m in re.findall(r'<circle cx="[\d.]+" cy="([\d.]+)"', B.panel_svg(rows[:2], "fx", 0, "t", 0, 320)))
    assert rows[1]["fx"][0] > rows[0]["fx"][0] and high < low
    assert "AprilGrid 6×6: −1.000</title>" in svg and ": -" not in svg and ">-" not in svg and B._num(-0.5, 1) == "−0.5"


def test_thumbnails(tmp_path):
    from PIL import Image

    for b in B.BOARDS:
        Image.new("RGB", (960, 540), "white").save(tmp_path / b[-1])
    out = B.thumbnails(tmp_path, tmp_path / "t/boards")
    assert [p.name for p in out] == [f"{i}.png" for i in IDS]
    im = Image.open(out[0])
    assert im.size == (B.THUMB_W, 270) and im.mode == "L"


def test_check_public_refuses_a_path_and_a_word():
    assert B.check_public('{"a": "/home/someone/x"}')
    assert B.check_public('{"a": 1}', "<text>the winner</text>")
    assert B.check_public('{"a": "plain"}', "<text>plain</text>") == []


def test_export_writes_and_refuses(tmp_path, monkeypatch):
    out, fig = tmp_path / "o/boards.json", tmp_path / "f/fig.svg"
    assert B.export(make_tree(tmp_path / "ok"), out, fig) == [out, fig]
    assert json.loads(out.read_text())["version"] == B.VERSION and fig.read_text().startswith("<svg")
    bad = make_tree(tmp_path / "bad", i9={b: run(i, ok=b != "dot") for i, b in enumerate(IDS) if b != "coded20x11"})
    with pytest.raises(SystemExit, match="refusing to write: i9 has no valid solve for dot, coded20x11"):
        B.export(bad, tmp_path / "no.json", tmp_path / "no.svg")
    monkeypatch.setattr(B, "check_public", lambda text, fig: ["a problem"])
    with pytest.raises(SystemExit, match="refusing to write: .*a problem"):
        B.export(tmp_path / "ok", tmp_path / "no.json", tmp_path / "no.svg")
    assert not (tmp_path / "no.json").exists() and not (tmp_path / "no.svg").exists()


def test_script_on_synthetic_tree(tmp_path):
    out, fig = tmp_path / "boards.json", tmp_path / "fig.svg"
    r = subprocess.run([sys.executable, str(SCRIPT), str(make_tree(tmp_path / "in")), "--out", str(out), "--figure", str(fig)],
                       check=True, capture_output=True, text=True)
    assert r.stdout.count("wrote") == 2 and out.read_text() == B.dumps(B.build(tmp_path / "in"))
    assert fig.read_text() == B.figure_svg(B.same_session(json.loads(out.read_text())["sets"]["i9"]["rows"]))


def test_committed_data_is_public_and_matches_the_page():
    text, page = DATA.read_text(), PAGE.read_text()
    assert B.check_public(text, FIGURE.read_text()) == []
    d = json.loads(text)
    i9, x6 = d["sets"]["i9"], d["sets"]["x6"]
    assert FIGURE.read_text() == B.figure_svg(B.same_session(i9["rows"]))
    assert [r["status"] for r in i9["rows"]] == ["solved"] * 9 and [r["board"] for r in i9["rows"] if r.get("later")] == ["hollow12x7"]
    assert {p.stem for p in (FIGURE.parent / "boards").glob("*.png")} == set(IDS)
    two = lambda v: f"{v:.2f}"
    sp = i9["spread"]
    row = {r["board"]: r for r in B.same_session(i9["rows"])}
    hol, xrow = i9["rows"][-1], {r["board"]: r for r in x6["rows"]}
    span = lambda k: f'{two(sp[k]["min"])} to {two(sp[k]["max"])}'.replace("-", "−")
    fx0, fx2, td = sp["fx"][0], sp["fx"][2], sp["td_ms"]
    agree = [xrow[b] for b in ("charuco", "coded20x11", "hollow12x7")]  # the three 360° boards that agree
    chess = xrow["chessboard"]
    three = lambda k, f=two: "{}, {} and {}".format(*(f(v) for v in k))
    flat = re.sub(r"\s+", " ", page)
    for want in (f'spans {two(fx0["range"])} px of 330 ({fx0["range"] / 330:.2%})'.replace("%", " %"),
                 f'{two(sp["baseline_mm"]["range"])} mm of 99.4', f'$t_{{ga}}$ {two(sp["t_ga_ms"]["range"])} ms',
                 f'baseline within {two(sp["baseline_mm"]["range"])} mm', f'offset within {two(sp["t_ga_ms"]["range"])} ms',
                 f'{two(fx0["min"])} to {two(fx0["max"])} px, a span of {two(fx0["range"])} px',
                 f'{span("baseline_mm")} mm, a span of {two(sp["baseline_mm"]["range"])} mm',
                 f'{span("t_ga_ms")} ms, a span of {two(sp["t_ga_ms"]["range"])} ms',
                 f'right camera spans {two(sp["fx"][1]["range"])} px',
                 f'colour camera {two(fx2["range"])} px of 770 ({fx2["range"] / 770:.2%})'.replace("%", " %"),
                 f'within {two(max(sp[k][i]["range"] for k in ("cx", "cy") for i in (0, 1)))} px.',
                 f'spans {two(td[0]["range"])} ms on the stereo pair and {two(td[2]["range"])} ms on the colour',
                 f'{two(sp["median_px"]["min"])} to {two(sp["median_px"]["max"])} px on every board',
                 f'{max(r["n_corners"] for r in row.values()):,}, against {row["dot"]["n_corners"]:,}',
                 f'{row["chessboard"]["rms_px"]:.3f} px on the chessboard and {row["aprilgrid"]["rms_px"]:.3f} px on the AprilGrid',
                 f'RMS {two(row["chessboard"]["cam_rms_px"][2])} and {two(row["aprilgrid"]["cam_rms_px"][2])} px there',
                 f'({two(row["chessboard"]["cam_rms_px"][0])} and {two(row["chessboard"]["cam_rms_px"][1])} px',
                 f'{two(hol["fx"][0])} px and a baseline of {two(hol["baseline_mm"])} mm, {two(sp["baseline_mm"]["min"] - hol["baseline_mm"])} mm below',
                 f'$t_{{ga}}$ is {two(hol["t_ga_ms"])} ms, {two(hol["t_ga_ms"] - sp["t_ga_ms"]["max"])} ms above'.replace("-", "−"),
                 f'RMS {hol["rms_px"]:.3f} px and median {hol["median_px"]:.3f} px, the lowest in the table',
                 f'({two(hol["fx"][0])} px on the hollow board two days later)',
                 f'lenses is {three(r["baseline_mm"] for r in agree)} mm ({two(max(r["baseline_mm"] for r in agree) - min(r["baseline_mm"] for r in agree))} mm apart)',
                 f'first lens is within {two(max(r["fx"][0] for r in agree) - min(r["fx"][0] for r in agree))} px',
                 f'RMS errors are {three(r["rms_px"] for r in agree)} px',
                 f'Lens distance {three(r["baseline_mm"] for r in agree)} mm',
                 f'focal length {three(r["fx"][0] for r in agree)} px on the first lens and {three(r["fx"][1] for r in agree)} px on the second',
                 f'$t_{{ga}}$ {three(r["t_ga_ms"] for r in agree)} ms',
                 f'RMS {three(r["rms_px"] for r in agree)} px, median {three((r["median_px"] for r in agree), lambda v: f"{v:.3f}")} px',
                 f'(RMS {two(chess["rms_px"])} px), yet its lens distance is {two(chess["baseline_mm"])} mm and its focal length {two(chess["fx"][0])} px',
                 f'RMS {two(chess["rms_px"])} px, but lens distance {two(chess["baseline_mm"])} mm and focal lengths {two(chess["fx"][0])} and {two(chess["fx"][1])} px'):
        assert want in flat, want
    st = {b: r["status"] for b, r in xrow.items()}
    assert [b for b in st if st[b] == "solved"] == ["charuco", "chessboard", "coded20x11", "hollow12x7"]
    assert [b for b in st if st[b] == "no valid solve"] == ["aprilgrid", "dot", "dot_big", "coded12x7"] and xrow["hollow12x7"]["later"]
    assert max(abs(chess["baseline_mm"] - r["baseline_mm"]) for r in agree) > 2  # why the page says it disagrees
    # the page's own honesty lines, and words it must not use
    for line in ("Each board is one recording, so the differences between boards include the scatter between takes.",
                 "The coded dot board is not in a release yet.", "We have not found the cause"):
        assert line in re.sub(r"\s+", " ", page), line
    assert not re.search(r"symmetric|fit filter|IMU time offset \$t_\{ga\}", page, re.I)


def test_colour_camera_section_matches_the_data():
    i9 = json.loads(DATA.read_text())["sets"]["i9"]
    rows, sp = B.same_session(i9["rows"]), i9["spread"]
    flat = re.sub(r"\s+", " ", PAGE.read_text())
    two = lambda v: f"{v:.2f}".replace("-", "−")
    rms = sorted(r["cam_rms_px"][2] for r in rows)
    for want in (f'{two(sp["fx"][2]["min"])} to {two(sp["fx"][2]["max"])} px over the eight boards, a span of {two(sp["fx"][2]["range"])} px',
                 f'within {two(sp["cx"][2]["range"])} px across and {two(sp["cy"][2]["range"])} px down, against {two(max(sp[k][i]["range"] for k in ("cx", "cy") for i in (0, 1)))} px',
                 f'{two(sp["colour_mm"]["min"])} to {two(sp["colour_mm"]["max"])} mm, a span of {two(sp["colour_mm"]["range"])} mm',
                 f'{two(sp["td_ms"][2]["min"])} to {two(sp["td_ms"][2]["max"])} ms, a span of {two(sp["td_ms"][2]["range"])} ms. The stereo pair spans {two(max(sp["td_ms"][i]["range"] for i in (0, 1)))} ms',
                 f'{two(rms[0])} to {two(rms[5])} px on six boards, and {two(rms[6])} and {two(rms[7])} px'):
        assert want in flat, want
    assert all(r["cam_rms_px"][2] >= 2 * max(r["cam_rms_px"][:2]) for r in i9["rows"])          # "at least twice"
    assert "colour_mm" not in json.loads(DATA.read_text())["sets"]["x6"]["spread"]              # two lenses: no third camera
