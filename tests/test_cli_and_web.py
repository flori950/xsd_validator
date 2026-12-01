from pathlib import Path

import respx
from fastapi.testclient import TestClient

from xsd_tool.cli import main
from xsd_tool.downloader import read_sources, safe_name
from xsd_tool.web import app

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_create_and_validate(tmp_path, capsys):
    xml_dir = tmp_path / "xml"
    xml_dir.mkdir()
    (xml_dir / "catalog.xml").write_bytes((FIXTURES / "catalog.xml").read_bytes())
    out = tmp_path / "xsd"
    assert main(["create", str(xml_dir), "-o", str(out), "--strict"]) == 0
    assert (out / "catalog.xsd").is_file()
    assert main(["validate", str(xml_dir), "--schema-dir", str(out)]) == 0
    (xml_dir / "catalog.xml").write_text('<catalog xmlns="urn:example:catalog"><nope/></catalog>')
    assert main(["validate", str(xml_dir), "--schema-dir", str(out)]) == 1
    assert "line" in capsys.readouterr().out


def test_safe_names_cannot_escape_the_folder():
    assert safe_name("../../etc/passwd") == "etc_passwd"
    assert safe_name("  ") == "feed"
    assert safe_name("ECB rates 2026") == "ECB_rates_2026"


@respx.mock
def test_cli_download(tmp_path):
    csv = tmp_path / "urls.csv"
    csv.write_text(
        "name,url\nrates,https://example.com/rates.xml\nbad,https://example.com/404\nskip,ftp://x\n"
    )
    assert [n for n, _ in read_sources(csv)] == ["rates", "bad"]
    respx.get("https://example.com/rates.xml").respond(200, content=b"<rates/>")
    respx.get("https://example.com/404").respond(404)
    out = tmp_path / "xml"
    assert main(["download", str(csv), "-o", str(out)]) == 1
    assert (out / "rates.xml").read_bytes() == b"<rates/>"
    assert not (out / "bad.xml").exists()


def test_web_generate_and_validate():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    xml = (FIXTURES / "catalog.xml").read_text()
    generated = client.post("/api/generate", data={"xml_text": xml, "strict": "true"})
    assert generated.status_code == 200
    xsd = generated.json()["xsd"]
    ok = client.post("/api/validate", data={"xml_text": xml, "xsd_text": xsd}).json()
    assert ok == {"valid": True, "issues": []}
    bad = client.post("/api/validate", data={"xml_text": "<x/>", "xsd_text": xsd}).json()
    assert bad["valid"] is False and bad["issues"]


def test_web_errors():
    client = TestClient(app)
    assert client.post("/api/generate", data={}).status_code == 422
    broken = client.post("/api/generate", data={"xml_text": "<a><b></a>"})
    assert broken.status_code == 422 and "line" in broken.json()["detail"]
    schema_error = client.post("/api/validate", data={"xml_text": "<a/>", "xsd_text": "<nope/>"})
    assert schema_error.status_code == 422
    files = client.post(
        "/api/generate", files={"xml_file": ("a.xml", b"<a><b>1</b></a>", "application/xml")}
    )
    assert files.status_code == 200
