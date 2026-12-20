"""Build runnable source archives, example exports and a SHA-256 manifest."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker import planning, reports, review


def make_examples():
    for version in (1,2):
        project = json.loads((ROOT/f"samples/project-v{version}.json").read_text(encoding="utf-8"))
        today = project["settings"]["asOf"]
        for item in project["items"]:
            item["schedule"] = planning.schedule(item,project["settings"],today)
            if version==2:
                item["review"] = review.review_item(project,item)
        folder=ROOT/"samples"/"reports"
        folder.mkdir(exist_ok=True)
        (folder/"procurement-meeting.pdf").write_bytes(reports.report(project,project["items"],{},today,"meeting"))
        if version==2:
            (folder/"AHU-01-submittal-review.pdf").write_bytes(reports.report(project,project["items"],{},today,"review",project["items"][0]))
            for kind in ("xlsx","csv"):
                (folder/f"updated-procurement.{kind}").write_bytes(reports.register(project,project["items"],{},today,kind))


def inputs(version):
    common = [".gitignore",".gitattributes","app.py","Start.cmd","LICENSE","THIRD-PARTY.md","tracker/__init__.py","tracker/storage.py",
              "tracker/planning.py","tracker/importing.py","tracker/reports.py","tools/launch.ps1","web/index.html",
              "web/style.css","web/app.js","web/import.js","web/import.css","samples/Alder-Creek-procurement.xlsx",
              "samples/reports/procurement-meeting.pdf","tests/test_import_planning.py","requirements.txt"]
    files={name:(ROOT/name).read_bytes() for name in common}
    for path in (ROOT/"licenses").rglob("*"):
        if path.is_file():
            files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    files["VERSION"]=f"0.{version}.0\n".encode()
    if version==1:
        files["README.md"]=(ROOT/"docs/TRACKING.md").read_bytes()
        files["samples/project-v1.json"]=(ROOT/"samples/project-v1.json").read_bytes()
        files["requirements.txt"]=b"\n".join(line for line in files["requirements.txt"].splitlines() if not line.startswith(b"pypdf"))+b"\n"
        if (ROOT/"tests/test_storage.py").exists():
            files["tests/test_storage.py"]=(ROOT/"tests/test_storage.py").read_bytes()
        if (ROOT/"docs/screenshots/tracking-v0.1.png").is_file():
            files["docs/screenshots/tracking-v0.1.png"]=(ROOT/"docs/screenshots/tracking-v0.1.png").read_bytes()
    else:
        for name in ("README.md","CONTRACT.md","ROADMAP.md","requirements-verify.txt",".gitignore","AGENTS.md",".githooks/pre-push","docs/version.svg"):
            files[name]=(ROOT/name).read_bytes()
        for directory in ("tracker","tools","web","samples","tests","docs","skills","config","licenses"):
            for path in (ROOT/directory).rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts and path.suffix.lower() in (".csv",".json",".xlsx",".md",".pdf",".py",".js",".css",".html",".ps1",".mjs",".cjs",".png",".txt"):
                    files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "releases", help="Candidate output directory; does not publish")
    parser.add_argument("--refresh-examples", action="store_true")
    args = parser.parse_args()
    release = (ROOT/"VERSION").read_text(encoding="utf-8").strip()
    if args.refresh_examples or not (ROOT/"samples/reports/updated-procurement.xlsx").is_file():
        make_examples()
    folder=args.output.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    checksums=[]
    builds = [("0.1.0",1), ("0.2.0",2)] if release == "0.2.0" else [(release,2)]
    for release_name,version in builds:
        name=f"procurement-tracker-{release_name}"
        dest=folder/(name+".zip")
        files=inputs(version)
        files["VERSION"]=(release_name+"\n").encode()
        if release_name == release and (ROOT/"CHANGELOG.md").is_file():
            files["CHANGELOG.md"]=(ROOT/"CHANGELOG.md").read_bytes()
            files["releases/SHA256SUMS.txt"]=(ROOT/"releases/SHA256SUMS.txt").read_bytes()
        with ZipFile(dest.with_suffix(".tmp"),"w") as archive:
            for path,data in sorted(files.items()):
                info=ZipInfo(name+"/"+path,date_time=(2026,12,18,0,0,0))
                archive.writestr(info,data,compress_type=ZIP_DEFLATED)
        dest.with_suffix(".tmp").replace(dest)
        checksums.append(hashlib.sha256(dest.read_bytes()).hexdigest()+"  "+dest.name)
        print(f"{dest.name}: {dest.stat().st_size:,} bytes")
    wheels = ROOT/"releases/procurement-tracker-win64-py312-wheels.zip"
    if wheels.is_file():
        checksums.append(hashlib.sha256(wheels.read_bytes()).hexdigest()+"  "+wheels.name)
    manifest = "SHA256SUMS.txt" if release == "0.2.0" else f"SHA256SUMS-{release}.txt"
    (folder/manifest).write_text("\n".join(checksums)+"\n",encoding="ascii")


if __name__=="__main__":
    main()
