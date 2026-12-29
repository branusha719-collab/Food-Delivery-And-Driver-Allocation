"""Turns a saved report into a PDF file."""
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

from app.services.report_service import nice_date, rupees
from app.utils import ist

ACCENT = (200, 70, 30)
GREY = (110, 110, 110)
REPLACE = str.maketrans({"₹": "Rs ", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"',
                         "”": '"', "•": "-", "…": "..."})


def _text(value) -> str:
    """The built-in PDF fonts only know Latin letters; anything else becomes '?'."""
    return str(value).translate(REPLACE).encode("latin-1", "replace").decode("latin-1")


class _Page(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(*GREY)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="C")

    def write_line(self, text, size=10.5, style="", color=(30, 30, 30), gap=1.5):
        self.set_font("Helvetica", style, size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.5, _text(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(gap)

    def heading(self, text):
        self.ln(3)
        self.write_line(text, 13, "B", ACCENT)

    def rows(self, heading, columns, rows):
        if not rows:
            return
        self.heading(heading)
        self.set_font("Helvetica", size=9.5)
        self.set_text_color(30, 30, 30)
        self.set_draw_color(215, 215, 215)
        align = ("LEFT",) + ("RIGHT",) * (len(columns) - 1)
        with self.table(text_align=align, line_height=6, borders_layout="HORIZONTAL_LINES",
                        headings_style=FontFace(emphasis="BOLD", color=ACCENT)) as table:
            for values in (columns, *rows):
                table.row([_text(v) for v in values])


def _or_dash(value, unit=""):
    return "-" if value is None else f"{value}{unit}"


def build(report: dict) -> bytes:
    figures, totals = report["figures"], report["figures"]["totals"]
    pdf = _Page()
    pdf.set_title(_text(report["title"]))
    pdf.add_page()

    pdf.write_line(report["title"], 18, "B")
    created = ist.to_ist(report["generatedAt"])
    first, last = nice_date(report["periodStart"]), nice_date(report["periodEnd"])
    pdf.write_line(f"{first if first == last else f'{first} to {last}'}, "
                   f"created {created:%d %b %Y %H:%M} IST", 9.5, color=GREY)
    pdf.write_line(report["summary"])
    for key in ("highlights", "problems", "recommendations"):
        if report[key]:
            pdf.heading(key.capitalize())
            for point in report[key]:
                pdf.write_line(f"- {point}")

    pdf.rows("Totals", ("Measure", "Value"), [
        ("Orders", totals["orders"]), ("Delivered", totals["delivered"]),
        ("Cancelled", totals["cancelled"]), ("Rejected", totals["rejected"]),
        ("Revenue (delivered orders)", rupees(totals["revenuePaise"])),
        ("Average delivery time", _or_dash(totals["avgDeliveryMin"], " min")),
        ("Late deliveries", _or_dash(totals["latePct"], "%"))])
    pdf.rows("By day", ("Date", "Orders", "Revenue"), [
        (nice_date(d["date"]), d["orders"], rupees(d["revenuePaise"])) for d in figures["byDay"]])
    pdf.rows("Top items", ("Item", "Sold", "Revenue"), [
        (i["name"], i["quantity"], rupees(i["revenuePaise"])) for i in figures["topItems"]])
    pdf.rows("Top restaurants", ("Restaurant", "Orders", "Revenue"), [
        (r["name"], r["orders"], rupees(r["revenuePaise"])) for r in figures["topRestaurants"]])
    pdf.rows("Drivers", ("Driver", "Delivered", "Average time"), [
        (d["name"], d["delivered"], _or_dash(d["avgDeliveryMin"], " min"))
        for d in figures["drivers"]])
    return bytes(pdf.output())
