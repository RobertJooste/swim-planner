import pytest

import export
from export import PlanHeader, build_sections, default_filename, render_html, render_pdf, sheet_rows


def ex(amount='4x', distance='100m', description='Freestyle', rest='20s'):
    return {'amount': amount, 'distance': distance, 'description': description, 'rest_time': rest}


PLAN = [[ex('4x', '100m', 'Warm up')], [], [ex('2x', '200m', 'Main <b>set</b> & more'), ex('bad', '1m', 'Broken')]]


def header(**kw):
    base = dict(title='Tuesday', coach='Robert', group='Juniors', date='2026-12-11', pool='25m', notes='Line one\nLine two')
    base.update(kw)
    return PlanHeader(**base)


def test_header_fields_skip_blank_values():
    assert PlanHeader(coach='A', group='  ', date='').fields() == [('Coach', 'A')]
    assert [l for l, _ in header().fields()] == ['Coach', 'Group / swimmer', 'Date', 'Pool']


def test_build_sections_skips_empty_but_keeps_numbering():
    built = build_sections(PLAN)
    assert [s['name'] for s in built] == ['Section 1', 'Section 3']
    assert [s['total'] for s in built] == [400, 400]          # invalid line counts as 0


def test_sheet_rows_have_header_then_table_and_totals():
    rows = sheet_rows(header(), PLAN)
    labels = [r['Section'] for r in rows]
    assert labels[:6] == ['Title', 'Coach', 'Group / swimmer', 'Date', 'Pool', 'Notes']
    assert rows[0]['Amount'] == 'Tuesday'
    assert rows[6] == {k: '' for k in rows[6]}                 # blank separator
    assert 'Section 1 Total' in labels and 'Section 3 Total' in labels
    assert rows[-1] == {'Section': 'Total Distance', 'Amount': '', 'Distance': '800m', 'Description': '', 'Rest Time': ''}


def test_sheet_rows_without_header_details():
    rows = sheet_rows(PlanHeader(title=''), [[ex()]])
    assert rows[0]['Section'] == 'Section 1'                    # no header block, no leading blank row


def test_html_contains_details_totals_and_escapes_user_text():
    page = render_html(header(), PLAN)
    assert page.startswith('<!DOCTYPE html>') and '<title>Tuesday</title>' in page
    assert 'Robert' in page and 'Juniors' in page and '2026-12-11' in page
    assert 'Line one<br>' in page
    assert 'Section 1' in page and 'Section 2' not in page and 'Section 3' in page
    assert 'Total distance: 800m' in page
    assert '&lt;b&gt;set&lt;/b&gt; &amp; more' in page and '<b>set</b>' not in page
    assert render_html(header(title='<script>x</script>'), PLAN).count('<script>') == 0


def test_html_without_details_has_no_empty_blocks():
    page = render_html(PlanHeader(title=''), [[ex()]])
    assert 'class="meta"' not in page and '<div class="notes">' not in page
    assert '<h1>Training Plan</h1>' in page


def test_default_filename():
    assert default_filename(PlanHeader(title='Tuesday: big/set!'), 'PDF') == 'Tuesday_big_set.pdf'
    assert default_filename(PlanHeader(title='  '), 'Excel') == 'training_plan.xlsx'
    assert default_filename(PlanHeader(title='x'), 'HTML') == 'x.html'


@pytest.mark.skipif(not export.PDF_AVAILABLE, reason='fpdf2 not installed')
def test_pdf_is_written_and_survives_unicode(tmp_path):
    path = tmp_path / 'plan.pdf'
    render_pdf(header(title='Plan – ★ 4 × 100', notes='Ünïcode “quotes” and 日本'), PLAN, str(path))
    data = path.read_bytes()
    assert data.startswith(b'%PDF') and len(data) > 1000


@pytest.mark.skipif(not export.PDF_AVAILABLE, reason='fpdf2 not installed')
def test_pdf_many_sections_paginates(tmp_path):
    many = [[ex('1', '100m', f'Exercise {i}-{j}') for j in range(8)] for i in range(12)]
    path = tmp_path / 'long.pdf'
    render_pdf(header(), many, str(path))
    short = tmp_path / 'short.pdf'
    render_pdf(header(), many[:1], str(short))
    assert path.stat().st_size > short.stat().st_size * 2


def test_write_export_all_formats(tmp_path):
    for fmt in ('HTML', 'CSV'):
        out = tmp_path / ('plan' + export.EXTENSIONS[fmt])
        export.write_export(header(), PLAN, fmt, str(out))
        assert out.stat().st_size > 0
    assert 'Juniors' in (tmp_path / 'plan.html').read_text(encoding='utf-8')
    assert 'Section 1' in (tmp_path / 'plan.csv').read_text()
    with pytest.raises(ValueError):
        export.write_export(header(), PLAN, 'DOCX', str(tmp_path / 'x'))
