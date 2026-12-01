"""Command line interface: `xsd-tool create | validate | download | serve`."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from lxml import etree

from . import __version__
from .downloader import download_all, read_sources
from .generator import generate_xsd
from .validator import SchemaError, validate


def _xml_files(target: Path) -> list[Path]:
    if target.is_dir():
        return sorted(target.glob("*.xml"))
    if target.is_file():
        return [target]
    raise SystemExit(f"not found: {target}")


def _schema_path(xml: Path, schema_dir: Path) -> Path:
    return schema_dir / f"{xml.stem}.xsd"


def cmd_create(args: argparse.Namespace) -> int:
    files = _xml_files(args.target)
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    if args.combine:
        out = args.out / f"{args.combine}.xsd"
        out.write_text(generate_xsd(*(f.read_bytes() for f in files), strict=args.strict))
        print(f"created {out} from {len(files)} files")
        return 0
    for xml in files:
        try:
            xsd = generate_xsd(xml.read_bytes(), strict=args.strict)
        except (etree.XMLSyntaxError, ValueError) as exc:
            print(f"✗ {xml}: {exc}", file=sys.stderr)
            failed += 1
            continue
        out = _schema_path(xml, args.out)
        out.write_text(xsd)
        print(f"✓ {xml} → {out}")
    return 1 if failed else 0


def cmd_validate(args: argparse.Namespace) -> int:
    files = _xml_files(args.target)
    invalid = 0
    for xml in files:
        schema = args.schema or _schema_path(xml, args.schema_dir)
        if not schema.is_file():
            print(f"? {xml}: no schema at {schema}", file=sys.stderr)
            invalid += 1
            continue
        try:
            report = validate(xml.read_bytes(), schema.read_bytes())
        except SchemaError as exc:
            print(f"✗ {schema}: not a valid schema: {exc}", file=sys.stderr)
            return 2
        if report.valid:
            print(f"✓ {xml}")
        else:
            invalid += 1
            print(f"✗ {xml}")
            for issue in report.issues[: args.max_issues]:
                print(f"    line {issue.line}:{issue.column}  {issue.message}")
            if len(report.issues) > args.max_issues:
                print(f"    … {len(report.issues) - args.max_issues} more")
    return 1 if invalid else 0


def cmd_download(args: argparse.Namespace) -> int:
    results = asyncio.run(
        download_all(read_sources(args.csv), args.out, concurrency=args.concurrency)
    )
    for r in results:
        if r.error:
            print(f"✗ {r.name}: {r.error}", file=sys.stderr)
        else:
            print(f"✓ {r.name} → {r.path} ({r.seconds:.1f}s)")
    return 1 if any(r.error for r in results) else 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("xsd_tool.web:app", host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xsd-tool", description="Generate XSD schemas from XML and validate XML against them."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="generate XSD from an XML file or every XML in a folder")
    create.add_argument("target", type=Path)
    create.add_argument("-o", "--out", type=Path, default=Path("xsd_files"), help="output folder")
    create.add_argument(
        "-s", "--strict", action="store_true", help="infer integer, date, boolean …"
    )
    create.add_argument(
        "--combine", metavar="NAME", help="one schema NAME.xsd that accepts all input files"
    )
    create.set_defaults(func=cmd_create)

    check = sub.add_parser("validate", help="validate XML against its schema")
    check.add_argument("target", type=Path)
    check.add_argument("--schema", type=Path, help="one XSD for all files")
    check.add_argument(
        "--schema-dir", type=Path, default=Path("xsd_files"), help="folder with <name>.xsd"
    )
    check.add_argument("--max-issues", type=int, default=20)
    check.set_defaults(func=cmd_validate)

    download = sub.add_parser("download", help="download XML files listed in a CSV (name,url)")
    download.add_argument("csv", type=Path)
    download.add_argument("-o", "--out", type=Path, default=Path("xml_files"))
    download.add_argument("-c", "--concurrency", type=int, default=4)
    download.set_defaults(func=cmd_download)

    serve = sub.add_parser("serve", help="start the web interface")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8010)
    serve.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
