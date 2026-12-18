"""Build the entirely fictional Alder Creek source set and versioned starter projects."""
import base64
import json
import sys
import uuid
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker.storage import new_project
from tracker.reports import FIELDS

SAMPLES = ROOT / "samples"
NAVY, BLUE, PAPER = "#18394e", "#396983", "#f6f8f7"


def stable(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/BenIskander/procurement-tracker/sample/" + name))


def encode(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def pdf(filename, title, number, rev, pages):
    c = Canvas(str(SAMPLES/filename), pagesize=(612,792), invariant=True)
    c.setTitle(title)
    c.setAuthor("Alder Creek project team (fictional)")
    for page_no,(section,lines,art) in enumerate(pages,1):
        c.setFillColor(colors.HexColor(NAVY))
        c.rect(0,725,612,67,stroke=0,fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold",10)
        c.drawString(38,759,"ALDER CREEK  /  FIELDHOUSE")
        c.setFont("Helvetica",9)
        c.drawRightString(574,759,"CONSTRUCTION DOCUMENTS     |     AC-026")
        c.setFillColor(colors.HexColor(NAVY))
        c.setFont("Helvetica-Bold",21)
        c.drawString(38,675,title)
        c.setFont("Helvetica",12)
        c.drawString(38,645,section)
        y = 604
        for label,text in lines:
            c.setStrokeColor(colors.HexColor("#c6d1d7"))
            c.line(38,y+17,574,y+17)
            c.setFillColor(colors.HexColor(BLUE))
            c.setFont("Helvetica-Bold",8)
            c.drawString(38,y,label.upper())
            c.setFont("Helvetica",10)
            c.setFillColor(colors.HexColor(NAVY))
            c.drawString(38,y-17,text)
            y -= 56
        if art == "drawing":
            c.saveState()
            c.translate(84,152)
            c.setStrokeColor(colors.HexColor(BLUE))
            c.setLineWidth(1.5)
            c.rect(0,0,410,158)
            c.rect(5,5,400,148)
            c.rect(120,50,160,70)
            for x in (140,242):
                c.circle(x,83,15)
                c.line(x-12,83,x+12,83)
                c.line(x,71,x,95)
            c.setDash(5,3)
            c.rect(100,28,200,112)
            c.setDash()
            c.setFont("Helvetica",9)
            c.drawString(166,81,"AHU-01")
            c.drawString(12,12,"MECHANICAL ROOM  1.14")
            c.restoreState()
        c.setStrokeColor(colors.HexColor(BLUE))
        c.line(38,69,574,69)
        c.setFont("Helvetica-Bold",10)
        c.drawString(38,49,number + "    /    REV " + rev)
        c.setFont("Helvetica",8)
        c.drawString(38,33,"FICTIONAL TRAINING PROJECT  /  NOT FOR CONSTRUCTION")
        c.drawRightString(574,49,f"SHEET {page_no} OF {len(pages)}")
        c.showPage()
    c.save()


FILES = [
    ("drawing","M-201.pdf","Mechanical equipment plan","M-201","B","Drawing",[
        ("Level 01   /   Mechanical room 1.14",[
            ("General note 4","AHU-01 service clearance shall be 900 mm."),
            ("Equipment key","AHU-01 serves the fieldhouse north annex.")],"drawing")]),
    ("spec","23-73-00.pdf","Mechanical equipment specification","23 73 00","2","Specification",[
        ("Part 2   /   AHU-01 air-handling unit",[
            ("2.1 Electrical","AHU-01 supply voltage shall be 480 V."),
            ("2.2 Envelope","AHU-01 cabinet width shall not exceed 1200 mm."),
            ("2.3 Performance","AHU-01 shall deliver at least 4800 cfm at 1.5 in. w.g."),
            ("2.4 Included accessories","AHU-01 shall include the freeze-stat accessory FS-2."),
            ("2.5 Service access","AHU-01 service clearance shall be 1000 mm."),
            ("2.6 Electrical","AHU-01 shall use 3-phase power.")],None),
        ("Part 2   /   P-02 hydronic circulation pump",[
            ("2.7 Connection","P-02 outlet connection shall be 50.8 mm."),
            ("2.8 Casing","P-02 casing finish shall be epoxy."),
            ("2.9 Designation","P-02 shall be model NC-050-B.")],None)]),
    ("sub","AHU-01-submittal.pdf","Air-handling unit submittal","SUB-017","A","Submittal",[
        ("Configuration selection   /   Proposed equal",[
            ("Identification","Manufacturer: Cairn Airworks. Submitted model: CA-48-LV."),
            ("Electrical","CA-48-LV supply voltage: 208 V. Power: 3-phase."),
            ("Dimensions","CA-48-LV cabinet width: 1300 mm."),
            ("Performance","CA-48-LV airflow: 4800 cfm. Rating condition was not supplied."),
            ("Configuration","CA-48-LV selected options: drain kit DK-1."),
            ("Service access","CA-48-LV service clearance: 1000 mm.")],None),
        ("Manufacturer catalog   /   Configurable family",[
            ("Optional accessories","FS-2 freeze-stat is a catalog option, supplied only when selected."),
            ("Family variation","CA-48-HV supply voltage: 480 V. Separate electrical configuration."),
            ("Manufacturer statement","Cairn Airworks states that the CA-48 family meets the specification.")],None)]),
    ("pump","P-02-submittal.pdf","Hydronic pump data sheet","SUB-012","C","Submittal",[
        ("Final selection   /   NC-050-B",[
            ("Manufacturer","Manufacturer: Norvale Fluid. Submitted model: NC-050-B."),
            ("Outlet","NC-050-B outlet connection: 2 in."),
            ("Finish","NC-050-B casing finish: epoxy.")],None)]),
    ("deviation","AD-003.pdf","Recorded cabinet deviation","AD-003","1","Accepted deviation",[
        ("Recorded decision   /   Mechanical coordination",[
            ("Accepted dimension","AHU-01 cabinet width of 1300 mm is accepted for room 1.14."),
            ("Scope","This decision covers cabinet width only."),
            ("Record","Mira Cole, fictional authorized reviewer. Recorded 2026-05-27.")],None)]),
    ("addendum","A-02.pdf","Mechanical addendum","A-02","1","Addendum",[
        ("Bulletin 02   /   Air-handling equipment",[
            ("Listing","AHU-01 shall include a listing certificate for the submitted model.")],None)]),
    ("clarification","RFI-019.pdf","Recorded clarification","RFI-019","1","Clarification",[
        ("Return to supplier   /   Electrical coordination",[
            ("Question","Provide the electrical selection sheet for the exact submitted suffix."),
            ("Response status","Supplier response pending. No electrical deviation has been accepted.")],None)]),
    ("revised","AHU-01-submittal-B.pdf","Air-handling unit submittal","SUB-017","B","Submittal",[
        ("Revised selection   /   For recheck exercise",[
            ("Identification","Manufacturer: Cairn Airworks. Revised model: CA-48-HV."),
            ("Electrical","CA-48-HV supply voltage: 480 V. Power: 3-phase."),
            ("Scope","The revised electrical page supersedes the earlier product selection.")],None)]),
]


def items():
    rows = [
        ("AHU-01","North annex air-handling unit","23 73 00","Mechanical","West Fork Mechanical","Cairn Airworks","Mara Ellis","2026-08-24",21,70,7,
         {"model":"CA-48-LV","manufacturer":"Cairn Airworks","options":"DK-1","stage":"Awaiting submittal","nextAction":"Request corrected electrical selection","notes":"Proposed equal. Coordinate cabinet width with the reviewer."}),
        ("SWG-01","Main distribution switchboard","26 24 13","Electrical","Blue Pine Electric","Mesa Switchgear","Theo Park","2026-06-29",10,28,4,
         {"approved":"2026-05-25","submitted":"2026-05-12","stage":"Approved","nextAction":"Issue purchase order","followup":"2026-05-29","promised":"2026-07-07","model":"MS-0048"}),
        ("P-02","Hydronic circulation pump","23 21 23","Mechanical","West Fork Mechanical","Norvale Fluid","Mara Ellis","2026-06-22",7,21,3,
         {"submitted":"2026-05-07","approved":"2026-05-18","released":"2026-05-20","promised":"2026-06-15","model":"NC-050-B","manufacturer":"Norvale Fluid","stage":"Manufacturing","nextAction":"Confirm factory test date","followup":"2026-06-04"}),
        ("DR-04","Gymnasium door hardware","08 71 00","Openings","Hemlock Door Co.","Latchwell Supply","Eli Frost","2026-07-13",7,None,3,
         {"stage":"Awaiting quotation","nextAction":"Obtain manufacturing lead time","followup":"2026-06-03"}),
        ("LVR-03","Exterior intake louvers","08 91 00","Envelope","Summit Facades","Strand Metals","Eli Frost","2026-06-25",8,18,4,
         {"submitted":"2026-05-08","approved":"2026-05-17","released":"2026-05-24","stage":"Manufacturing","promised":"2026-07-02","nextAction":"Request a revised delivery commitment","followup":"2026-06-02"}),
        ("FLR-06","Athletic floor finish","09 64 66","Finishes","Cedar Flooring","Ridge Millworks","Iris Lane","2026-07-30",10,21,3,
         {"stage":"On hold","nextAction":"Resolve finish selection with architect","followup":"2026-06-05"}),
        ("EMB-02","Entry canopy embed plates","05 50 00","Metals","Firth Steel","Rill Fabrication","Owen Hart","2026-05-28",5,14,2,
         {"submitted":"2026-04-14","approved":"2026-04-24","released":"2026-04-29","delivered":"2026-05-26","stage":"Delivered","notes":"Received at north laydown."}),
        ("LT-08","Court lighting fixtures","26 51 00","Electrical","Blue Pine Electric","Alta Luminaires","Theo Park","2026-08-10",7,28,3,
         {"stage":"In review","submitted":"2026-05-28","nextAction":"Follow up on fixture review","followup":"2026-06-04"}),
    ]
    records=[]
    for code,desc,spec,trade,contractor,supplier,owner,required,review,make,ship,extra in rows:
        record={k:"" for k,_ in FIELDS}
        record.update(id=stable(code),identifier=code,description=desc,spec=spec,trade=trade,contractor=contractor,supplier=supplier,owner=owner,
            required=required,reviewDays=review,resubmitDays=0,manufacturingDays=make,shippingDays=ship,documentIds=[],attachmentIds=[])
        records.append(record|extra)
    return records


def workbook(records):
    book=Workbook()
    sheet=book.active
    sheet.title="Procurement log"
    sheet.append(["Alder Creek Fieldhouse  /  Issue 04"])
    fields = [f for f in FIELDS if f[0]!="id"]
    sheet.append([label for _,label in fields])
    for record in records:
        sheet.append([record[k] for k,_ in fields])
    sheet.freeze_panes="C3"
    for cell in sheet[2]:
        cell.fill=PatternFill("solid",fgColor="17394E")
        cell.font=Font(color="FFFFFF",bold=True)
    for cells in sheet.columns:
        sheet.column_dimensions[cells[0].column_letter].width=min(50,max(15,max(len(str(c.value or "")) for c in cells)+2))
    notes=book.create_sheet("Read me")
    notes.append(["Fictional source log. On Procurement log, select row 2 as the header. Durations are calendar days."])
    path=SAMPLES/"Alder-Creek-procurement.xlsx"
    book.save(path)
    return path


def build():
    p=new_project("Alder Creek Fieldhouse","AC-026","North Annex · Cedar Basin",1)
    p.update(id="alder-creek",items=items())
    p["settings"]["asOf"]="2026-06-01"
    path=workbook(p["items"])
    p["imports"].append(dict(id=stable("source"),title="Original procurement register",filename=path.name,sheet="Procurement log",header=2,
        data=encode(path),mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",importedAt="2026-06-01T07:00:00Z",summary={"imported":8},issues=[]))
    (SAMPLES/"project-v1.json").write_text(json.dumps(p,indent=2,ensure_ascii=False),encoding="utf-8")
    p.update(version=2,requirements=[],characteristics=[],decisions=[])
    for short,filename,title,number,rev,kind,pages in FILES:
        pdf(filename,title,number,rev,pages)
        if short=="revised":
            continue
        file=SAMPLES/filename
        doc=dict(id=stable(short),title=number+" · "+title,revision=rev,kind=kind,active=True,filename=filename,mime="application/pdf",data=encode(file),
                 pages=[dict(number=i,text=page.extract_text(),method="PDF text") for i,page in enumerate(PdfReader(file).pages,1)])
        p["documents"].append(doc)
    ahu,pump=p["items"][0],p["items"][2]
    ahu["documentIds"]=[stable(s) for s in ("drawing","spec","sub","deviation","addendum","clarification")]
    pump["documentIds"]=[stable(s) for s in ("spec","pump")]
    def cite(doc,page,excerpt):
        record=next(d for d in p["documents"] if d["id"]==stable(doc))
        assert excerpt in record["pages"][page-1]["text"],excerpt
        return dict(documentId=record["id"],page=page,excerpt=excerpt,method="PDF text")
    def req(item,key,value,unit,op,doc,page,excerpt,**more):
        p["requirements"].append(dict(id=stable("req"+item["id"]+key+doc),itemId=item["id"],key=key,value=value,unit=unit,operator=op,condition="",
                                    citation=cite(doc,page,excerpt))|more)
    def char(item,key,value,unit,doc,page,excerpt,**more):
        p["characteristics"].append(dict(id=stable("char"+item["id"]+key+excerpt),itemId=item["id"],key=key,value=value,unit=unit,condition="",
                                       model=item["model"],selected=True,citation=cite(doc,page,excerpt))|more)
    req(ahu,"Supply voltage","480","V","eq","spec",1,"AHU-01 supply voltage shall be 480 V.")
    char(ahu,"Supply voltage","208","V","sub",1,"CA-48-LV supply voltage: 208 V.")
    char(ahu,"Supply voltage","480","V","sub",2,"CA-48-HV supply voltage: 480 V.",model="CA-48-HV")
    req(ahu,"Cabinet width","1200","mm","max","spec",1,"AHU-01 cabinet width shall not exceed 1200 mm.")
    char(ahu,"Cabinet width","1300","mm","sub",1,"CA-48-LV cabinet width: 1300 mm.")
    req(ahu,"Airflow","4800","cfm","min","spec",1,"AHU-01 shall deliver at least 4800 cfm at 1.5 in. w.g.",performance=True,condition="1.5 in. w.g.")
    char(ahu,"Airflow","4800","cfm","sub",1,"CA-48-LV airflow: 4800 cfm. Rating condition was not supplied.")
    req(ahu,"Freeze-stat","FS-2","","eq","spec",1,"AHU-01 shall include the freeze-stat accessory FS-2.")
    char(ahu,"Freeze-stat","FS-2","","sub",2,"FS-2 freeze-stat is a catalog option, supplied only when selected.",selected=False,option="FS-2")
    req(ahu,"Service clearance","1000","mm","eq","spec",1,"AHU-01 service clearance shall be 1000 mm.")
    req(ahu,"Service clearance","900","mm","eq","drawing",1,"AHU-01 service clearance shall be 900 mm.")
    char(ahu,"Service clearance","1000","mm","sub",1,"CA-48-LV service clearance: 1000 mm.")
    req(ahu,"Power phase","3-phase","","eq","spec",1,"AHU-01 shall use 3-phase power.")
    char(ahu,"Power phase","3-phase","","sub",1,"CA-48-LV supply voltage: 208 V. Power: 3-phase.")
    req(ahu,"Listing certificate","Provided","","eq","addendum",1,"AHU-01 shall include a listing certificate for the submitted model.")
    req(pump,"Outlet connection","50.8","mm","eq","spec",2,"P-02 outlet connection shall be 50.8 mm.")
    char(pump,"Outlet connection","2","in","pump",1,"NC-050-B outlet connection: 2 in.")
    req(pump,"Casing finish","epoxy","","eq","spec",2,"P-02 casing finish shall be epoxy.")
    char(pump,"Casing finish","epoxy","","pump",1,"NC-050-B casing finish: epoxy.")
    req(pump,"Model","NC-050-B","","eq","spec",2,"P-02 shall be model NC-050-B.")
    char(pump,"Model","NC-050-B","","pump",1,"Submitted model: NC-050-B.")
    from tracker.review import mutate
    mutate(p,"decision-add",dict(itemId=ahu["id"],reviewer="Mira Cole",date="2026-05-27",decision="Accepted deviation",
        explanation="AD-003 accepts the 1300 mm cabinet width in room 1.14. Electrical selection remains open.",
        citation=cite("deviation",1,"AHU-01 cabinet width of 1300 mm is accepted for room 1.14.")))
    (SAMPLES/"project-v2.json").write_text(json.dumps(p,indent=2,ensure_ascii=False),encoding="utf-8")


if __name__=="__main__":
    build()
