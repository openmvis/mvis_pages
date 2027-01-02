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
            "cams": cams, "input": {"path": "/home/someone/take"}, "mvisdb": "/home/someone/db",
            "readout_ms": [30.0 + 0.1 * c if c > 1 else 1e-10 for c in range(n_cam)], **kw}  # make_tree moves it to the calibration file


def make_tree(tmp, i9=None, x6=None):
    """<tmp>/<run folder>/cam_imu/cam_imu.json for the given {board: run} maps."""
    i9 = {b: run(i) for i, b in enumerate(IDS)} if i9 is None else i9
    x6 = {"charuco": run(0, 2), "coded20x11": run(3, 2), "dot_big": run(ok=False, reproj_rms_px=float("nan"), reproj_n_corners=0)} if x6 is None else x6
    dirs = [B.run_dir(tmp, sid, b) for sid, runs in (("i9", i9), ("x6", x6)) for b in runs]
    for d, r in zip(dirs + [tmp / f for f, _ in B.SETS["i9"]["repeats"].values()], [*i9.values(), *x6.values(), run(20)]):
        (d / "cam_imu").mkdir(parents=True)
        (d / "cam_imu/cam_imu.json").write_text(json.dumps({k: v for k, v in r.items() if k != "readout_ms"}))
        (d / "cam_imu/cam_imu_calib.yaml").write_text("cameras:\n" + "".join(  # seconds, as the toolbox writes them
            f"- id: {c}\n  rolling_shutter_readout: {v / 1e3!r}\n" for c, v in enumerate(r["readout_ms"])))
    return tmp


def test_read_run_missing_is_none(tmp_path):
    assert B.read_run(tmp_path / "cam_imu.json") is None
    make_tree(tmp_path)
    assert B.read_run(B.run_dir(tmp_path, "i9", "charuco") / "cam_imu/cam_imu.json")["ok"] is True
    d = B.run_dir(tmp_path, "i9", "charuco") / "cam_imu"
    assert B.read_run(d / "cam_imu.json")["readout_ms"] == pytest.approx([1e-10, 1e-10, 30.2])   # from the calibration file, in ms
    assert B.rounded(B.board_values(B.read_run(d / "cam_imu.json")))["readout_ms"] == [0.0, 0.0, 30.2]
    assert B.status({**B.read_run(d / "cam_imu.json"), "readout_ms": [0.0, 0.0]}) == "no valid solve"   # one camera has none
    (d / "cam_imu_calib.yaml").unlink()                                                    # no readout time: not shown as a result
    assert B.status(B.read_run(d / "cam_imu.json")) == "no valid solve"
    # the run folders are named in the module, board by board, each with its recording date
    assert B.run_dir(tmp_path, "x6", "charuco") == tmp_path / "board_comparison_20261228/x6_main/charuco"
    assert B.SETS["x6"]["runs"]["aprilgrid"] == ("board_retakes_20270101/x6_aprilgrid", "2027-01-01")   # a second take
    assert B.SETS["i9"]["runs"]["hollow12x7"] == ("hollow_boards_20261231/h12x7", "2026-12-31")
    for s in B.SETS.values():                    # every board of the page has a run on each camera: no 10×6 anywhere
        assert list(s["runs"]) and set(s["runs"]) == set(IDS) and not [b for b in IDS if "10x6" in b]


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
    # each row carries its recording date, and a spread is over the rows of one date
    dates = {r["board"]: r["date"] for r in i9["rows"]}
    assert [b for b in IDS if dates[b] == "2026-12-31"] == ["hollow12x7", "hollow15x8", "hollow20x11"]
    assert [b for b in IDS if dates[b] == "2026-12-28"] == ["coded12x7"] and sum(d == "2027-01-01" for d in dates.values()) == 7
    assert list(i9["spread"]) == ["2026-12-31", "2027-01-01"]          # the date with one board has no spread, not a spread of zero
    first, later = i9["spread"]["2027-01-01"], i9["spread"]["2026-12-31"]
    assert first["fx"][0] == {"min": 400.0, "max": 400.7, "range": 0.7, "n": 7}      # run 5 is size-coded 12×7, alone on its date
    assert later["fx"][0] == {"min": 400.8, "max": 401.0, "range": 0.2, "n": 3}
    assert first["t_ga_ms"]["range"] == 0.14 and len(first["td_ms"]) == 3
    assert [r["board"] for r in x6["rows"]] == IDS
    st = {r["board"]: r["status"] for r in x6["rows"]}
    assert st["dot_big"] == "no valid solve" and st["chessboard"] == "no result" and st["charuco"] == "solved"
    # a row far off on another date leaves the first date's spread alone
    far = B.build(make_tree(tmp_path / "far", i9={b: run(500 if b == "hollow12x7" else i) for i, b in enumerate(IDS)}))
    assert far["sets"]["i9"]["spread"]["2027-01-01"] == first and far["sets"]["i9"]["rows"][IDS.index("hollow12x7")]["fx"][0] == 450.0
    assert "fx" not in x6["rows"][4] and list(x6["spread"]) == ["2026-12-28"]          # a date with one solved row has no spread
    assert x6["spread"]["2026-12-28"]["fx"][1]["n"] == 2 and len(x6["spread"]["2026-12-28"]["fx"]) == 2
    assert d["sets"]["x6"]["camera"] == "360° camera"
    # a repeat take is kept apart from the rows
    assert [(r["board"], r["date"], r["fx"][0]) for r in i9["repeats"]] == [("hollow12x7", "2026-12-30", 402.0)]
    assert [(r["board"], r["status"]) for r in x6["repeats"]] == [(b, "no result") for b in ("chessboard", "hollow15x8", "hollow20x11")]
    rows = B.load_set(tmp_path, "x6")
    assert list(B.by_date(rows)) == sorted({r["date"] for r in rows}) and sum(map(len, B.by_date(rows).values())) == len(rows)
    with pytest.raises(SystemExit, match="no x6 folder under the results folder"):
        B.load_set(tmp_path / "nothing here", "x6")
    assert B.spread(rows[:1], "fx", 0) is None and B.spreads(rows[:1]) == {}
    assert "/home/" not in B.dumps(d) and B.check_public(B.dumps(d)) == []


def test_ticks():
    assert B._ticks(329.92, 331.0) == ([329.5, 330.0, 330.5, 331.0], 1)
    assert B._ticks(-1.061, -0.827) == ([-1.1, -1.0, -0.9, -0.8], 1)
    assert B._ticks(0, 40) == ([0, 10, 20, 30, 40], 0)
    assert B._ticks(2.0, 2.0) == ([1.5, 2.0, 2.5], 1)


def test_figure_marks(tmp_path):
    rows = B.load_set(make_tree(tmp_path), "i9")
    svg = B.figure_svg(rows)
    n, n_dot = len(rows), sum(r["kind"] == "dot" for r in rows)
    assert n == 11 and svg.startswith('<svg') and "<title>11 board patterns on one stereo camera" in svg
    assert svg.count("<rect") == 3 * n_dot + 1 and svg.count("<circle") == 3 * (n - n_dot) + 1  # + the key
    assert svg.count("<title>") == 1 + 3 * (n + 2)  # the figure, then each mark and the mean line of the two dates with several boards
    assert "Size-coded dots 20×11: 400.70" in svg and "Hollow-coded dots 20×11: 401.00" in svg and "Left focal length (px)" in svg
    # the three recording dates are named in each panel as month-day; a date with one board has no mean line
    assert all(svg.count(f">{d}</text>") == 3 for d in ("12-28", "12-31", "01-01")) and svg.count("stroke-dasharray") == 6
    assert "Mean, 2027-01-01: " in svg and "Mean, 2026-12-31: 400.90" in svg and "Mean, 2026-12-28" not in svg
    assert "mean of one recording date" in svg
    order = [m for m in re.findall(r">([A-Z][\w ×]+)</text>", B.panel_svg(rows, "fx", 0, "t", 0, 320))]
    assert order[:5] == ["Coded 12×7", "Hollow 12×7", "Hollow 15×8", "Hollow 20×11", "AprilGrid"] and order[-1] == "Coded 20×11"   # columns run oldest date first
    alone = B.panel_svg([r for r in rows if r["date"] == "2026-12-28"], "fx", 0, "t", 0, 320)   # a date with one board: its mark, no mean line
    assert alone.count("<rect") == 1 and "Mean, " not in alone
    assert not re.search(r"\b(eight|nine|ten)\b", svg, re.I)
    part = B.panel_svg(B.load_set(tmp_path, "x6"), "baseline_mm", None, "Lens distance", 0, 320)
    assert part.count("<circle") == 1 and part.count("<rect") == 1 and "Big circles" in part
    one = B.panel_svg(rows[:3], "fx", 0, "t", 0, 320)                 # one date: no date label, no divider
    assert "01-01</text>" not in one and "stroke-dasharray" not in one and one.count("Mean, ") == 1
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
    bad = make_tree(tmp_path / "bad", i9={b: run(i, ok=b != "dot") for i, b in enumerate(IDS) if b != "coded20x11"})  # one not valid, one missing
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
    assert fig.read_text() == B.figure_svg(json.loads(out.read_text())["sets"]["i9"]["rows"])


def _page():
    d = json.loads(DATA.read_text())
    return d["sets"]["i9"], d["sets"]["x6"], re.sub(r"\s+", " ", PAGE.read_text())


two = lambda v: f"{v:.2f}".replace("-", "−")
three = lambda v: f"{v:.3f}"


def _lo_hi(vals, f=two):
    vals = list(vals)
    return f"{f(min(vals))} to {f(max(vals))}"


def _list(vals, f=two):
    return "{}, {} and {}".format(*(f(v) for v in vals))


def test_committed_data_is_public_and_has_the_rows_of_the_page():
    text = DATA.read_text()
    assert B.check_public(text, FIGURE.read_text()) == []
    d = json.loads(text)
    i9, x6 = d["sets"]["i9"], d["sets"]["x6"]
    assert d["version"] == B.VERSION and FIGURE.read_text() == B.figure_svg(i9["rows"])
    assert {p.stem for p in (FIGURE.parent / "boards").glob("*.png")} == set(IDS)
    for s in (i9, x6):                                         # ten boards on each camera, none of them 10×6, all solved
        assert [r["board"] for r in s["rows"]] == IDS and len(IDS) == 11 and "10x6" not in text and "10×6" not in text
        assert [r["status"] for r in s["rows"]] == ["solved"] * 11
    assert {r["board"]: r["date"] for r in i9["rows"]} == {
        **{b: "2027-01-01" for b in ("aprilgrid", "charuco", "chessboard", "dot", "dot_big", "coded15x8", "coded20x11")},
        **{b: "2026-12-31" for b in ("hollow12x7", "hollow15x8", "hollow20x11")}, "coded12x7": "2026-12-28"}
    assert {r["board"]: r["date"] for r in x6["rows"]} == {
        **{b: "2027-01-01" for b in ("aprilgrid", "dot", "dot_big", "coded12x7", "coded15x8")},
        **{b: "2027-01-02" for b in ("chessboard", "hollow15x8", "hollow20x11")},
        "charuco": "2026-12-28", "coded20x11": "2026-12-28", "hollow12x7": "2026-12-30"}
    assert list(i9["spread"]) == ["2026-12-31", "2027-01-01"]        # size-coded 12×7 is alone on 2026-12-28: no spread, no mean line
    assert "Mean, 2026-12-28" not in FIGURE.read_text() and FIGURE.read_text().count("Mean, ") == 6
    assert [(r["board"], r["date"], r["status"]) for r in i9["repeats"]] == [("hollow12x7", "2026-12-30", "solved")]
    assert [(r["board"], r["date"], r["status"]) for r in x6["repeats"]] == [(b, "2027-01-01", "solved") for b in ("chessboard", "hollow15x8", "hollow20x11")]
    page = PAGE.read_text()
    for b in B.BOARDS:                                         # a picture and a table line per board, and no other
        assert f'/media/benchmark/boards/{b[0]}.png' in page and re.search(rf"(?m)^\| {re.escape(b[1])}( \(not in a release yet\))? \| {b[3]} \|", page), b[0]
    assert page.count("/media/benchmark/boards/") == 11 and len(re.findall(r"(?m)^\| .* \| \d+ \| ", page)) == 11
    assert "10×6" not in page and "10x6" not in page and "two days later" not in page
    for rel in ("benchmark/boards.mdx", "guides/board-setup.mdx", "about/faq.mdx", "about/changelog.mdx"):   # rows are grouped by recording day
        assert not re.search(r"first session|one session|toolbox builds|earlier build", (PAGE.parents[1] / rel).read_text()), rel
    assert "Looper Insight 9" in page and "Insta360 X6" in page                       # the device names stay on this page


def _span(vals, dec=2):
    """The width of a list of rounded values, as the page prints it."""
    vals = list(vals)
    return two(round(max(vals) - min(vals), dec))


def test_stereo_text_matches_the_data():
    i9, _, flat = _page()
    s01, s31 = i9["spread"]["2027-01-01"], i9["spread"]["2026-12-31"]
    rows = i9["rows"]
    row = {r["board"]: r for r in rows}
    day = [r for r in rows if r["date"] == "2027-01-01"]             # the seven boards recorded on the same day
    hol = [row[b] for b in ("hollow12x7", "hollow15x8", "hollow20x11")]
    others = [r for r in rows if r["date"] != "2027-01-01"]
    assert [r["board"] for r in rows if r["date"] == "2026-12-31"] == [r["board"] for r in hol] and len(day) == 7
    rep, c12 = i9["repeats"][0], row["coded12x7"]
    assert [r["board"] for r in rows if r["date"] == "2026-12-28"] == ["coded12x7"] and others == [c12] + hol
    span = lambda sp, k: f'{two(sp[k]["min"])} to {two(sp[k]["max"])}'
    fx0, fx2, td, base, tga = s01["fx"][0], s01["fx"][2], s01["td_ms"], s01["baseline_mm"], s01["t_ga_ms"]
    pair_pp = two(max(s01[k][i]["range"] for k in ("cx", "cy") for i in (0, 1)))
    d_fx, d_b, d_t = (abs(row["hollow12x7"]["fx"][0] - rep["fx"][0]), abs(row["hollow12x7"]["baseline_mm"] - rep["baseline_mm"]),
                      abs(row["hollow12x7"]["t_ga_ms"] - rep["t_ga_ms"]))
    all_fx, all_b, all_t = _span(r["fx"][0] for r in rows), _span(r["baseline_mm"] for r in rows), _span((r["t_ga_ms"] for r in rows), 3)
    above = [r for r in others if r["fx"][0] > fx0["max"]]            # other-day boards above the focal range of the seven
    rms2 = sorted(r["cam_rms_px"][2] for r in rows)
    pair = [v for r in rows if r["board"] != "chessboard" for v in r["cam_rms_px"][:2]]
    ro = [r["readout_ms"][2] for r in rows]
    dots, corners = [r for r in rows if r["kind"] == "dot"], [r for r in rows if r["kind"] == "corner"]
    again = [r["board"] for r in day if r["board"] != "coded15x8"]   # size-coded 15×8 has one take only
    for want in (f'All {len(rows)} boards solve. Over the {len(day)} boards recorded on the same day (2027-01-01)',
                 f'spans {two(fx0["range"])} px of 330 ({fx0["range"] / 330:.2%})'.replace("%", " %"),
                 f'{two(base["range"])} mm of 99.4', f'$t_{{ga}}$ {two(tga["range"])} ms.',
                 f'left focal length within {two(fx0["range"])} px of 330, baseline within {two(base["range"])} mm, gyro–accel time offset within {two(tga["range"])} ms',
                 f'lie within {all_fx} px, {all_b} mm and {all_t} ms',
                 f'Their baseline is {_lo_hi(r["baseline_mm"] for r in others)} mm, inside that range',
                 f'above it, by up to {two(max(r["fx"][0] for r in others) - fx0["max"])} px',
                 f'spans {all_fx} px ({float(all_fx) / 330:.2%}), the baseline {all_b} mm and $t_{{ga}}$ {all_t} ms'.replace("%", " %"),
                 f'differs from its row by {two(d_fx)} px, {two(d_b)} mm and {two(d_t)} ms',
                 # the figure's alt text
                 f'{two(fx0["min"])} to {two(fx0["max"])} px, a span of {two(fx0["range"])} px',
                 f'{span(s01, "baseline_mm")} mm, a span of {two(base["range"])} mm',
                 f'{span(s01, "t_ga_ms")} ms, a span of {two(tga["range"])} ms',
                 # section 2
                 f'right camera spans {two(s01["fx"][1]["range"])} px',
                 f'colour camera {two(fx2["range"])} px of 770 ({fx2["range"] / 770:.2%})'.replace("%", " %"),
                 f'within {pair_pp} px.',
                 f'spans {two(td[0]["range"])} ms on the stereo pair and {two(td[2]["range"])} ms on the colour',
                 f'{_lo_hi(r["median_px"] for r in rows)} px on all {len(rows)} boards',
                 f'{max(r["n_corners"] for r in rows):,}, against {min(r["n_corners"] for r in rows):,} for the big-dot circle grid',
                 f'{row["chessboard"]["rms_px"]:.3f} px on the chessboard and {row["aprilgrid"]["rms_px"]:.3f} px on the AprilGrid',
                 f'RMS {two(row["chessboard"]["cam_rms_px"][2])} and {two(row["aprilgrid"]["cam_rms_px"][2])} px there',
                 f'({two(row["chessboard"]["cam_rms_px"][0])} and {two(row["chessboard"]["cam_rms_px"][1])} px, against {_lo_hi(pair)} px on the other boards)',
                 f'one day earlier:** the left focal length is {_lo_hi(r["fx"][0] for r in hol)} px, a span of {two(s31["fx"][0]["range"])} px',
                 f'the baseline {span(s31, "baseline_mm")} mm, a span of {two(s31["baseline_mm"]["range"])} mm',
                 f'$t_{{ga}}$ {span(s31, "t_ga_ms")} ms, a span of {two(s31["t_ga_ms"]["range"])} ms',
                 f'The focal length of 15×8 and 20×11 is {two(hol[1]["fx"][0] - fx0["max"])} and {two(hol[2]["fx"][0] - fx0["max"])} px above that range',
                 f'RMS error is {_list((r["rms_px"] for r in hol), three)} px and their median {_list((r["median_px"] for r in hol), three)} px',
                 f'four days earlier:** a left focal length of {two(c12["fx"][0])} px, a baseline of {two(c12["baseline_mm"])} mm and $t_{{ga}}$ {two(c12["t_ga_ms"])} ms.',
                 f'the focal length is {two(c12["fx"][0] - fx0["max"])} px above it and $t_{{ga}}$ {two(tga["min"] - c12["t_ga_ms"])} ms below',
                 f'Its RMS error is {three(c12["rms_px"])} px and its median {three(c12["median_px"])} px, from {c12["n_corners"]:,} points',
                 f'on {rep["date"]} gives a left focal length of {two(rep["fx"][0])} px, a baseline of {two(rep["baseline_mm"])} mm and $t_{{ga}}$ {two(rep["t_ga_ms"])} ms, with an RMS error of {three(rep["rms_px"])} px',
                 f'That is {two(d_fx)} px, {two(d_b)} mm and {two(d_t)} ms from its row',
                 f'the seven boards of 2027-01-01 ({two(tga["range"])} ms), and the baseline difference is nearly as large as theirs ({two(base["range"])} mm)',
                 # the colour camera
                 f'{two(fx2["min"])} to {two(fx2["max"])} px over the seven boards of 2027-01-01, a span of {two(fx2["range"])} px',
                 f'the eight dot-centre boards read {_lo_hi(r["fx"][2] for r in dots)} px and the three corner boards {_lo_hi(r["fx"][2] for r in corners)} px',
                 f'within {two(s01["cx"][2]["range"])} px across and {two(s01["cy"][2]["range"])} px down, against {pair_pp} px',
                 f'{two(s01["colour_mm"]["min"])} to {two(s01["colour_mm"]["max"])} mm, a span of {two(s01["colour_mm"]["range"])} mm',
                 f'{two(td[2]["min"])} to {two(td[2]["max"])} ms, a span of {two(td[2]["range"])} ms. The stereo pair spans {two(max(td[i]["range"] for i in (0, 1)))} ms',
                 f'**Readout time:** {_lo_hi(ro)} ms over all {len(rows)} boards, a span of {_span(ro)} ms',
                 f'The AprilGrid reads lowest; the other ten boards read {_lo_hi(sorted(ro)[1:])} ms',
                 f'{two(rms2[0])} to {two(rms2[8])} px on nine of the 11 boards, and {two(rms2[9])} and {two(rms2[10])} px on the AprilGrid and the chessboard',
                 "On every board it is at least 1.9 times",
                 # what we cannot say yet
                 f'{_lo_hi(r["fx"][2] for r in dots)} px on the eight dot-centre boards against {_lo_hi(r["fx"][2] for r in corners)} px on the three corner boards',
                 f'the groups overlap: {_lo_hi(r["fx"][0] for r in dots)} px against {_lo_hi(r["fx"][0] for r in corners)} px',
                 "Recording days, stereo camera:** size-coded dots 12×7 on 2026-12-28, the 3 hollow-coded boards on 2026-12-31 and the other 7 boards on 2027-01-01",
                 'Seven 360° rows were recorded again, on 2027-01-01 and 2027-01-02, and six stereo rows on 2027-01-01',
                 "six rows are second takes, recorded on 2027-01-01 so that the recordings can be published: the AprilGrid, the ChArUco board, "
                 "the chessboard, both circle grids and the size-coded dots 20×11",
                 f'Looper Insight 9](/devices/looper-insight9/), {len(rows)} recordings'):
        assert want in flat, want
    # what the sentences around the numbers claim
    assert again == ["aprilgrid", "charuco", "chessboard", "dot", "dot_big", "coded20x11"]                 # "six rows are second takes"
    from datetime import date
    gap = lambda r: (date.fromisoformat("2027-01-01") - date.fromisoformat(r["date"])).days
    assert {gap(r) for r in hol} == {1} and gap(c12) == 4 and gap(rep) == 2            # "one day earlier", "four days earlier"; the repeat is one day before its row
    assert [len({r["date"] for r in s["rows"]}) for s in _page()[:2]] == [3, 4]         # "from three days"; "three for the stereo camera and four for the 360° camera"
    assert all(base["min"] <= r["baseline_mm"] <= base["max"] for r in others)          # "inside that range"
    assert all(tga["min"] <= r["t_ga_ms"] <= tga["max"] for r in hol) and c12["t_ga_ms"] < tga["min"]   # hollow inside, 12×7 below
    assert [r["board"] for r in above] == ["coded12x7", "hollow15x8", "hollow20x11"] and hol[0]["fx"][0] <= fx0["max"]   # "three of them"
    assert not [r for r in others if r["fx"][0] < fx0["min"]]
    assert d_t > tga["range"] and 0.9 * base["range"] <= d_b < base["range"]            # "larger than the span", "nearly as large"
    assert d_b >= 0.9 * float(all_b) and d_t >= 0.9 * float(all_t)                      # "about as much as all 11 boards differ"
    assert float(all_fx) / 330 < 0.002 and float(all_b) < 0.4                           # the FAQ's "within 0.2 %" and "within 0.4 mm"
    assert all(r["cam_rms_px"][2] >= 1.9 * max(r["cam_rms_px"][:2]) for r in rows)      # "at least 1.9 times"
    assert min(r["fx"][2] for r in dots) > max(r["fx"][2] for r in corners) and len(dots) == 8 and len(corners) == 3   # "read higher" on the colour camera
    assert min(r["fx"][0] for r in dots) < max(r["fx"][0] for r in corners)             # "the groups overlap" on the left camera
    assert {r["board"] for r in rows if r["cam_rms_px"][2] in rms2[9:]} == {"aprilgrid", "chessboard"} and min(ro) == row["aprilgrid"]["readout_ms"][2]
    assert min(row["chessboard"]["cam_rms_px"][:2]) > max(pair)                         # "the stereo pair is also high"
    assert all(min(r["median_px"] for r in rows) <= row[b]["median_px"] <= max(r["median_px"] for r in rows if r["board"] not in ("chessboard", "aprilgrid"))
               for b in ("chessboard", "aprilgrid"))                                    # "medians like the other boards"
    assert row["hollow20x11"]["n_corners"] == max(r["n_corners"] for r in rows) and row["dot_big"]["n_corners"] == min(r["n_corners"] for r in rows)
    assert "colour_mm" not in _page()[1]["spread"]["2026-12-28"]                         # two lenses: no third camera
    faq, guide = ((PAGE.parents[1] / rel).read_text() for rel in ("about/faq.mdx", "guides/board-setup.mdx"))
    assert "the left focal length within 0.2 % and the\n  baseline within 0.4 mm" in faq
    assert "They differ in baseline and time offset about as much as the eleven boards differ from each other" in guide


def test_360_text_matches_the_data():
    _, x6, flat = _page()
    rows = x6["rows"]
    row = {r["board"]: r for r in rows}
    coded, plain = [r for r in rows if r["coded"]], [row[b] for b in ("chessboard", "dot", "dot_big")]
    assert len(coded) == 8 and [r["board"] for r in rows if not r["coded"]] == [r["board"] for r in plain]
    dist = lambda rs: [r["baseline_mm"] for r in rs]
    fx = lambda rs, i=0: [r["fx"][i] for r in rs]
    ro = lambda rs: [v for r in rs for v in r["readout_ms"]]
    assert (f"The eight coded boards read {_lo_hi(ro(coded))} ms,  a span of {_span(ro(coded))} ms. The three boards "
            f"without a code read {_lo_hi(ro(plain))} ms; the circle grid is the lowest.").replace("  ", " ") in flat
    assert min(ro(plain)) == min(row["dot"]["readout_ms"])
    c12, c15, dot = row["coded12x7"], row["coded15x8"], row["dot"]
    tga = [r["t_ga_ms"] for r in rows]
    days = {d: sum(r["date"] == d for r in rows) for d in sorted({r["date"] for r in rows})}
    i9_all_b = _span(r["baseline_mm"] for r in _page()[0]["rows"])
    for want in (f'lenses is {_lo_hi(dist(coded))} mm ({_span(dist(coded))} mm apart)',
                 f'first lens is within {_span(fx(coded))} px. Their RMS errors are {_lo_hi(r["rms_px"] for r in coded)} px',
                 f'distance of {_lo_hi(dist(plain))} mm and a first-lens focal length of {_lo_hi(fx(plain))} px',
                 f'(RMS {two(row["chessboard"]["rms_px"])} and {two(row["dot_big"]["rms_px"])} px)',
                 f'lens distance {_lo_hi(dist(coded))} mm; focal length {_lo_hi(fx(coded))} px on the first lens and {_lo_hi(fx(coded, 1))} px on the second',
                 f'RMS {_lo_hi(r["rms_px"] for r in coded)} px, median {_lo_hi(r["median_px"] for r in coded)} px',
                 f'the eight values span {_span(dist(coded))} mm, more than the {i9_all_b} mm the stereo baseline spans over all 11 boards',
                 "the chessboard gives {} px and {} mm, the circle grid {} px and {} mm, the big-dot circle grid {} px and {} mm".format(
                     *(two(v) for r in plain for v in (r["fx"][0], r["baseline_mm"]))),
                 f'That is {two(min(fx(plain)) - max(fx(coded)))} to {two(max(fx(plain)) - max(fx(coded)))} px above and '
                 f'{two(min(dist(coded)) - max(dist(plain)))} to {two(min(dist(coded)) - min(dist(plain)))} mm below',
                 f'Their RMS errors are {_list(r["rms_px"] for r in plain)} px',
                 f'its RMS error is {two(c15["rms_px"])} px, {two(c15["cam_rms_px"][0])} px on the first lens and {two(c15["cam_rms_px"][1])} px on the second, '
                 f'with a median of {two(c15["median_px"])} px',
                 f'size-coded dots 12×7 reads {two(c12["cam_rms_px"][0])} px on the first lens and {two(c12["cam_rms_px"][1])} px on the second, '
                 f'the circle grid {two(dot["cam_rms_px"][0])} and {two(dot["cam_rms_px"][1])} px',
                 f'The [gyro–accel time offset](/why/tga/) $t_{{ga}}$ is {_lo_hi(tga)} ms over all {len(rows)} boards',
                 f'$t_{{ga}}$ is {_lo_hi(tga)} ms over all {len(rows)} boards, a span of {_span(tga)} ms',
                 "Recording days, 360° camera:** " + ", ".join(f"{n} {'boards ' if i == 0 else ''}on {d}" for i, (d, n) in enumerate(days.items())).replace(
                     ", 3 on 2027-01-02", " and 3 on 2027-01-02"),
                 "Seven rows of the 360° table are later takes: four recorded on 2027-01-01 and three on 2027-01-02.",
                 f'Insta360 X6](/devices/insta360-x6/), {len(rows)} recordings'):
        assert want in flat, want
    assert min(fx(plain)) > max(fx(coded)) and max(dist(plain)) < min(dist(coded))       # why the page says they read off
    new, third = ([r["board"] for r in rows if r["date"] == d] for d in ("2027-01-01", "2027-01-02"))
    assert new == ["aprilgrid", "dot", "dot_big", "coded12x7", "coded15x8"]            # four second takes and one first take (size-coded 15×8)
    assert third == ["chessboard", "hollow15x8", "hollow20x11"] == [r["board"] for r in x6["repeats"]]
    assert max(tga) < 1 < 2 < min(r["t_ga_ms"] for r in x6["repeats"])                 # every row in one accelerometer state, the earlier takes in the other
    pairs = [(row[r["board"]], r) for r in x6["repeats"]]
    for now, old in pairs:                                                             # the table of "The same board twice"
        assert (f'| {now["label"]} | {two(now["baseline_mm"])} and {two(old["baseline_mm"])} | {two(now["fx"][0])} and {two(old["fx"][0])} '
                f'| {two(now["t_ga_ms"])} and {two(old["t_ga_ms"])} |') in flat, now["board"]
    moved = [round(now["baseline_mm"] - old["baseline_mm"], 2) for now, old in pairs]
    assert f'differs by {_lo_hi(map(abs, moved))} mm between the two takes' in flat and [m < 0 for m in moved] == [True, True, False]
    assert f'focal length by {_lo_hi(abs(now["fx"][0] - old["fx"][0]) for now, old in pairs)} px' in flat
    uneven = [r["board"] for r in rows if max(r["cam_rms_px"]) > 1.5 * min(r["cam_rms_px"])]
    assert uneven == ["dot", "coded12x7", "coded15x8"]                                   # "Three 360° rows hold a few large errors"
    assert c15["rms_px"] == max(r["rms_px"] for r in rows) > 5 * c15["median_px"] and max(c15["cam_rms_px"]) <= B.MAX_RMS_PX   # solved by the rule, error in a few points
    # the page's own honesty lines, the neutral notes on the rows recorded again, and words it must not use
    for line in ("Each board is one recording, so the differences between boards include the scatter between takes.",
                 "The coded dot board is not in a release yet.", "We have not found the cause",
                 "a second, small copy of the board was in view (for example a phone that shows the camera's live preview)",
                 "in its first take a second copy of the board was in view. The row is a take with one copy in view, and it still reads off",
                 "**Hollow-coded dots 15×8 and 20×11:** recorded again so that the recordings can be published.",
                 "the seven takes recorded again have no second copy in view",
                 "found only when the whole board is in view", "never reach the image edge of a fisheye lens",
                 "The hollow-coded boards are not shown to be more accurate than the other boards.",
                 "The recordings are not on the Hub."):
        assert line in flat, line
    assert not re.search(r"symmetric|fit filter|IMU time offset \$t_\{ga\}|\b(best|most accurate|winner)\b", flat, re.I)
    assert not re.search(r"\b(eight|nine) boards\b|no valid (result|solve)", flat)
    assert not re.search(r"Hollow-coded dots 15×8 has one wrongly read dot|follows the recording day|2026-12-31 and 5 on", flat)   # claims of the replaced takes
