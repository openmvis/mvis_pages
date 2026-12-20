"""Credit for the collaborating makers (those who recorded their devices and shared the recordings): one list,
site/src/data/partners.ts, drives the Acknowledgements cards and the Datasets maker table. The device pages and the
results pages carry a supplied_by line of their own; these tests fail when one disagrees with the list."""
import re
from pathlib import Path

import yaml

from mvis_site import SITE
from mvis_site.sensor_header import partner_id, supplied_html

DATA = Path(__file__).resolve().parents[1] / "data"
TS = (SITE / "src/data/partners.ts").read_text(encoding="utf-8")
# name, site and the /devices/ pages of each partner entry
ENTRIES = re.findall(r"name: '([^']+)'.*?site: '([^']+)'.*?devices: \[(.*?)\]", TS, re.S)
PARTNERS = {n: (site, set(re.findall(r"href: '/devices/([a-z0-9-]+)/'", devs))) for n, site, devs in ENTRIES}
SENSORS = yaml.safe_load((DATA / "public_sensors.yaml").read_text(encoding="utf-8"))
SENSORS = SENSORS.get("sensors", SENSORS)
PAGES = yaml.safe_load((DATA / "public_results.yaml").read_text(encoding="utf-8"))
PAGES = next(v for v in (PAGES.values() if isinstance(PAGES, dict) else [PAGES]) if isinstance(v, list))


def test_partners_parsed():
    assert len(PARTNERS) == TS.count("name: '") and len(PARTNERS) >= 9


def test_every_partner_device_page_credits_its_maker():
    for name, (site, devices) in PARTNERS.items():
        for slug in devices:
            s = SENSORS[slug].get("supplied_by")
            assert s, f"{slug}: no supplied_by for {name}"
            assert (s["name"], s["site"]) == (name, site), slug


def test_supplied_by_only_for_partners():
    for slug, v in SENSORS.items():
        if v.get("supplied_by"):
            assert slug in PARTNERS[v["supplied_by"]["name"]][1], f"{slug}: not a device of {v['supplied_by']['name']}"
    for p in PAGES:
        if p.get("supplied_by"):
            assert not p.get("ours"), p["slug"]
            assert (p["supplied_by"]["name"], p["supplied_by"]["site"]) in {(n, s) for n, (s, _) in PARTNERS.items()}, p["slug"]


def test_generated_device_headers_carry_the_strip():
    for slug, v in SENSORS.items():
        header = (SITE / f"src/data/sensors/{slug}.json").read_text(encoding="utf-8")
        has = "sd-supplied" in header
        assert has == bool(v.get("supplied_by")), f"{slug}: re-export the device page"


def test_anchor_matches_the_site_rule():
    assert partner_id("Looper Robotics") == "partner-looper-robotics"
    assert partner_id("SENSING TECH") == "partner-sensing-tech"
    assert "partner-alg-tech" in supplied_html({"name": "ALG Tech", "site": "https://x/", "what": "it"})


def test_every_third_party_results_page_credits_its_source():
    for p in PAGES:
        if not p.get("ours"):
            assert p.get("source") or p.get("supplied_by"), f"{p['slug']}: add source (original authors) or supplied_by (maker)"


def test_every_original_data_page_has_a_cite_box():
    """A results page with a source (original authors) and its example and device pages are in CITE (citations.ts)."""
    ts = (SITE / "src/data/citations.ts").read_text(encoding="utf-8")
    cite = {k: v for k, v in re.findall(r"'?([a-z0-9-]+)'?: (MONADO|\[[^\]]*\])", ts.split("export const CITE")[1])}
    bibs = set(re.findall(r"^  (\w+): \{", ts, re.M))
    for p in PAGES:
        if p.get("source"):
            assert p["slug"] in cite, f"{p['slug']}: add it to CITE in site/src/data/citations.ts"
            for link in (p.get("links", {}).get(k, "") for k in ("example", "sensor")):
                if link.startswith(("/benchmark/examples/", "/devices/")):
                    assert link.strip("/").split("/")[-1] in cite, f"{link}: add the page to CITE"
    for keys in cite.values():
        if keys != "MONADO":
            assert set(re.findall(r"'(\w+)'", keys)) <= bibs and "openmvis" in keys
