"""The Cameras and IMUs page's field-of-view list: which lens stands for a device, its words, its band."""
import json

import pytest

from mvis_site import DATA
from mvis_site import export_sensors as X
from mvis_site import fov as F


def _f(h, v, h_ext=False, v_ext=False, reach=50.0):
    return {"h": h, "v": v, "h_ext": h_ext or h is None, "v_ext": v_ext or v is None, "reach": reach}


def test_the_first_camera_stands_for_near_equal_ones_so_the_value_matches_its_page():
    assert F.lens([_f(118.1, 94), _f(118.6, 95)]) == {"value": 118.1, "text": "118°", "detail": "118° × 94°", "camera": "", "past_fit": False}


def test_a_clearly_wider_camera_is_listed_and_named():
    got = F.lens([_f(55.6, 43), _f(79.2, 64)], {"RGB": 0, "IR": 1})
    assert (got["text"], got["camera"]) == ("79°", "IR")
    assert F.lens([_f(131, 110), _f(131, 110), _f(170, 137)])["camera"] == "cam2"


def test_a_portrait_lens_is_listed_by_its_taller_side_and_keeps_its_mark():
    got = F.lens([_f(126.1, 147.4, v_ext=True)])
    assert (got["value"], got["text"], got["detail"]) == (147.4, "~147°", "126° × ~147°")


def test_no_calibrated_value_is_never_printed_as_one():
    got = F.lens([_f(None, None, reach=69.6), _f(None, None, reach=69.2)])
    assert got == {"value": 139.2, "text": "past the fit", "detail": "corners reached 70° from the axis", "camera": "", "past_fit": True}


def test_a_camera_past_the_fit_is_named_beside_a_known_one():
    assert F.lens([_f(None, 84), _f(163.7, 85, h_ext=True)])["camera"] == "cam1; cam0 past the fit"
    one_side = F.lens([_f(None, 209.6, v_ext=True)])   # its own unknown side already shows in detail
    assert (one_side["text"], one_side["detail"], one_side["camera"]) == ("~210°", "past the fit × ~210°", "")


def _site(tmp_path, **fovs):
    d = tmp_path / "site/src/data/sensors"
    d.mkdir(parents=True)
    for slug, f in fovs.items():
        (d / f"{slug}.json").write_text(json.dumps({"rigs": [{"cams": [{"fov": f}]}, {"cams": [{"fov": _f(1, 1)}]}], "card": {"image": f"/{slug}.webp"}}))
    return {"sensors": {s: {"title": s.upper(), "header": {"key_specs": {"fov": {"auto": "fov"}}}} for s in fovs}}


def test_bands_hold_every_device_once_narrowest_first_and_empty_ones_go(tmp_path):
    pub = _site(tmp_path, d=_f(180, 90), c=_f(130, 90), b=_f(129.9, 90), a=_f(None, None, reach=65.0))
    got = json.loads(F.fov_json(pub, tmp_path))
    assert [(b["title"], [r["slug"] for r in b["devices"]]) for b in got["bands"]] == [("100° to 130°", ["b"]), ("130° to 180°", ["c", "a"]), ("180° and over", ["d"])]
    assert got["range"] == "130° to 180°"   # measured values only, first run only
    assert got["bands"][0]["devices"][0]["href"] == "/devices/b/" and got["bands"][0]["devices"][0]["image"] == "/b.webp"


def test_a_device_without_any_field_of_view_data_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="x: no calibrated field of view"):
        F.fov_json(_site(tmp_path, x=_f(None, None, reach=None)), tmp_path)


def test_the_committed_file_is_fresh_and_lists_every_device():
    repo, pub = DATA.parent.parent, X.public_sensors()
    text = (repo / F.FOV_JSON).read_text(encoding="utf-8")
    assert text == F.fov_json(pub, repo), "rerun site/scripts/export_fov.py"
    assert sorted(r["slug"] for b in json.loads(text)["bands"] for r in b["devices"]) == sorted(pub["sensors"])
