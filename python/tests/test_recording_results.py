"""The Results column's data (datasets cleanup stage 3b): the pure parts of python/mvis_site/recording_results.py,
and the written site/src/data/recording_results.json against the download lists."""
import json

from mvis_site import SITE, recording_results as rr

LISTS = {n: json.loads((SITE / f"public/downloads/{n}.json").read_text())["files"] for n in ("datasets", "community")}
MAP = json.loads((SITE / "src/data/recording_results.json").read_text())


def test_fill_and_stem():
    assert rr.fill("looper_{1:int}", ("03",)) == "looper_3"
    assert rr.fill("4imus_4cams_{1:02}", ("7",)) == "4imus_4cams_07"
    assert rr.fill("T6c {2}", ("01", "t265")) == "T6c t265"
    assert rr.stem("runs/x/configs/cam_imu_bag01.yaml") == "bag01" and rr.stem("c/cam_camcalib_r1.yaml") == "camcalib_r1"


def test_a_config_names_its_recording():
    text = "input:\n  cams:\n    - source_path: <datasets>/tum_mic/mic_calib/MIC01_camcalib1/mav0/cam0\n  path: out/x.yaml\n"
    assert rr.match_recording(text, {"MIC01", "MIC10"}) == "MIC01"
    assert rr.match_recording("  path: ../../5imus_4cams_01.bag\n", {"5imus_4cams_01", "5imus_4cams_02"}) == "5imus_4cams_01"
    assert rr.match_recording("  path: elsewhere.bag\n", {"a"}) is None


def test_a_working_copy_name_finds_the_hosted_recording():
    names = {"community/zed2/data": {"myCalibrate"}, "community/gi-ego1gs/data": {"gi_ego1gs_02"}}
    assert rr.device_recording("data/myCalibrate_lite_imudedup.bag", "zed2", names, {}) == ("myCalibrate", "lite")
    assert rr.device_recording("data/full/gi_ego1gs_02_png.bag", "gi-ego1gs", names, {"gi_ego1gs_02_png": "gi_ego1gs_02"}) == ("gi_ego1gs_02", "full")


def test_labels_only_where_a_recording_has_several_results():
    one = [{"group": "run", "name": "bag01"}]
    rr.labels(one)
    assert one[0]["label"] == ""
    mic = [{"group": "run", "name": "imucalib_r1"}, {"group": "run", "name": "imucalib_r1_kalibr"}, {"group": "device", "name": "main"}]
    rr.labels(mic)
    assert [e["label"] for e in mic] == ["default IMU model", "Kalibr IMU model", "device run"]
    forms = [{"group": "device", "name": "take-1", "form": "full"}, {"group": "device", "name": "lite/take-1", "form": "lite"}]
    rr.labels(forms)
    assert [e["label"] for e in forms] == ["full", "lite"]


def test_the_version_is_read_from_a_report():
    assert rr.version_of_report('<footer>OpenMVIS v0.4.4 </footer>') == "0.4.4"
    assert rr.version_of_report("<p>no version</p>") == ""


def test_the_written_map_follows_the_download_lists():
    community = {f["path"] for f in LISTS["community"]}
    for key, s in MAP.items():
        repo, _, set_ = key.partition("/")
        names = {f["recording"] for f in LISTS[repo] if f["set"] == set_}
        for rec, entries in s["rows"].items():
            assert rec in names, (key, rec)
            for e in entries:
                assert e["result"] or s["page"], (key, rec)
                for link in (e["result"], e["config"]):
                    if "/calibench-vi/community/" in link:
                        path = link.split("/main/", 1)[1]
                        assert path in community or any(p.startswith(path + "/") for p in community), link
