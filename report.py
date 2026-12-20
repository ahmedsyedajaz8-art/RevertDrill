"""Generate a standalone HTML report with no external resources."""
from html import escape
from pathlib import Path
from string import Template


def badge(status):
    labels = {"PASS": "Passed", "FAIL": "Failed", "SKIP": "Skipped", "BLOCK": "Blocked"}
    return f'<span class="tag {status}">{labels[status]}</span>'


def render(report):
    runs = report["runs"]
    title = "Rollback rehearsal" if report["mode"] == "demo" else "Release check"
    headings = "".join(f'<th scope="col">{escape(r["name"])}</th>' for r in runs)
    rows = []
    for number, step in enumerate(runs[0]["checks"], 1):
        cells = "".join(f'<td>{badge(r["checks"][number - 1]["status"])}</td>' for r in runs)
        rows.append(f'<tr><th scope="row"><i>{number:02d}</i><div>{escape(step["title"])}'
                    f'<small>{escape(step["detail"])}</small></div></th>{cells}</tr>')
    verdicts = "".join(f'<td>{badge(r["status"])}</td>' for r in runs)
    notes = []
    for r in runs:
        if not r["error"]:
            continue
        step = next(c for c in r["checks"] if c["id"] == r["failed_at"])
        reason = ""
        if r["failed_at"] == "old_read" and r.get("cause") == "missing_total":
            reason = ("Version 2 reads <code>amount_paise</code>. After rollback, version 1 "
                      "still requests <code>total_paise</code>. Keep the original column "
                      "until every version that depends on it has retired.")
        notes.append(f'<aside><h2>{escape(r["name"])} &middot; {escape(step["title"])}</h2>'
                     f'<samp>{escape(r["error"])}</samp>{reason}</aside>')
    if not notes:
        notes.append('<aside class="success"><h2>All six checks passed</h2>'
                     'Version 1 could read and write after the migration. Version 2 then '
                     'read all three orders with the expected totals and currency.</aside>')
    template = Template(Path(__file__).with_name("report.html").read_text(encoding="utf-8"))
    engine = "PostgreSQL" if report["engine"] == "postgres" else "SQLite"
    return template.substitute(title=title, created=report["created"],
                               database=escape(f"{engine} {report['version']}"),
                               headings=headings, rows="".join(rows), verdicts=verdicts,
                               notes="".join(notes), summary=report["summary"])
