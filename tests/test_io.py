import csv
import json
import subprocess
import sys
import threading
from http.client import HTTPConnection
from xml.etree.ElementTree import fromstring

import pytest

from raskroy.cli import main
from raskroy.model import MAX_BYTES, Invalid, job_from, read
from raskroy.presentation import respond
from raskroy.server import examples, make_server, preview


@pytest.mark.parametrize(
    "raw",
    [
        "null",
        "{",
        b"\xff",
        "[]",
        '{"format":"raskroy/2","job":0,"sheets":[]}',
        '{"title":"а","title":"б"}',
        "[" * 1800,
        " " * (MAX_BYTES + 1),
    ],
)
def test_bad_input(raw):
    with pytest.raises(Invalid):
        read(raw)
    assert json.loads(respond(raw))["error"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "   "),
        ("width", True),
        ("width", 0),
        ("height", 10.5),
        ("trim", 251),
        ("kerf", -1),
        ("parts", []),
        ("parts", [{}] * 31),
        ("other", "x"),
        ("title", "\u202eABC"),
        ("title", "bad\ud800"),
    ],
)
def test_invalid_job(field, value):
    with pytest.raises(Invalid):
        job_from({**examples()[0], field: value})


def test_invalid_dimensions_and_flags():
    obj = examples()[0]
    obj["width"] = 20
    with pytest.raises(Invalid, match="краёв"):
        job_from(obj)
    obj = examples()[0]
    p = obj["parts"][0]
    p["rotate"] = 1
    with pytest.raises(Invalid, match="true"):
        job_from(obj)
    p.update(width=350, height=1800, rotate=False)
    with pytest.raises(Invalid, match="Разрешите поворот"):
        job_from(obj)
    p.update(qty=119, rotate=True)
    with pytest.raises(Invalid, match="120"):
        job_from(obj)


def test_reject_foreign_axis():
    plan = json.loads(preview())["plan"]
    plan["sheets"][0]["cuts"][0]["axis"] = "length"
    with pytest.raises(Invalid, match="ось"):
        read(json.dumps(plan))


def test_job_and_saved_plan_have_identical_geometry():
    response = json.loads(preview())
    assert json.loads(respond(json.dumps(response["plan"]))) == response
    data = response["summary"]
    assert data["used"] == 2716664 and data["distance"] == 13156
    assert sum(data[k] for k in ("used", "trim", "sawdust", "spare")) == data["area"]


@pytest.mark.parametrize("item", examples())
def test_every_sheet_is_valid_xml_and_matches_geometry(item):
    response = json.loads(respond(json.dumps(item)))
    for page in response["pages"]:
        root = fromstring(page["drawing"])
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert len(root.findall(".//*[@data-part]")) == len(page["pieces"])
        assert len(root.findall(".//*[@data-step]")) == len(page["steps"])
        assert len(root.findall(".//*[@data-offcut]")) == len(page["unused"])
        assert len({r["id"] for r in page["unused"]}) == len(page["unused"])


def test_comparison_offers_the_exact_same_job_and_replays_both_plans():
    answer = json.loads(respond(json.dumps(examples()[3])))
    fast = json.loads(respond(json.dumps(answer["baseline"])))
    assert fast["plan"]["job"] == answer["plan"]["job"]
    assert fast["summary"]["sheets"] == 2 and fast["summary"]["proof"] == "imported"
    assert answer["summary"]["sheets"] == 1 and answer["summary"]["proof"] == "exact"
    assert "baseline" not in answer["plan"]


def test_svg_treats_names_as_text():
    item = examples()[0]
    item["title"] = 'Дом "А" & Б'
    item["parts"][0]["name"] = '<test> & "автор"'
    data = json.loads(respond(json.dumps(item)))
    svg = data["pages"][0]["drawing"]
    root = fromstring(svg)
    assert root.attrib["aria-label"].startswith(item["title"])
    assert "<test>" not in svg and "&lt;test&gt;" in svg
    assert len(root.findall(".//*[@data-part]")) == 10
    assert len(root.findall(".//*[@data-step]")) == 15


def test_cli_cycle_and_no_overwrite(tmp_path, capsys):
    source, output, svg, csvfile = (
        str(tmp_path / name) for name in ["job.json", "plan.json", "лист.svg", "cuts.csv"]
    )
    assert main(["example", "-o", source]) == 0
    assert main(["plan", source, "-o", output]) == 0
    assert main(["check", output, "--job", source]) == 0
    assert json.loads(capsys.readouterr().out)["valid"]
    assert main(["plan", output, "-o", svg]) == 0
    assert fromstring((tmp_path / "лист.svg").read_text("utf-8")).tag.endswith("svg")
    assert main(["plan", output, "-o", csvfile]) == 0
    rows = list(csv.DictReader((tmp_path / "cuts.csv").read_text("utf8").splitlines()))
    assert len(rows) == 15 and sum(int(row["length_mm"]) for row in rows) == 13156
    original = (tmp_path / "plan.json").read_bytes()
    assert main(["example", "-o", output]) == 1
    assert (tmp_path / "plan.json").read_bytes() == original
    assert main(["plan", output, "--sheet", "2", "-o", svg]) == 1
    assert main(["plan", output, "-o", "unknown.ext"]) == 1
    assert main(["check", source]) == 1
    assert main(["check", output, "--job", output]) == 1


def test_redirected_cli_is_utf8_even_with_a_non_utf8_console(monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    cmd = [sys.executable, "-m", "raskroy", "example", "--number", "4"]
    assert json.loads(subprocess.check_output(cmd, timeout=15)) == examples()[3]


def test_stats_keep_stdout_reusable_and_explain_the_extra_search(tmp_path, capsys):
    source = str(tmp_path / "six.json")
    assert main(["example", "--number", "4", "-o", source]) == 0
    assert main(["plan", source, "--stats"]) == 0
    streams = capsys.readouterr()
    stats = json.loads(streams.err)
    assert stats["proof"] == "exact" and stats["greedy_sheets"] == 2
    assert len(json.loads(streams.out)["sheets"]) == stats["sheets"] == 1


def test_loopback_and_python_web_response_match():
    with make_server() as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(method, path, body=None, **headers):
            con = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                con.request(method, path, body, headers)
                response = con.getresponse()
                return response.status, response.read()
            finally:
                con.close()

        try:
            assert request("GET", "/preview.json") == (200, preview())
            assert request("HEAD", "/examples.json") == (200, b"")
            assert request("GET", "/nothing")[0] == 404
            assert request("GET", "/", Host="example.org")[0] == 403
            assert request("POST", "/plan", b"{}")[0] == 403
            headers = {
                "Origin": f"http://127.0.0.1:{server.server_port}",
                "Content-Type": "application/json",
            }
            assert request("POST", "/plan", json.dumps(examples()[0]), **headers) == (
                200,
                preview(),
            )
            assert request("POST", "/plan", b" " * (MAX_BYTES + 1), **headers)[0] == 413
            assert request("POST", "/x", b"", **headers)[0] == 404
            headers["Content-Type"] = "text/plain"
            assert request("POST", "/plan", b"{}", **headers)[0] == 415
        finally:
            server.shutdown()
            thread.join(5)
