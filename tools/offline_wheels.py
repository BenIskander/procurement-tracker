"""Repackage the pinned Windows x64 CPython 3.12 dependencies as an offline wheelhouse."""
import argparse
import base64
import csv
import hashlib
import io
import json
import re
import struct
import subprocess
import sys
import sysconfig
import tempfile
from email.parser import Parser
from importlib.metadata import distribution
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "releases" / "procurement-tracker-win64-py312-wheels.zip"
INSTALL_METADATA = {"INSTALLER", "REQUESTED", "direct_url.json", "RECORD"}
WRAPPERS = {"../../Scripts/pypdfium2.exe", "../../Scripts/normalizer.exe"}


def put(archive, name, data, compression=ZIP_DEFLATED):
    info = ZipInfo(name, date_time=(2026, 12, 17, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=compression)


def digest(data):
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")


def requirements():
    pins = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([A-Za-z0-9_-]+)==([.\w]+)", line.strip())
        if not match:
            raise ValueError(f"Expected an exact pin in requirements.txt: {line}")
        pins[match[1]] = match[2]
    return pins


def recorded_bytes(record):
    """Only emit bytes whose digest matches the distribution's installed RECORD."""
    raw = record.locate().read_bytes()
    if not record.hash or record.hash.mode != "sha256" or record.size is None:
        raise ValueError("Expected a recorded size and SHA-256: " + str(record))
    if len(raw) == record.size and digest(raw) == record.hash.value:
        return raw
    # Some Windows runtimes append an Authenticode certificate to imported
    # libraries after installation. Recover the original wheel member in memory
    # only if this specific layout and the complete original digest agree.
    if raw.startswith(b"MZ") and record.suffix.lower() in (".dll", ".pyd"):
        signature = struct.unpack_from("<I", raw, 60)[0]
        optional = signature + 24
        if raw[signature:signature + 4] == b"PE\0\0" and struct.unpack_from("<H", raw, optional)[0] == 0x20b:
            security_entry = optional + 112 + 4 * 8
            cert_offset, cert_size = struct.unpack_from("<II", raw, security_entry)
            if cert_offset == record.size and cert_size and cert_offset + cert_size == len(raw):
                candidate = bytearray(raw[:cert_offset])
                candidate[security_entry:security_entry + 8] = bytes(8)
                candidate[optional + 64:optional + 68] = bytes(4)
                if digest(candidate) == record.hash.value:
                    return bytes(candidate)
    raise ValueError("Cannot verify file against its distribution RECORD: " + str(record))


def wheel(name, version):
    dist = distribution(name)
    if dist.version != version:
        raise ValueError(f"Expected {name} {version}, found {dist.version}.")
    normalized = re.sub(r"[-_.]+", "_", name).lower()
    info_dir = f"{normalized}-{version}.dist-info"
    tags = Parser().parsestr(dist.read_text("WHEEL")).get_all("Tag")
    components = [tag.split("-") for tag in tags]
    platforms = {parts[2] for parts in components}
    abis = {parts[1] for parts in components}
    if len(platforms) != 1 or len(abis) != 1 or not platforms <= {"win_amd64", "any"}:
        raise ValueError(f"Unsupported installed tags for {name}: {tags}")
    tag = ".".join(parts[0] for parts in components) + "-" + abis.pop() + "-" + platforms.pop()
    filename = f"{normalized}-{version}-{tag}.whl"
    content = {}
    for record in dist.files or ():
        path = record.as_posix()
        member = PurePosixPath(path)
        if path in WRAPPERS or "__pycache__" in member.parts or member.suffix in (".pyc", ".pyo"):
            continue
        if member.parent.as_posix() == info_dir and member.name in INSTALL_METADATA:
            continue
        if (member.is_absolute() or ".." in member.parts or ":" in path or "\\" in path
                or member.suffix.lower() in (".exe", ".pth", ".pdb")):
            raise ValueError("Unexpected installed file: " + path)
        data = recorded_bytes(record)
        if path == f"{info_dir}/WHEEL":
            data = re.sub(rb"(?m)^Generator: [^\r\n]*", b"Generator: Procurement Tracker offline_wheels", data)
        content[path] = data
    for required in ("METADATA", "WHEEL"):
        if f"{info_dir}/{required}" not in content:
            raise ValueError(f"Missing {required} for {name}")
    if not any(("license" in p.lower() or "licence" in p.lower()) for p in content):
        raise ValueError(f"No license text found for {name}")
    rows = io.StringIO(newline="")
    writer = csv.writer(rows, lineterminator="\n")
    for path, data in sorted(content.items()):
        writer.writerow((path, "sha256=" + digest(data), len(data)))
    records = f"{info_dir}/RECORD"
    writer.writerow((records, "", ""))
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for path, data in sorted(content.items()):
            put(archive, path, data)
        put(archive, records, rows.getvalue().encode())
    return filename, output.getvalue()


def build():
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Build with the pinned dependencies installed in 64-bit CPython 3.12 on Windows.")
    lock = []
    manifest = []
    KIT.parent.mkdir(exist_ok=True)
    with io.BytesIO() as package:
        with ZipFile(package, "w") as archive:
            for name, version in sorted(requirements().items()):
                filename, data = wheel(name, version)
                checksum = hashlib.sha256(data).hexdigest()
                lock.append(f"{name}=={version} --hash=sha256:{checksum}")
                manifest.append(f"{checksum}  wheels/{filename}")
                put(archive, "wheels/" + filename, data, ZIP_STORED)
                print(filename)
            put(archive, "requirements-win64-py312.txt", ("\n".join(lock) + "\n").encode())
            put(archive, "WHEEL-SHA256SUMS.txt", ("\n".join(manifest) + "\n").encode())
            for rel in ("docs/WINDOWS-OFFLINE.md", "THIRD-PARTY.md", "LICENSE"):
                put(archive, Path(rel).name, (ROOT / rel).read_bytes())
            for path in sorted((ROOT / "licenses").rglob("*")):
                if path.is_file():
                    put(archive, path.relative_to(ROOT).as_posix(), path.read_bytes())
        data = package.getvalue()
    pending = KIT.with_suffix(".tmp")
    pending.write_bytes(data)
    pending.replace(KIT)
    print(f"{KIT.name} · {len(data):,} bytes · SHA-256 {hashlib.sha256(data).hexdigest()}")


def smoke(root):
    from importlib import import_module
    from openpyxl import load_workbook
    from pypdf import PdfReader
    import pypdfium2
    from PIL import Image

    for lib in ("pypdf", "openpyxl", "reportlab", "pypdfium2", "PIL", "charset_normalizer", "et_xmlfile"):
        path = Path(import_module(lib).__file__).resolve()
        if not path.is_relative_to(Path(sys.prefix)):
            raise RuntimeError(f"{lib} resolved outside the test virtual environment.")
    for release in ("0.1.0", "0.2.0"):
        folder = f"procurement-tracker-{release}"
        with ZipFile(KIT.parent / (folder + ".zip")) as archive:
            archive.extractall(root)
        command = [sys.executable, "-E", "-s", "-B", str(ROOT/"tools/test_server.py"), "app.py", "--port", "0",
                   "--data-dir", str(root / f"data-{release}"), "--no-browser"]
        proc = subprocess.Popen(command, cwd=root / folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            match = re.search(r"http://127.0.0.1:[0-9]+", proc.stdout.readline())
            if not match:
                raise RuntimeError("Application did not start.")
            def get(route):
                with urlopen(match.group() + route, timeout=10) as response:
                    return response.read()
            state = json.loads(get("/api/state"))
            assert release == state["release"]
            project = state["project"]
            assert project["name"] == "Alder Creek Fieldhouse"
            ahu = next(i for i in project["items"] if i["identifier"] == "AHU-01")
            assert ahu["schedule"]["latestSubmission"] == "2026-05-18"
            book = load_workbook(io.BytesIO(get("/api/export?type=xlsx")), read_only=True)
            rows = list(book.worksheets[0].values)
            book.close()
            assert any("AHU-01" in r for r in rows)
            pages = PdfReader(io.BytesIO(get("/api/export?type=meeting"))).pages
            assert any("AHU-01" in page.extract_text() for page in pages)
            print(f"{release}: {len(project['items'])} items, {len(rows)} spreadsheet rows, {len(pages)} meeting pages")
            if release == "0.2.0":
                pdf_bytes = get("/api/export?type=review&item=" + ahu["id"])
                review_pages = PdfReader(io.BytesIO(pdf_bytes)).pages
                assert any("voltage" in page.extract_text().lower() for page in review_pages)
                with pypdfium2.PdfDocument(pdf_bytes) as pdf:
                    page = pdf[0]
                    bitmap = page.render(scale=.5)
                    raster = bitmap.to_pil()
                    png = io.BytesIO()
                    raster.save(png, format="PNG")
                    assert Image.open(io.BytesIO(png.getvalue())).size == raster.size
                    print(f"{len(pdf)} review pages, rendered {raster.size} pixels")
        finally:
            proc.stdin.close()
            proc.wait(timeout=8)
            proc.stdout.close()


def verify():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        with ZipFile(KIT) as archive:
            archive.extractall(root / "kit")
        subprocess.run([sys.executable, "-m", "venv", str(root / "env")], check=True)
        python = str(root / "env" / "Scripts" / "python.exe")
        pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
        subprocess.run(pip + ["install", "--no-cache-dir", "--no-index", "--only-binary=:all:", "--require-hashes",
                              "--find-links", str(root / "kit" / "wheels"), "-r",
                              str(root / "kit" / "requirements-win64-py312.txt")], check=True)
        subprocess.run(pip + ["check"], check=True)
        subprocess.run([python, "-I", "-B", str(Path(__file__).resolve()), "--smoke", str(root)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="test the kit and source archives in a fresh venv")
    parser.add_argument("--smoke", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.smoke:
        smoke(args.smoke)
    elif args.verify:
        verify()
    else:
        build()
