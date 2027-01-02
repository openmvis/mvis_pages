import copy

import pytest

import make_fixtures as F
from mvis_site import sensor_header as H
from mvis_site.sensor_parts import parts_for


def _fv(**kw):
    return {"h": 100.0, "v": 80.0, "h_ext": False, "v_ext": False, "reach": 60.0, "turn": 180.0, **kw}


def test_spec_row_is_calibrated_and_keeps_the_maker_value():
    maker = {"v": "120° × 72°", "tag": "maker", "src": "https://example.com"}
    row = H._auto({"auto": "fov", "also": maker}, {"fov": [_fv()]})
    assert row["v"] == "Calibrated 100° × 80°" and row["also"] == maker
    html = H._fov_row("fov", row)
    assert "Calibrated 100° × 80°" in html and "Measured" in html and "120° × 72°" in html and "Maker" in html


def test_spec_row_names_the_cameras_when_they_differ():
    row = H._auto({"auto": "fov", "cams": {"mono": 0, "colour": 1}}, {"fov": [_fv(), _fv(h=None, h_ext=True)]})
    assert row["v"] == "Calibrated mono 100° × 80°, colour past the fit × 80°"


def test_auto_baseline_and_plain_rows(variant):
    assert H._auto({"auto": "baseline"}, variant) == {"v": "62.0 mm", "tag": "measured"}
    one = dict(variant, run=dict(variant["run"], cams=variant["run"]["cams"][:1]))
    assert H._auto({"auto": "baseline"}, one) == {"v": "One camera in this run", "tag": "measured"}
    assert H._auto({"v": "x"}, variant) == {"v": "x"}
    # any row may carry a second value with its own source (the maker's chip under a measured rate)
    assert H._fov_row("imu", {"v": "y", "tag": "measured", "also": {"v": "z", "tag": "maker", "src": "https://m.example"}}) == (
        'y<span class=sd-tag>Measured</span><br>z<a class=sd-tag href="https://m.example">Maker</a>')


def test_tags():
    url = "https://www.example.com/listing"
    assert H._tag({"tag": "listing", "src": url}) == f'<a class=sd-tag href="{url}">Listing</a>'
    assert H._tag({"tag": "supplier"}) == "<span class=sd-tag>Supplier&#x27;s sheet</span>"
    assert H._tag({"tag": "own words"}) == "<span class=sd-tag>own words</span>"


def test_listing_values_group_apart_from_the_sheet():
    p = {"header": {}, "hardware": [["Shutter", "Global", "Listing"], ["Weight", "180 g", "Supplier"]]}
    assert {g["title"]: [r["item"] for r in g["rows"]] for g in H.spec_groups(p)} == {"From the seller's listing": ["Shutter"], "From the supplier's sheet": ["Weight"]}


def test_every_source_tag_has_its_group_title_in_one_order():
    tags = ["Measured", "Catalog", "Dataset", "Listing", "Supplier", "Maker"]
    p = {"header": {}, "hardware": [[t.lower(), "1", t] for t in tags]}
    assert [g["title"] for g in H.spec_groups(p)] == ["Published by the maker", "From the supplier's sheet", "From the seller's listing",
                                                      "From the dataset", "From our catalog", "Measured in these recordings"]


def test_spec_groups_refuse_an_unknown_tag_or_title():
    with pytest.raises(ValueError, match="unknown tag 'Owner'"):
        H.spec_groups({"header": {}, "hardware": [["Maker", "Co", "Owner"]]})
    with pytest.raises(ValueError, match="unknown spec group 'Maker'"):
        H.spec_groups({"header": {"groups": [{"title": "Maker", "rows": []}]}})


def test_hand_written_groups_follow_the_order_and_share_one_measured_group():
    rate, fov = {"item": "IMU rate", "v": "470 Hz"}, {"item": "FoV", "v": "x"}
    p = {"header": {"groups": [{"title": "Not published", "rows": [{"item": "Parts", "v": "y"}]},
                               {"title": "Measured in these recordings", "rows": [rate]}, {"title": "Published by the maker", "rows": []}]},
         "_fov_spec": fov}
    assert H.spec_groups(p) == [{"title": "Published by the maker", "rows": []}, {"title": "Measured in these recordings", "rows": [rate, fov]},
                                {"title": "Not published", "rows": [{"item": "Parts", "v": "y"}]}]


def test_unknown_rows_gather_under_not_published():
    p = {"header": {}, "hardware": [["Weight", "Not published", "Unknown"], ["Mount", "Clip", "Unknown"]], "_fov_spec": {"item": "FoV", "v": "x"}}
    assert H.spec_groups(p) == [{"title": "Measured in these recordings", "rows": [{"item": "FoV", "v": "x"}]},
                                {"title": "Not published", "rows": [{"item": "Open", "v": "Weight, Mount: Clip"}]}]


def test_hand_written_groups_get_the_measured_fov():
    p = {"header": {"groups": [{"title": "From the dataset", "rows": []}]}, "_fov_spec": {"item": "FoV", "v": "x"}}
    assert [g["title"] for g in H.spec_groups(p)] == ["From the dataset", "Measured in these recordings"]
    assert H.spec_groups({"header": {"groups": [{"title": "From the dataset", "rows": []}]}}) == [{"title": "From the dataset", "rows": []}]


def test_specs_html_links_sources_and_folds_the_contact(variant):
    p = F.pub_entry("photo")
    p["header"]["groups"] = [{"title": "From our catalog", "rows": [{"item": "a", "v": "1", "url": "https://x/a"}, {"item": "b", "v": "2", "src": "https://x/b"}, {"item": "c", "v": "3"}]}]
    html = H.specs_html(p, variant)
    assert '<a href="https://x/a">1</a>' in html and '2 (<a href="https://x/b">source</a>)' in html and 'id="sales-contact"' in html and "Checked once." in html
    del p["header"]["contact"], p["header"]["spec_note"]
    assert "<p class=note>" not in H.specs_html(p, variant)


def test_thanks_strip_names_each_person_with_role_and_the_reason():
    t = {"people": [{"name": "A <B>", "role": "Head & founder"}, {"name": "C D", "role": "Lab", "url": "https://example.org/c"}], "note": "They recorded it."}
    html = H.thanks_html(t)
    assert "With thanks" in html and "They recorded it." in html and "A &lt;B&gt;" in html and "Head &amp; founder" in html
    assert html.count("<a ") == 1 and 'href="https://example.org/c"' in html
    assert H.thanks_html(None) == ""


def _header(variant, p):
    p = dict(p, _runs=1, _fov_spec=H.fov_spec(variant))
    return H.header_html("rig", p, p["header"], variant)


def test_header_with_photo_buttons_and_thanks(variant):
    html = _header(variant, F.pub_entry("photo"))
    assert '<img src="/media/sensors/rig/rig.jpg"' in html and "sd-maker" in html and "Maker Co product page" in html and ">Docs</a>" in html
    assert html.endswith("</aside></div>") and "All specs (" in html


def test_try_it_makes_its_button_primary(variant):
    """With try_it, the primary button jumps to the box and is counted; the maker's page becomes a plain button."""
    plain = _header(variant, F.pub_entry("photo"))
    tried = _header(variant, dict(F.pub_entry("photo"), try_it={"folder": "rig"}))
    assert 'class="sd-btn primary"' in plain and "calibrate-it-yourself" not in plain
    assert tried.count('class="sd-btn primary"') == 1
    assert '<a class="sd-btn primary" href="#calibrate-it-yourself" data-goatcounter-click="try-button-rig">Calibrate it yourself</a><a class=sd-btn href=' in tried


def test_header_shows_one_chip_label_per_part_under_the_type_line(variant):
    html = _header(variant, F.pub_entry("photo"))
    chips = html[html.index("<p class=sd-chips>"):html.index("</p>", html.index("<p class=sd-chips>"))]
    assert html.index("class=sd-type") < html.index("class=sd-chips") < html.index("<figure")
    assert chips.count('<span class="cl ') == 2 and chips.index("OmniVision") < chips.index("Bosch")   # cameras, then the IMU
    assert '<a class=cl-src href="https://example.com/d">Maker</a>' in chips and "<span class=cl-src>Teardown</span>" in chips


def test_header_refuses_an_image_that_is_not_a_photo(variant):
    p = F.pub_entry("photo")
    p["header"]["image"] = {"kind": "drawing", "file": "rig.jpg"}
    with pytest.raises(SystemExit, match="header image must be a photo"):
        _header(variant, p)


def test_header_credit_without_link_and_fov_footnote(variant):
    p = F.pub_entry("photo")
    del p["header"]["image"]["url"]
    variant["fov"][0] = {**variant["fov"][0], "h_ext": True}
    html = _header(variant, p)
    assert "<figcaption>Maker Co</figcaption>" in html and H.e(H.FOV_FOOT) in html


def test_header_refuses_missing_rows_unsourced_tags_and_a_long_type(variant):
    p = F.pub_entry("photo")
    del p["header"]["key_specs"]["output"]
    with pytest.raises(SystemExit, match="needs \\['output'\\]"):
        _header(variant, p)
    p = F.pub_entry("photo")
    p["header"]["key_specs"]["fov"]["also"]["src"] = "http://insecure"
    with pytest.raises(SystemExit, match="fov has no listing source"):
        _header(variant, p)
    p = F.pub_entry("photo")
    del p["header"]["key_specs"]["cameras"]["tag"]
    with pytest.raises(SystemExit, match="cameras needs a tag"):
        _header(variant, p)
    p = F.pub_entry("photo")
    p["header"]["type"] = "x" * 91
    with pytest.raises(SystemExit, match="type line is 91"):
        _header(variant, p)


def test_proc_preview_draws_board_and_path(variant):
    svg = H.proc_preview(variant)
    assert svg.startswith('<svg viewBox="0 0 400 220"') and "<polygon" in svg and "nan" not in svg
    variant["process"]["data"] = [t for t in variant["process"]["data"] if t["name"] != "Board Outline"]
    assert '<polygon points=""' in H.proc_preview(variant)


def test_decode_reads_both_number_forms():
    assert list(H._decode([1, 2])) == [1.0, 2.0]
    assert list(H._decode(F.b64f([3.5]))) == [3.5]


def test_header_parts_rewrites_the_page_for_a_datasheet(variant):
    p = F.pub_entry("photo")
    vs = [variant, dict(variant, label="Arm")]
    parts = parts_for("rig", p, {"board": {"rows": 2, "cols": 2, "tag_mm": 30, "spacing": 0.3}}, vs, [], "https://d", "/m", {str(i): ["1" * 6] * 6 for i in range(4)})
    lead = parts["lead"]
    out = H.header_parts("rig", p, vs, copy.deepcopy(parts))
    assert p["_runs"] == 2 and p["_fov_spec"]["item"] == "Calibrated field of view"
    assert {"header", "specifications", "rig", "detail"} <= set(out)
    assert out["glance"].startswith("<div class=vtabs") and "<p class=sd-note>One recording.</p>" in out["glance"]
    assert H.TILE_TERMS + "<p class=sd-note>One recording.</p>" in out["glance"] and "$t_d$ is the camera–IMU time offset" in H.TILE_TERMS
    assert "Gyro–accel time offset $t_{ga}$" in out["detail"] and "(camera–IMU position offsets)" in out["rig"]
    assert "▶︎ Play" in out["process"] and "Explore in 3D" in out["process"]
    assert out["detail"].count("<details class=fold") == 4 and lead == out["lead"]
    one = H.header_parts("rig", F.pub_entry("photo"), vs[:1], parts_for("rig", F.pub_entry("photo"), {"board": {"rows": 2, "cols": 2, "tag_mm": 30, "spacing": 0.3}},
                                                                         vs[:1], [], "https://d", "/m", {str(i): ["1" * 6] * 6 for i in range(4)}))
    assert one["glance"].startswith("<p>")


def test_fold_keys_follow_the_tab():
    from mvis_site.sensor_header import per_tab
    vs = [{"x": 1}, {"x": 2}]
    one = per_tab(vs[:1], lambda v: f'td {v["x"]}')
    two = per_tab(vs, lambda v: f'td {v["x"]}')
    assert one == "td 1"
    assert two == '<span class=v data-v="0">td 1</span><span class=v data-v="1" hidden>td 2</span>'

def test_imu_and_timing_folds_open_on_load():
    from mvis_site.sensor_header import OPEN_FOLDS, fold
    assert OPEN_FOLDS == ("imu", "timing")
    assert fold("imu", "IMU", "k", "b").startswith('<details class=fold id="imu" open>')
    assert fold("timing", "Timing", "k", "b").startswith('<details class=fold id="timing" open>')
    assert fold("lens", "Lens", "k", "b").startswith('<details class=fold id="lens">')


def test_try_box_only_for_pages_with_replayed_configs():
    p = {"title": "Neo", "card": {"name": "Neo"}, "try_it": {"folder": "robobaton-neo", "size": "about 95 MB", "time": "a few minutes",
         "config": "config/cam_imu.yaml", "own": "Set `input.path` to <your> folder."}}
    html = H.try_box(p)
    assert html.startswith("<section class=try>") and 'data-goatcounter-click="try-hub-robobaton-neo"' in html
    assert "community/tree/main/robobaton-neo" in html and '--include &quot;robobaton-neo/*&quot;' in html
    assert "mvis cam-imu -c config/cam_imu.yaml" in html and "huggingface_hub" in html
    assert "You need no account." in html and "hf auth login" not in html and "accept" not in html   # the Hub repos are open
    assert "<code>input.path</code>" in html and "&lt;your&gt;" in html   # ticks become code, the rest stays escaped
    assert H.try_box({"title": "x"}) == ""


def test_try_box_downloads_one_take_and_a_recording_kept_elsewhere():
    """data: only that take plus README.md and config/; fetch: a second download into the folder; no own-device note without own."""
    p = {"title": "T265", "card": {"name": "T265"}, "try_it": {"folder": "intel-t265", "size": "about 1 GB", "time": "a few minutes",
         "config": "config/cam_imu.yaml", "data": "data/a.bag", "extras": "apriltag,ros2", "others": "Take 2 runs with `config/take-2/cam_imu.yaml`.",
         "fetch": {"repo": "calibench-vi/datasets", "label": "Calibench-VI datasets", "files": ["virig/a.bag"]}}}
    html = H.try_box(p)
    assert '--include &quot;intel-t265/config/*&quot;' in html and '--include &quot;intel-t265/data/a.bag&quot;' in html
    assert '&quot;intel-t265/*&quot;' not in html and "pymvis[apriltag,ros2]" in html
    assert "hf download calibench-vi/datasets virig/a.bag" in html and "--local-dir ." in html
    assert 'href="https://huggingface.co/datasets/calibench-vi/datasets"' in html and "<code>config/take-2/cam_imu.yaml</code>" in html
    assert "Have your own" not in html and "<summary>Another camera or IMU module</summary>" in html
    q = dict(p, try_it=dict(p["try_it"], fetch={"repo": "Hilti/x", "label": "Hilti", "include": "camera_calibration/*"}))
    assert "hf download Hilti/x --include &quot;camera_calibration/*&quot;" in H.try_box(q)
    z = H.try_box(dict(p, try_it=dict(p["try_it"], prep="python tools/dedup_imu.py data/a.bag data/b.bag")))
    assert '--include &quot;intel-t265/tools/*&quot;' in z and "python tools/dedup_imu.py data/a.bag data/b.bag\nmvis cam-imu" in z
    assert "tools/*" not in html


def test_site_files_download_only_the_recording_and_curl_the_configs():
    """site_files (a Hub folder of recordings only): the Hub download is the data file alone; the configs come from /try/."""
    c = H.try_commands({"folder": "x", "config": "config/a.yaml", "data": "data/a.bag", "site_files": ["config/a.yaml", "config/b.yaml"]})
    assert '--include "x/data/a.bag"' in c["download"] and "README.md" not in c["download"] and "config/*" not in c["download"]
    assert c["download"].endswith("cd calibench-community/x\ncurl -fsSL --create-dirs -o config/a.yaml https://openmvis.com/try/x/config/a.yaml\n"
                                  "curl -fsSL --create-dirs -o config/b.yaml https://openmvis.com/try/x/config/b.yaml")


def test_every_site_file_is_served():
    import yaml
    from mvis_site import DATA, SITE
    sensors = yaml.safe_load((DATA / "public_sensors.yaml").read_text(encoding="utf-8"))["sensors"]
    want = [(s, x) for s, p in sensors.items() for x in (p.get("try_it") or {}).get("site_files", ())]
    assert want and [w for w in want if not (SITE / "public" / "try" / w[0] / w[1]).is_file()] == []


def test_a_pending_replay_shows_no_box_button_or_section():
    from mvis_site import site_files as S
    p = {"title": "X", "description": "x", "card": {"name": "X"}, "header": {"type": "x"},
         "try_it": {"folder": "x", "size": "TBD", "time": "TBD", "config": "c.yaml", "replay": "pending"}}
    assert H.try_box(p) == "" and H.live_try(p) is None and "calibrate-it-yourself" not in S.mdx("x", p)


def test_every_try_box_passes_the_public_lint():
    """The box is page text, so the export's lint checks it (2026-11-26 and 11-30: "results/" read as an internal path)."""
    import yaml
    from mvis_site import DATA
    from mvis_site.lint import public_problems, strip_urls
    sensors = yaml.safe_load((DATA / "public_sensors.yaml").read_text(encoding="utf-8"))["sensors"]
    boxes = {s: H.try_box(p) for s, p in sensors.items() if H.live_try(p)}
    assert "robobaton-neo" in boxes and len(boxes) > 1
    assert {s: public_problems(strip_urls(h)) for s, h in boxes.items() if public_problems(strip_urls(h))} == {}


def test_try_it_puts_the_box_last():
    """A page with try_it ends with "Calibrate it yourself" and the folder's download tables, after Dataset; pages without try_it keep the fixed sections only."""
    from mvis_site import site_files as S
    p = {"title": "Neo", "description": "x", "header": {"type": "x"}, "try_it": {"folder": "neo"}}
    m = S.mdx("neo", p)
    assert m.rstrip().endswith('## Calibrate it yourself\n\n<SensorPage sensor="neo" part="calibrate-it-yourself" />\n\n'
                               '## Download\n\n<DeviceDownloads folder="neo" />')
    assert "import DeviceDownloads from '../../../components/DeviceDownloads.astro';" in m
    assert m.index("## Limits") < m.index("## Dataset") < m.index("## Calibrate it yourself")
    bare = S.mdx("neo", {k: v for k, v in p.items() if k != "try_it"})
    assert "Calibrate it yourself" not in bare and "DeviceDownloads" not in bare



def test_discussion_blocks_are_escaped_and_optional():
    from mvis_site.sensor_header import discussion_html
    assert discussion_html({}) == ""
    h = discussion_html({"discussion": [{"title": "A <b>", "text": ["one & two"], "table": {"head": ["x"], "rows": [["<1>"]]}, "after": ["end"]}]})
    assert "A &lt;b&gt;" in h and "one &amp; two" in h and "<td>&lt;1&gt;</td>" in h and h.endswith("<p>end</p>")
    assert h.index("one") < h.index("<table") < h.index("end")
    c = discussion_html({"discussion": [{"title": "T", "text": ["Turn on `a: {b: <c>}`."], "after": ["`d`"]}]})
    assert "<p>Turn on <code>a: {b: &lt;c&gt;}</code>.</p>" in c and c.endswith("<p><code>d</code></p>")


def test_a_highlight_is_its_own_section_after_the_demo(variant):
    from mvis_site.sensor_parts import parts_for
    from mvis_site import site_files as S
    plain = F.pub_entry("photo")
    assert H.header_sections(plain) == H.HEADER_PARTS and "highlight" not in S.mdx("rig", plain)
    p = dict(plain, highlight={"title": "Two states", "blocks": [{"text": ["first <b>"]}, {"title": "More", "text": ["then"]}]})
    assert H.header_sections(p)[:3] == [("Demo and values", "glance"), ("Two states", "highlight"), ("Calibration process", "process")]
    m = S.mdx("rig", p)
    assert m.index("## Demo and values") < m.index('## Two states\n\n<SensorPage sensor="rig" part="highlight" />') < m.index("## Calibration process")
    parts = H.header_parts("rig", p, [variant], parts_for("rig", p, {"board": {"rows": 2, "cols": 2, "tag_mm": 30, "spacing": 0.3}}, [variant], [], "https://d", "/m", {str(i): ["1" * 6] * 6 for i in range(4)}))
    assert parts["highlight"] == "<p>first &lt;b&gt;</p><h3 class=rig-h>More</h3><p>then</p>" and "Two states" not in parts["rig"]
    assert "highlight" in S.sensor_json("rig", p, parts, [variant])["parts"]


NEO = {"visits": 49, "since": "2026-11-20", "weekly": [21, 12, 8, 8], "counted_from": "2026-11-13", "counted_to": "2026-12-16"}


def test_the_header_holds_visit_markers_under_the_chips_and_in_the_foot(variant):
    from mvis_site.lint import public_problems
    html = _header(variant, F.pub_entry("photo"))
    assert html.index("class=sd-chips") < html.index(H.VISITS_PILL) < html.index("<figure class=sd-plate")
    assert html.index("<p class=sd-foot>") < html.index(H.VISITS_FOOT_MARK) < html.index("</p>", html.index("<p class=sd-foot>")) + 1
    seen = H.visits_html(NEO)
    assert "<b>49</b> visits since 2026-11-20" in seen and seen.count("<rect") == 4 and "data-pagefind-ignore" in seen
    assert all(f'height="{h}"' in seen for h in ("10", "5.7", "3.8")) and 'aria-label="Visits per week, oldest first: 21, 12, 8, 8"' in seen
    foot = H.visits_foot_html(NEO)
    assert H.e(H.VISITS_FOOT.format("2026-12-16")) + ' <a href="/about/license/#analytics">How we count</a></span>' in foot
    assert H.visits_foot_html(None) == "" and "visitor" not in seen.lower() and public_problems(seen) == [] and public_problems(H.VISITS_FOOT) == []


def test_small_counts_and_zero_show_and_no_entry_shows_nothing(variant):
    assert H.visits_html(None) == ""
    assert "<b>1</b> visit since 2026-11-20" in H.visits_html(dict(NEO, visits=1, weekly=[0, 1, 0, 0]))
    zero = H.visits_html(dict(NEO, visits=0, weekly=[0, 0, 0, 0]))
    assert "No visits counted yet since 2026-11-20" in zero and "<svg" not in zero and "Bars" not in zero


# The pill as it rendered before the last-10-weeks number; under 10 weeks of counts it must not change by a byte.
NEO_PILL = '<p class=sd-seen data-pagefind-ignore title="Outside visits to this page from 2026-11-20 to 2026-12-16. A visit is the first view of the page from one browser in 8 hours; we leave out our own views and known crawlers. Bars: visits per week, newest on the right."><svg viewBox="0 0 16.5 10" width="16.5" height="10" role=img aria-label="Visits per week, oldest first: 21, 12, 8, 8"><rect x="0" y="0" width="3" height="10" rx=".75"/><rect x="4.5" y="4.3" width="3" height="5.7" rx=".75"/><rect x="9" y="6.2" width="3" height="3.8" rx=".75"/><rect x="13.5" y="6.2" width="3" height="3.8" rx=".75"/></svg><span><b>49</b> visits since 2026-11-20</span></p>'


def test_under_ten_weeks_of_counts_the_pill_is_unchanged():
    assert H.visits_html(NEO) == NEO_PILL
    assert H.visits_html(dict(NEO, counted_to="2027-01-21")) == NEO_PILL.replace("2026-12-16", "2027-01-21")   # 69 days


def test_after_ten_weeks_the_pill_adds_the_recent_visits():
    seen = H.visits_html(dict(NEO, counted_to="2027-01-22"))   # 70 days
    assert "<span><b>49</b> / <b>49</b> visits (last 10 weeks / since 2026-11-20)</span>" in seen and seen.count("<rect") == 4
    assert "The last 10 weeks run from 2026-11-13 to 2027-01-22." in seen
    assert 'aria-label="Visits per week, oldest first: 21, 12, 8, 8"' in seen
    late = H.visits_html(dict(NEO, weekly=[3, 0, 9], counted_to="2027-03-01"))
    assert "<b>12</b> / <b>49</b> visits (last 10 weeks / since 2026-11-20)" in late and "from 2026-12-21 to 2027-03-01" in late


def test_after_ten_weeks_a_quiet_page_keeps_its_total_without_bars(variant):
    from mvis_site.lint import public_problems
    quiet = dict(NEO, weekly=[0] * 10, counted_to="2027-03-01")
    seen = H.visits_html(quiet)
    assert "<span><b>0</b> / <b>49</b> visits (last 10 weeks / since 2026-11-20)</span>" in seen and "<svg" not in seen and "Bars" not in seen
    assert "visitor" not in seen.lower() and public_problems(seen) == []


def test_a_zero_week_is_a_stub_on_the_baseline():
    svg = H.visits_bars([3, 5, 0, 4])
    assert svg.count("class=z") == 1 and '<rect class=z x="9" y="9" width="3" height="1" rx=".75"/>' in svg
    assert 'viewBox="0 0 16.5 10" width="16.5"' in svg


CARD = dict(NEO, top=21)


def test_card_line_uses_one_square_root_scale():
    seen = H.visits_card_html(dict(CARD, weekly=[21, 12, 8, 8]))
    assert seen.startswith("<span class=sg-seen data-pagefind-ignore") and "<span class=sg-n><b>49</b> visits</span>" in seen and "since 2026-11-20" in seen
    assert [f'height="{h}"' in seen for h in ("10", "7.8", "6.6")] == [True] * 3   # 1 + 9 * sqrt(w / 21)
    small = H.visits_card_html(dict(CARD, visits=2, since="2026-11-13", weekly=[0, 2, 0, 0, 0]))   # 34 days: "Last 4 weeks" shows
    assert '<rect class=z x="0" y="9" width="3" height="1"' in small and 'height="3.8"' in small and "<b>2</b> visits" in small
    assert "Last 4 weeks: 2." in small and "same scale on every card" in small


def test_card_line_for_zero_new_and_one():
    zero = H.visits_card_html(dict(CARD, visits=0, weekly=[0, 0]))
    assert "No visits counted yet" in zero and zero.count("class=z") == 2 and "mainland China" in zero
    assert "New page" in H.visits_card_html(None) and "<svg" not in H.visits_card_html(None)
    one = H.visits_card_html(dict(CARD, visits=1, since="2026-12-14", weekly=[1]))
    assert "<b>1</b> visit</span>" in one and "Last 4 weeks" not in one
