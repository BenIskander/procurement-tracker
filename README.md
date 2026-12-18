# Procurement Tracker v0.1.0

A local construction procurement register maintained by Ben Iskander, with an MIT source license. Repository: [BenIskander/procurement-tracker](https://github.com/BenIskander/procurement-tracker).

## Start

Extract the ZIP. On Windows with a prepared runtime, open **Start.cmd**. For a clean install, use Python 3.11 or later. From the extracted folder run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\Start.cmd
```

On macOS or Linux use `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, then `.venv/bin/python app.py`. Open [the local dashboard](http://127.0.0.1:8765). No account is required. After installing dependencies, operation is offline. Ctrl+C closes the server.

## Use the register

![The tracking release procurement log](docs/screenshots/tracking-v0.1.png)

The application opens Alder Creek Fieldhouse, a fictional job with a fixed report date of June 1, 2026. Create a project in Project settings, then import your CSV or XLSX. Select a worksheet, header row and column mappings. The sample workbook uses Procurement log, header row 2. A preview shows additions, changes, rejected rows and corrections. Confirm to apply. Reimports match stable Tracker IDs or unique external item IDs; they retain notes and attachments. Original files remain downloadable.

Edit durations and select calendar days or your working week and holidays. Zero-day stages consume no time. Positive stages exclude their start. Backward working-day planning first rolls a closed onsite deadline back to the preceding workday. Missing durations leave dependent results unknown. Sequential deadlines count backward through shipping, manufacturing and review including resubmission. Approval and release share the latest planned release date. Forecasts use actual completed milestones. Supplier promises have their own field.

Open AHU-01 to see a May 18 submission deadline for an August 24 onsite requirement. At June 1 the action is two weeks overdue. Open P-02 to see manufacturing already underway. Its May 20 release forecasts June 13 arrival. Procurement timing identifies risks for investigation in the project schedule.

Filter the register, set follow-ups and action owners, and export Excel, CSV or a meeting PDF. Back up the project from Backup & restore. A confirmed restore creates a new copy including its source bytes. The last save is visible in the app. Local JSON records live in the directory printed on startup. Use `python app.py --data-dir ./my-data --port 8766` for a separate directory. Projects are limited to 96 MiB including base64 source bytes; spreadsheet imports are limited to 16 MiB. Store sensitive backups under appropriate device protections.

Run `python -m unittest discover -s tests -v` for the tracking regressions. The sample workbook and meeting report are in `samples/`. The version 1 backup can be restored in v0.2.0 to add cited submittal review.
