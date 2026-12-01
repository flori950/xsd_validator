"""Small web interface: generate a schema from XML, validate XML against XSD."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from lxml import etree
from pydantic import BaseModel

from . import __version__
from .generator import generate_xsd
from .validator import SchemaError, validate

MAX_BYTES = 5 * 1024 * 1024
STATIC = Path(__file__).parent / "static"

app = FastAPI(
    title="XSD Creator and Validator",
    version=__version__,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


class GenerateResult(BaseModel):
    xsd: str


class Issue(BaseModel):
    line: int
    column: int
    message: str


class ValidateResult(BaseModel):
    valid: bool
    issues: list[Issue]


async def _read(upload: UploadFile | None, text: str | None, label: str) -> bytes:
    if upload is not None and upload.filename:
        data = await upload.read(MAX_BYTES + 1)
    elif text:
        data = text.encode()
    else:
        raise HTTPException(422, f"{label} is missing")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"{label} is larger than 5 MB")
    return data


@app.post("/api/generate")
async def generate(
    xml_file: Annotated[UploadFile | None, File()] = None,
    xml_text: Annotated[str | None, Form()] = None,
    strict: Annotated[bool, Form()] = False,
) -> GenerateResult:
    xml = await _read(xml_file, xml_text, "XML")
    try:
        return GenerateResult(xsd=generate_xsd(xml, strict=strict))
    except etree.XMLSyntaxError as exc:
        raise HTTPException(
            422, f"XML is not well-formed: {exc.msg} (line {exc.position[0]})"
        ) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/validate")
async def check(
    xml_file: Annotated[UploadFile | None, File()] = None,
    xml_text: Annotated[str | None, Form()] = None,
    xsd_file: Annotated[UploadFile | None, File()] = None,
    xsd_text: Annotated[str | None, Form()] = None,
) -> ValidateResult:
    xml = await _read(xml_file, xml_text, "XML")
    xsd = await _read(xsd_file, xsd_text, "XSD")
    try:
        report = validate(xml, xsd)
    except SchemaError as exc:
        raise HTTPException(422, f"The XSD is not a valid schema: {exc}") from exc
    return ValidateResult(
        valid=report.valid,
        issues=[Issue(line=i.line, column=i.column, message=i.message) for i in report.issues],
    )


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")
