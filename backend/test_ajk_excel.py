import unittest
from io import BytesIO
from fastapi import HTTPException
from openpyxl import load_workbook
from services.ajk_excel import template, read_rows, prepare, read_csv, csv_template


class WorkbookTests(unittest.TestCase):
    def rows(self, **changes):
        b = load_workbook(BytesIO(template().body))
        headers = [c.value for c in b.active[1]]
        for t in ["X","Y"]:
            row = ["W","2025-01-01","2025-01-02","Math","Bagh","Bagh","P",t,
                   "Example","B.Ed.",7,"Bagh","Present","Absent","","","",60,70,4]
            if t == "Y":
                for field,value in changes.items():
                    row[headers.index(field)] = value
            b.active.append(row)
        data = BytesIO()
        b.save(data)
        return read_rows(data.getvalue())

    def test_shared_visit(self):
        groups = prepare(self.rows(),{})
        self.assertEqual(list(map(len,groups)),[1,2,1,2])

    def test_display_codes(self):
        trainers = {"Y": ("Y","Example","Math")}
        codes = {"Y": "TR-0001"}
        _, people, _, ratings = prepare(self.rows(Trainer_ID="TR-0001"), trainers, codes)
        self.assertEqual(list(people), ["X"])
        self.assertEqual({r[2] for r in ratings.values()}, {"X", "Y"})
        for fields in [dict(Trainer_ID="TR-0900"), dict(Session_ID="WS-0001")]:
            with self.assertRaises(HTTPException):
                prepare(self.rows(**fields), trainers, codes)

    def test_invalid_input(self):
        for fields in [dict(Trainer_ID="X"),dict(Rating_Out_of_5=9),
                       dict(Post_Training_Score_Percent=80),dict(Day_2_Attendance=""),
                       dict(Training_Date="invalid"),dict(Trainer_Name="=1+1")]:
            with self.subTest(fields=fields), self.assertRaises(HTTPException):
                prepare(self.rows(**fields),{})

    def test_existing_trainer_subject(self):
        with self.assertRaises(HTTPException):
            prepare(self.rows(),{"X":("X","Example","Science")})

    def test_csv(self):
        import csv
        from io import StringIO
        rows = self.rows()
        for delim in [",",";","\t"]:
            stream = StringIO()
            writer = csv.DictWriter(stream, fieldnames=list(rows[0][1]), delimiter=delim)
            writer.writeheader()
            for _, row in rows:
                writer.writerow({**row,"Participant_Feedback":"Clear, useful\nexamples"})
            parsed = prepare(read_csv(stream.getvalue().encode("utf-8-sig")), {})
            self.assertEqual(list(map(len,parsed)), [1,2,1,2])
            self.assertEqual(next(iter(parsed[-1].values()))[5],"Clear, useful\nexamples")

    def test_csv_errors(self):
        for data in [b"",b"bad,headers",csv_template().body,b"AJK,Training overview",b"\xff",b'"broken']:
            with self.assertRaises(HTTPException):
                read_csv(data)
