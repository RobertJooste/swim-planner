"""Exporting a training plan: header details plus HTML, PDF or spreadsheet rows.

Pure functions, no Tkinter and no database. A plan is a list of sections and each
section is a list of exercise dicts (amount, distance, description, rest_time),
the same shape the UI keeps. Sections without exercises are left out; the
"Section N" numbers keep the position in the editor.
"""
from __future__ import annotations

import datetime
import html
import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from plan_logic import exercise_total, plan_total, section_total

try:                                    # optional: only needed for PDF export
    from fpdf import FPDF
    PDF_AVAILABLE = True
except ImportError:                     # pragma: no cover
    FPDF = None
    PDF_AVAILABLE = False

FORMATS = ('HTML', 'PDF', 'Excel', 'CSV')
EXTENSIONS = {'HTML': '.html', 'PDF': '.pdf', 'Excel': '.xlsx', 'CSV': '.csv'}
COLUMNS = ('Amount', 'Distance', 'Description', 'Rest Time')


@dataclass
class PlanHeader:
    title: str = 'Training Plan'
    coach: str = ''
    group: str = ''
    date: str = ''
    pool: str = ''
    notes: str = ''

    def fields(self) -> list[tuple[str, str]]:
        """(label, value) pairs for the filled-in details, in display order."""
        pairs = [('Coach', self.coach), ('Group / swimmer', self.group), ('Date', self.date),
                 ('Pool', self.pool)]
        return [(label, value.strip()) for label, value in pairs if value and value.strip()]


def today() -> str:
    return datetime.date.today().isoformat()


def default_filename(header: PlanHeader, fmt: str) -> str:
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', header.title.strip()).strip('_') or 'training_plan'
    return base + EXTENSIONS[fmt]


def build_sections(sections: Iterable[Sequence[dict]]) -> list[dict]:
    """[{'name': 'Section 2', 'exercises': [...], 'total': 800}, ...] without empty sections."""
    built = []
    for index, exercises in enumerate(sections, 1):
        exercises = list(exercises)
        if not exercises:
            continue
        built.append({'name': f'Section {index}', 'exercises': exercises, 'total': section_total(exercises)})
    return built


def _line_total(exercise: dict) -> str:
    total = exercise_total(exercise)
    return f'{total}m' if total is not None else ''


# ------------------------------------------------------------------ spreadsheet rows

def sheet_rows(header: PlanHeader, sections: Iterable[Sequence[dict]]) -> list[dict]:
    """Rows for Excel/CSV: the header details first, then the plan table."""
    sections = list(sections)
    rows: list[dict] = []

    def row(section='', amount='', distance='', description='', rest=''):
        return {'Section': section, 'Amount': amount, 'Distance': distance,
                'Description': description, 'Rest Time': rest}

    if header.title.strip():
        rows.append(row('Title', header.title.strip()))
    for label, value in header.fields():
        rows.append(row(label, value))
    if header.notes.strip():
        rows.append(row('Notes', header.notes.strip()))
    if rows:
        rows.append(row())

    for sec in build_sections(sections):
        for ex in sec['exercises']:
            rows.append(row(sec['name'], ex['amount'], ex['distance'], ex['description'], ex['rest_time']))
        rows.append(row(f"{sec['name']} Total", distance=f"{sec['total']}m"))
        rows.append(row())
    rows.append(row('Total Distance', distance=f'{plan_total(sections)}m'))
    return rows


# ------------------------------------------------------------------ HTML

_CSS = """
body { font-family: Helvetica, Arial, sans-serif; color: #222; max-width: 820px; margin: 2em auto; padding: 0 1em; }
h1 { margin-bottom: .2em; }
.meta { color: #555; margin: 0 0 1.2em 0; }
.meta span { margin-right: 1.5em; }
.notes { background: #f5f5f5; border-left: 4px solid #4a90e2; padding: .6em 1em; margin-bottom: 1.5em; }
h2 { margin: 1.4em 0 .3em 0; font-size: 1.1em; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: 4px 8px; border-bottom: 1px solid #ddd; }
th { background: #e6e9ed; }
td.num { white-space: nowrap; }
tr.total td { font-weight: bold; border-bottom: 2px solid #999; }
.grand { margin-top: 1.5em; font-size: 1.2em; font-weight: bold; text-align: right; }
@media print { body { margin: 0; max-width: none; } }
""".strip()


def render_html(header: PlanHeader, sections: Iterable[Sequence[dict]]) -> str:
    """A self-contained, print-friendly HTML page (all user text is escaped)."""
    sections = list(sections)
    e = html.escape
    title = header.title.strip() or 'Training Plan'
    out = ['<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
           f'<title>{e(title)}</title>', f'<style>{_CSS}</style>', '</head>', '<body>',
           f'<h1>{e(title)}</h1>']
    fields = header.fields()
    if fields:
        out.append('<p class="meta">' + ''.join(
            f'<span><strong>{e(label)}:</strong> {e(value)}</span>' for label, value in fields) + '</p>')
    if header.notes.strip():
        out.append('<div class="notes">' + e(header.notes.strip()).replace('\n', '<br>\n') + '</div>')

    for sec in build_sections(sections):
        out.append(f'<h2>{e(sec["name"])}</h2>')
        out.append('<table><thead><tr>' + ''.join(f'<th>{c}</th>' for c in COLUMNS) + '<th>Total</th></tr></thead><tbody>')
        for ex in sec['exercises']:
            out.append(
                f'<tr><td class="num">{e(ex["amount"])}</td><td class="num">{e(ex["distance"])}</td>'
                f'<td>{e(ex["description"])}</td><td class="num">{e(ex["rest_time"])}</td>'
                f'<td class="num">{e(_line_total(ex))}</td></tr>')
        out.append(f'<tr class="total"><td colspan="4">{e(sec["name"])} total</td>'
                   f'<td class="num">{sec["total"]}m</td></tr>')
        out.append('</tbody></table>')
    out.append(f'<p class="grand">Total distance: {plan_total(sections)}m</p>')
    out.append('</body></html>')
    return '\n'.join(out) + '\n'


# ------------------------------------------------------------------ PDF

def _latin1(text: str) -> str:
    """The built-in PDF fonts only cover latin-1; swap a few common characters, '?' for the rest."""
    for src, dst in (('–', '-'), ('—', '-'), ('×', 'x'), ('★', '*'), ('’', "'"),
                     ('‘', "'"), ('“', '"'), ('”', '"')):
        text = text.replace(src, dst)
    return text.encode('latin-1', 'replace').decode('latin-1')


def render_pdf(header: PlanHeader, sections: Iterable[Sequence[dict]], path: str) -> None:
    """Write the plan as an A4 PDF to `path`. Needs the fpdf2 package."""
    if not PDF_AVAILABLE:
        raise RuntimeError('PDF export needs the fpdf2 package (pip install fpdf2)')
    sections = list(sections)
    pdf = FPDF(format='A4')
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font('Helvetica', 'B', 18)
    pdf.multi_cell(width, 9, _latin1(header.title.strip() or 'Training Plan'),
                   new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 10)
    pdf.set_text_color(90, 90, 90)
    for label, value in header.fields():
        pdf.multi_cell(width, 5, _latin1(f'{label}: {value}'), new_x='LMARGIN', new_y='NEXT')
    pdf.set_text_color(0, 0, 0)
    if header.notes.strip():
        pdf.ln(2)
        pdf.set_font('Helvetica', 'I', 10)
        pdf.multi_cell(width, 5, _latin1(header.notes.strip()), new_x='LMARGIN', new_y='NEXT')
    pdf.ln(3)

    col = (width * 0.12, width * 0.15, width * 0.45, width * 0.13, width * 0.15)   # amount, distance, text, rest, total
    for sec in build_sections(sections):
        if pdf.get_y() > pdf.h - 45:
            pdf.add_page()
        pdf.set_font('Helvetica', 'B', 12)
        pdf.cell(width, 8, _latin1(sec['name']), new_x='LMARGIN', new_y='NEXT')
        pdf.set_font('Helvetica', 'B', 9)
        pdf.set_fill_color(230, 233, 237)
        for w, label in zip(col, COLUMNS + ('Total',)):
            pdf.cell(w, 6, label, border=0, fill=True)
        pdf.ln(6)
        pdf.set_font('Helvetica', '', 10)
        for ex in sec['exercises']:
            cells = (ex['amount'], ex['distance'], ex['description'], ex['rest_time'], _line_total(ex))
            for w, text in zip(col, cells):
                pdf.cell(w, 6, _latin1(str(text))[:60], border='B')
            pdf.ln(6)
        pdf.set_font('Helvetica', 'B', 10)
        pdf.cell(sum(col[:4]), 7, _latin1(f"{sec['name']} total"))
        pdf.cell(col[4], 7, f"{sec['total']}m")
        pdf.ln(10)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.cell(width, 8, f'Total distance: {plan_total(sections)}m', align='R')
    pdf.output(path)


def write_export(header: PlanHeader, sections: Iterable[Sequence[dict]], fmt: str, path: str) -> None:
    """Write the plan to `path` in one of FORMATS."""
    sections = list(sections)
    if fmt == 'HTML':
        with open(path, 'w', encoding='utf-8') as f:
            f.write(render_html(header, sections))
    elif fmt == 'PDF':
        render_pdf(header, sections, path)
    elif fmt in ('Excel', 'CSV'):
        import pandas as pd                  # imported here so HTML/PDF export never needs pandas
        frame = pd.DataFrame(sheet_rows(header, sections))
        if fmt == 'Excel':
            frame.to_excel(path, index=False)
        else:
            frame.to_csv(path, sep='\t', index=False)
    else:
        raise ValueError(f'unknown export format: {fmt}')
