import csv
from io import BytesIO, StringIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pymupdf
from sqlmodel import Session, create_engine, select

from oneshot.db_models import Project, Scene, Screenplay, Shot

_XLSX_NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _read_sheet(content):
    with ZipFile(BytesIO(content)) as workbook:
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
        styles = ElementTree.fromstring(workbook.read("xl/styles.xml"))
    return sheet, styles


def test_exports_only_project_approvals_in_playback_order(client, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            project = Project(name="Film")
            another = Project(name="Another film")
            session.add_all([project, another])
            session.flush()
            project_id = project.id
            empty_id = another.id

            def script(owner, filename):
                record = Screenplay(
                    project_id=owner.id, filename=filename, format="txt",
                    source_path="unused", extracted_text="",
                )
                session.add(record)
                session.flush()
                return record

            def scene(screenplay, number, order=None):
                record = Scene(
                    project_id=screenplay.project_id, screenplay_id=screenplay.id,
                    scene_number=number, director_order=order, heading="INT. STUDIO",
                    location="STUDIO", raw_text="",
                )
                session.add(record)
                session.flush()
                return record

            def shot(owner, number, position, action, status="approved"):
                return Shot(
                    scene_id=owner.id, shot_number=number, position=position, action=action,
                    shot_type="Wide", lens="35mm", camera_angle="Eye Level",
                    camera_movement="Static", duration=4, visual_description="Wide, then hold.",
                    status=status,
                )

            first_script = script(project, "first.txt")
            later_scene = scene(first_script, 1, 1)
            earlier_scene = scene(first_script, 2, 0)
            last_scene = scene(script(project, "second.txt"), 1)
            foreign = scene(script(another, "foreign.txt"), 1)
            foreign_shot = shot(foreign, 1, 1, "Other project", status="draft")
            session.add_all([
                shot(earlier_scene, 1, 3, "Later"),
                shot(later_scene, 1, 1, "Next scene"),
                shot(earlier_scene, 7, 1, '=HYPERLINK("x")\nHold'),
                shot(earlier_scene, 2, 2, "Draft", status="draft"),
                shot(last_scene, 1, 1, "Second script"),
                foreign_shot,
            ])
            session.flush()
            foreign_shot_id = foreign_shot.id
            session.commit()

        empty = client.get(f"/projects/{empty_id}/approved-shots.csv")
        assert empty.status_code == 200
        assert not list(csv.DictReader(StringIO(empty.content.decode("utf-8-sig"))))
        empty_xlsx = client.get(f"/projects/{empty_id}/approved-shots.xlsx")
        assert empty_xlsx.status_code == 200
        sheet, _ = _read_sheet(empty_xlsx.content)
        assert len(sheet.findall(".//s:row", _XLSX_NS)) == 1
        assert sheet.find("s:autoFilter", _XLSX_NS).get("ref") == "A1:Q1"

        with Session(engine) as session:
            session.get(Shot, foreign_shot_id).status = "approved"
            session.commit()
        response = client.get(f"/projects/{project_id}/approved-shots.csv")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert "attachment" in response.headers["content-disposition"]
        rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))
        assert [(row["Screenplay"], row["Scene"], row["Shot"]) for row in rows] == [
            ("first.txt", "2", "7"), ("first.txt", "2", "1"),
            ("first.txt", "1", "1"), ("second.txt", "1", "1"),
        ]
        assert rows[0]["Action"] == '\'=HYPERLINK("x")\nHold'
        assert rows[0]["Visual description"] == "Wide, then hold."
        assert client.get("/projects/999999/approved-shots.csv").status_code == 404

        xlsx = client.get(f"/projects/{project_id}/approved-shots.xlsx")
        assert xlsx.status_code == 200
        assert xlsx.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert "approved-shots.xlsx" in xlsx.headers["content-disposition"]
        sheet, styles = _read_sheet(xlsx.content)
        sheet_rows = sheet.findall(".//s:row", _XLSX_NS)
        assert [cell.text for cell in sheet_rows[0].findall(".//s:t", _XLSX_NS)] == list(rows[0])
        for spreadsheet_row, csv_row in zip(sheet_rows[1:], rows, strict=True):
            cells = spreadsheet_row.findall("s:c", _XLSX_NS)
            assert cells[0].find(".//s:t", _XLSX_NS).text == csv_row["Screenplay"]
            assert [cells[i].find("s:v", _XLSX_NS).text for i in (1, 3, 9)] == [
                csv_row["Scene"], csv_row["Shot"], csv_row["Duration (s)"],
            ]
        action = sheet_rows[1].find("s:c[@r='M2']", _XLSX_NS)
        assert action.get("t") == "inlineStr"
        assert action.find(".//s:t", _XLSX_NS).text == '=HYPERLINK("x")\nHold'
        assert not sheet.findall(".//s:f", _XLSX_NS)
        assert styles.findall("s:cellXfs/s:xf", _XLSX_NS)[int(action.get("s"))].find(
            "s:alignment", _XLSX_NS,
        ).get("wrapText") == "1"
        assert sheet.find(".//s:pane", _XLSX_NS).get("topLeftCell") == "A2"
        assert sheet.find("s:autoFilter", _XLSX_NS).get("ref") == "A1:Q5"
        assert client.get("/projects/999999/approved-shots.xlsx").status_code == 404

        with Session(engine) as session:
            long_shot = session.exec(select(Shot).where(Shot.action == "Second script")).one()
            long_shot.director_notes = "\n".join(["Hold for continuity."] * 100 + ["End of notes."])
            session.commit()
        response = client.get(f"/projects/{project_id}/approved-shots.pdf")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "approved-shots.pdf" in response.headers["content-disposition"]
        with pymupdf.open(stream=response.content, filetype="pdf") as report:
            assert len(report) > 1
            text = "\n".join(page.get_text() for page in report)
            labels = ['=HYPERLINK("x")', "Later", "Next scene", "Second script", "End of notes."]
            offsets = [text.index(label) for label in labels]
            assert offsets == sorted(offsets)
            assert "Other project" not in text
            assert "Draft" not in text
        assert client.get("/projects/999999/approved-shots.pdf").status_code == 404
    finally:
        engine.dispose()
