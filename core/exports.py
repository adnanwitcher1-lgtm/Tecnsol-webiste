"""
Lead exports for the admin panel.

* build_excel(leads)  -> .xlsx bytes, one row per lead, every admission-form column.
* build_pdf(leads)    -> PDF bytes. Each lead is printed on the real TecNsol
                         Student Admission Form (core/static/core/pdf/
                         admission_form_template.pdf) with the data filled in
                         and the photo placed in the "Affix Photograph" box.
"""
import logging
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TEMPLATE_PDF = Path(__file__).resolve().parent / 'static' / 'core' / 'pdf' / 'admission_form_template.pdf'
PAGE_H = 841.8898  # template height (A4), used to flip top-based coords

log = logging.getLogger(__name__)

BROWN = '#4A2F17'
GOLD = '#C9993A'


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _local(dt):
    return timezone.localtime(dt) if dt and timezone.is_aware(dt) else dt


def _fmt_dt(dt):
    dt = _local(dt)
    return dt.strftime('%d-%m-%Y %H:%M') if dt else ''


def _fmt_date(d):
    return d.strftime('%d / %m / %Y') if d else ''


def _clean(text):
    """Standard PDF fonts only cover Latin-1; swap anything else for '?'."""
    return str(text or '').replace('\r', ' ').replace('\n', ' ').encode('latin-1', 'replace').decode('latin-1')


def _choice(lead, field):
    return getattr(lead, f'get_{field}_display')() if getattr(lead, field) else ''


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------
def _xl_text(value):
    """Strip control characters Excel refuses; keep everything else as typed."""
    return ILLEGAL_CHARACTERS_RE.sub('', value) if isinstance(value, str) else value


def _naive(dt):
    dt = _local(dt)
    return dt.replace(tzinfo=None) if dt else None


# (group, header, width, getter, kind)   kind: text | datetime | date | status | wrap
EXCEL_COLUMNS = [
    ('LEAD', 'Lead ID', 9, lambda l: l.pk, 'text'),
    ('LEAD', 'Submitted On', 19, lambda l: _naive(l.created_at), 'datetime'),
    ('LEAD', 'Status', 10, lambda l: 'Read' if l.is_read else 'New', 'status'),
    ('LEAD', 'Lead Type', 13, lambda l: l.get_lead_type_display(), 'text'),
    ('PERSONAL INFORMATION', 'Student Full Name', 24, lambda l: l.name, 'text'),
    ('PERSONAL INFORMATION', "Father's Name", 24, lambda l: l.father_name, 'text'),
    ('PERSONAL INFORMATION', 'CNIC / B-Form No.', 21, lambda l: l.cnic, 'text'),
    ('PERSONAL INFORMATION', 'Date of Birth', 15, lambda l: l.date_of_birth, 'date'),
    ('PERSONAL INFORMATION', 'Gender', 10, lambda l: _choice(l, 'gender'), 'text'),
    ('PERSONAL INFORMATION', 'Contact Number', 17, lambda l: l.phone, 'text'),
    ('PERSONAL INFORMATION', 'Email Address', 30, lambda l: l.email, 'text'),
    ('PERSONAL INFORMATION', 'Home Address', 34, lambda l: l.home_address, 'wrap'),
    ('PERSONAL INFORMATION', 'City', 15, lambda l: l.city, 'text'),
    ('PERSONAL INFORMATION', 'Highest Qualification', 22, lambda l: l.highest_qualification, 'text'),
    ('GUARDIAN / EMERGENCY CONTACT', 'Guardian Name', 22, lambda l: l.guardian_name, 'text'),
    ('GUARDIAN / EMERGENCY CONTACT', 'Relationship', 15, lambda l: l.guardian_relationship, 'text'),
    ('GUARDIAN / EMERGENCY CONTACT', 'Guardian Contact No.', 20, lambda l: l.guardian_phone, 'text'),
    ('COURSE ENROLLMENT', 'Course Enrolling For', 30, lambda l: l.course_label(), 'text'),
    ('COURSE ENROLLMENT', 'Service Applied (Website)', 28, lambda l: l.service_needed.title if l.service_needed else '', 'text'),
    ('COURSE ENROLLMENT', 'Batch Timing', 14, lambda l: _choice(l, 'batch_timing'), 'text'),
    ('COURSE ENROLLMENT', 'Mode of Class', 14, lambda l: _choice(l, 'class_mode'), 'text'),
    ('MESSAGE', 'Message', 55, lambda l: l.message, 'wrap'),
]

GROUP_COLORS = {                      # band colour above each block of columns
    'LEAD': '7A1E2B', 'PERSONAL INFORMATION': '4A2F17',
    'GUARDIAN / EMERGENCY CONTACT': '8A5A1F', 'COURSE ENROLLMENT': '2F5D50', 'MESSAGE': '5A4A6A',
}
FONT = 'Calibri'


def _summary_sheet(wb, leads):
    ws = wb.create_sheet('Summary')
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 3
    ws.column_dimensions['B'].width = 38
    ws.column_dimensions['C'].width = 12
    ws['B2'] = 'Leads Summary'
    ws['B2'].font = Font(name=FONT, size=18, bold=True, color=BROWN.lstrip('#'))
    ws['B3'] = f'Generated {timezone.localtime().strftime("%d %b %Y, %H:%M")}'
    ws['B3'].font = Font(name=FONT, size=10, italic=True, color='7A6A4A')

    thin = Side(style='thin', color='D9C9A8')
    row = 5

    def block(title, items):
        nonlocal row
        for col, text in ((2, title), (3, 'Leads')):
            c = ws.cell(row=row, column=col, value=text)
            c.font = Font(name=FONT, bold=True, color='FFFFFF')
            c.fill = PatternFill('solid', start_color=BROWN.lstrip('#'))
            c.alignment = Alignment(horizontal='left' if col == 2 else 'center')
        row += 1
        for label, count in items:
            a = ws.cell(row=row, column=2, value=label or '(not given)')
            b = ws.cell(row=row, column=3, value=count)
            for c in (a, b):
                c.font = Font(name=FONT, size=10)
                c.border = Border(bottom=thin)
            b.alignment = Alignment(horizontal='center')
            row += 1
        row += 1

    block('Total', [('All leads in this file', len(leads))])
    block('By Course', Counter(l.course_label() for l in leads).most_common())
    block('By Batch Timing', Counter(_choice(l, 'batch_timing') for l in leads).most_common())
    block('By Mode of Class', Counter(_choice(l, 'class_mode') for l in leads).most_common())
    block('By City', Counter(l.city.strip().title() for l in leads).most_common(10))
    block('By Status', Counter('Read' if l.is_read else 'New' for l in leads).most_common())


def build_excel(leads):
    leads = list(leads)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Leads'
    ws.sheet_view.showGridLines = False

    ncols = len(EXCEL_COLUMNS)
    last_col = get_column_letter(ncols)
    thin = Side(style='thin', color='E3D5B8')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    band = PatternFill('solid', start_color='FBF4E6')

    # --- title block ---
    ws.merge_cells(f'A1:{last_col}1')
    ws['A1'] = 'TecNsol - Student Leads Report'
    ws['A1'].font = Font(name=FONT, size=18, bold=True, color='FFFFFF')
    ws['A1'].fill = PatternFill('solid', start_color=BROWN.lstrip('#'))
    ws['A1'].alignment = Alignment(vertical='center', indent=1)
    ws.row_dimensions[1].height = 34
    ws.merge_cells(f'A2:{last_col}2')
    ws['A2'] = (f'Total leads: {len(leads)}     |     '
                f'Generated: {timezone.localtime().strftime("%d %b %Y, %H:%M")}')
    ws['A2'].font = Font(name=FONT, size=10, italic=True, color='7A6A4A')
    ws['A2'].alignment = Alignment(vertical='center', indent=1)
    ws.row_dimensions[2].height = 20

    # --- group band (row 4) + headers (row 5) ---
    band_row, head_row, first_data = 4, 5, 6
    start = 1
    for i, (group, *_rest) in enumerate(EXCEL_COLUMNS, start=1):
        is_last = i == ncols or EXCEL_COLUMNS[i][0] != group
        if is_last:
            if i > start:
                ws.merge_cells(start_row=band_row, start_column=start, end_row=band_row, end_column=i)
            c = ws.cell(row=band_row, column=start, value=group)
            c.font = Font(name=FONT, size=9, bold=True, color='FFFFFF')
            c.alignment = Alignment(horizontal='center', vertical='center')
            for col in range(start, i + 1):
                ws.cell(row=band_row, column=col).fill = PatternFill('solid', start_color=GROUP_COLORS[group])
                ws.cell(row=band_row, column=col).border = Border(left=Side(style='thin', color='FFFFFF'))
            start = i + 1
    ws.row_dimensions[band_row].height = 18

    for col, (group, title, width, _g, _k) in enumerate(EXCEL_COLUMNS, start=1):
        c = ws.cell(row=head_row, column=col, value=title)
        c.font = Font(name=FONT, size=10, bold=True, color=BROWN.lstrip('#'))
        c.fill = PatternFill('solid', start_color='F3E2BF')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        c.border = Border(left=thin, right=thin, top=thin, bottom=Side(style='medium', color=GOLD.lstrip('#')))
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[head_row].height = 30

    # --- data ---
    for r, lead in enumerate(leads, start=first_data):
        for col, (_group, _title, _w, getter, kind) in enumerate(EXCEL_COLUMNS, start=1):
            value = _xl_text(getter(lead))
            c = ws.cell(row=r, column=col, value=value if value not in (None, '') else None)
            c.font = Font(name=FONT, size=10)
            c.border = border
            c.alignment = Alignment(vertical='top', wrap_text=(kind == 'wrap'),
                                    horizontal='center' if kind in ('date', 'datetime', 'status') else 'left')
            if (r - first_data) % 2 == 1:
                c.fill = band
            if kind == 'datetime':
                c.number_format = 'dd-mmm-yyyy hh:mm'
            elif kind == 'date':
                c.number_format = 'dd-mmm-yyyy'
            elif kind == 'status':
                new = value == 'New'
                c.font = Font(name=FONT, size=10, bold=True, color='9A5B00' if new else '2F6B3A')
                c.fill = PatternFill('solid', start_color='FFE9B8' if new else 'DDF0DD')
            elif isinstance(value, str):
                c.number_format = '@'            # keep leading zeros in phones / CNIC

    last_row = max(first_data + len(leads) - 1, head_row)
    ws.freeze_panes = ws.cell(row=first_data, column=5)          # header + first 3 columns stay visible
    ws.auto_filter.ref = f'A{head_row}:{last_col}{last_row}'

    # print setup
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f'{band_row}:{head_row}'
    ws.oddFooter.center.text = 'TecNsol | Technologies & Solutions  -  Page &P of &N'

    _summary_sheet(wb, leads)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------
# PDF: filled admission form
# --------------------------------------------------------------------------
# All coordinates are "top" values measured on the template (points from the
# top edge); _y() flips them for reportlab. (x, line_top) = where the field's
# underline sits; the value is written just above it.
TEXT_FIELDS = {
    # attr:                  (x,     line_top, max_width)
    'name':                  (53.0,  215.1, 470),
    'father_name':           (53.0,  242.8, 470),
    'cnic':                  (61.5,  270.6, 230),
    'dob':                   (299.6, 270.6, 230),
    'phone':                 (61.5,  330.4, 230),
    'email':                 (299.6, 330.4, 230),
    'home_address':          (53.0,  358.1, 470),
    'city':                  (61.5,  385.9, 230),
    'highest_qualification': (299.6, 385.9, 230),
    'guardian_name':         (61.5,  448.4, 230),
    'guardian_relationship': (299.6, 448.4, 230),
    'guardian_phone':        (53.0,  476.2, 470),
    'course_other':          (53.0,  584.7, 470),
}

# checkbox "[ ]" boxes: (x_left, x_right, text_top)
CHECKBOXES = {
    ('gender', 'male'):   (51.0, 58.5, 290.5),
    ('gender', 'female'): (90.5, 98.0, 290.5),
    ('gender', 'other'):  (140.6, 148.1, 290.5),
    ('course', 'video_editing'):          (51.0, 58.5, 530.8),
    ('course', 'freelancing'):            (124.1, 131.6, 530.8),
    ('course', 'social_media_marketing'): (191.1, 198.6, 530.8),
    ('course', 'digital_marketing'):      (304.6, 312.1, 530.8),
    ('course', 'shopify'):                (391.7, 399.2, 530.8),
    ('course', 'python'):                 (441.7, 449.2, 530.8),
    ('course', 'dmm_bundle'):             (489.7, 497.2, 530.8),
    ('course', 'other'):                  (205.1, 212.6, 544.8),
    ('batch', 'morning'):   (51.0, 58.5, 604.6),
    ('batch', 'afternoon'): (103.5, 111.1, 604.6),
    ('batch', 'evening'):   (162.6, 170.1, 604.6),
    ('mode', 'onsite'): (51.0, 58.5, 636.6),
    ('mode', 'online'): (100.0, 107.6, 636.6),
}

PHOTO_BOX = (465.9, 58.0, 543.3, 146.7)  # x0, top, x1, bottom (inside the gold frame)


def _y(top):
    return PAGE_H - top


def _draw_text(c, text, x, line_top, max_width, size=10.5):
    text = _clean(text)
    if not text:
        return
    font = 'Helvetica'
    while size > 6.5 and stringWidth(text, font, size) > max_width:
        size -= 0.5
    while len(text) > 1 and stringWidth(text, font, size) > max_width:
        text = text[:-4] + '...'
    c.setFillColor(colors.HexColor('#1B1B6B'))      # "pen" blue so filled data stands out
    c.setFont(font, size)
    c.drawString(x, _y(line_top - 4.0), text)


def _draw_tick(c, key):
    x0, x1, top = CHECKBOXES[key]
    c.setFillColor(colors.HexColor('#1B1B6B'))
    c.setFont('Helvetica-Bold', 10)
    c.drawCentredString((x0 + x1) / 2, _y(top + 7.4), 'X')


def _draw_photo(c, lead):
    if not lead.photo:
        return
    try:
        from PIL import Image, ImageOps
        with lead.photo.open('rb') as fh:
            img = ImageOps.exif_transpose(Image.open(fh)).convert('RGB')
        buf = BytesIO()
        img.save(buf, 'JPEG', quality=88)
        buf.seek(0)
        x0, top, x1, bottom = PHOTO_BOX
        c.drawImage(ImageReader(buf), x0, _y(bottom), width=x1 - x0, height=bottom - top,
                    preserveAspectRatio=True, anchor='c', mask=None)
    except Exception:
        pass   # a missing/corrupt photo must never break the export


def _overlay_page(lead):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(595.2756, PAGE_H))

    values = {
        'name': lead.name, 'father_name': lead.father_name, 'cnic': lead.cnic,
        'dob': _fmt_date(lead.date_of_birth), 'phone': lead.phone, 'email': lead.email,
        'home_address': lead.home_address, 'city': lead.city,
        'highest_qualification': lead.highest_qualification,
        'guardian_name': lead.guardian_name,
        'guardian_relationship': lead.guardian_relationship,
        'guardian_phone': lead.guardian_phone,
    }
    course_key, course_other = lead.resolved_course()
    values['course_other'] = course_other if course_key == 'other' else ''

    for attr, (x, line_top, width) in TEXT_FIELDS.items():
        _draw_text(c, values.get(attr, ''), x, line_top, width)

    for group, value in (('gender', lead.gender), ('course', course_key),
                         ('batch', lead.batch_timing), ('mode', lead.class_mode)):
        if (group, value) in CHECKBOXES:
            _draw_tick(c, (group, value))

    _draw_photo(c, lead)

    # tiny reference line in the top margin (not part of the printed form)
    c.setFillColor(colors.HexColor('#9A8A6A'))
    c.setFont('Helvetica', 7)
    c.drawString(51, _y(30), f'Lead #{lead.pk}  |  Submitted: {_fmt_dt(lead.created_at)}')
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def _form_page(lead):
    page = PdfReader(str(TEMPLATE_PDF)).pages[0]      # fresh copy per lead
    page.merge_page(_overlay_page(lead))
    return page


# --------------------------------------------------------------------------
# PDF: summary table + message page
# --------------------------------------------------------------------------
def _summary_pdf(leads):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                            topMargin=28, bottomMargin=28, title='TecNsol Leads')
    small = ParagraphStyle('s', fontName='Helvetica', fontSize=7.5, leading=9)
    head = ParagraphStyle('h', parent=small, fontName='Helvetica-Bold', textColor=colors.white)
    title = ParagraphStyle('t', fontName='Helvetica-Bold', fontSize=15, leading=22, textColor=colors.HexColor(BROWN))

    rows = [[Paragraph(h, head) for h in
             ('#', 'Date', 'Student', 'Phone', 'Email', 'Course', 'Batch', 'Mode', 'City', 'Message')]]
    for i, l in enumerate(leads, start=1):
        msg = _clean(l.message)
        rows.append([Paragraph(escape(_clean(v)), small) for v in (
            i, _fmt_dt(l.created_at), l.name, l.phone, l.email, l.course_label(),
            _choice(l, 'batch_timing'), _choice(l, 'class_mode'), l.city,
            msg[:160] + ('...' if len(msg) > 160 else ''))])

    widths = [20, 62, 80, 66, 112, 92, 46, 42, 50, 212]
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(BROWN)),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FBF0DD')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#D9C9A8')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    doc.build([
        Paragraph('TecNsol - Leads Summary', title),
        Paragraph(f'Total leads: {len(leads)} &nbsp;|&nbsp; Generated: '
                  f'{timezone.localtime().strftime("%d-%m-%Y %H:%M")}', small),
        Spacer(1, 8), table,
    ])
    buf.seek(0)
    return PdfReader(buf)


def _message_page(lead):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setFillColor(colors.HexColor(BROWN))
    c.rect(40, h - 80, w - 80, 34, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont('Helvetica-Bold', 13)
    c.drawString(52, h - 68, f'Inquiry Details  -  Lead #{lead.pk}')
    c.setFillColor(colors.black)
    c.setFont('Helvetica', 10)
    y = h - 110
    for label, value in (('Name', lead.name), ('Email', lead.email), ('Phone', lead.phone),
                         ('Service applied', lead.service_needed.title if lead.service_needed else 'General inquiry'),
                         ('Submitted', _fmt_dt(lead.created_at))):
        c.setFont('Helvetica-Bold', 10)
        c.drawString(52, y, f'{label}:')
        c.setFont('Helvetica', 10)
        c.drawString(150, y, _clean(value))
        y -= 17
    y -= 8
    c.setFont('Helvetica-Bold', 10)
    c.drawString(52, y, 'Message:')
    y -= 16
    c.setFont('Helvetica', 10)
    from reportlab.lib.utils import simpleSplit
    for para in _clean_lines(lead.message):
        for line in simpleSplit(para, 'Helvetica', 10, w - 104) or ['']:
            if y < 60:
                c.showPage()
                c.setFont('Helvetica', 10)
                y = h - 60
            c.drawString(52, y, line)
            y -= 14
    c.save()
    buf.seek(0)
    return PdfReader(buf)


def _clean_lines(text):
    return [_clean(p) for p in str(text or '').replace('\r', '').split('\n')]


def _error_page(lead):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont('Helvetica-Bold', 12)
    c.drawString(50, 780, f'Lead #{lead.pk} - {_clean(lead.name)}')
    c.setFont('Helvetica', 10)
    c.drawString(50, 760, 'This record could not be printed on the form. Please open it in the admin panel.')
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def build_pdf(leads, summary=True, message_pages=False):
    """
    leads: list/queryset of ContactMessage.
    summary=True        -> a leads-summary table is added in front (bulk export).
    message_pages=True  -> each lead's form is followed by its message page (single download).
    """
    leads = list(leads)
    writer = PdfWriter()
    if summary and len(leads) > 1:
        for page in _summary_pdf(leads).pages:
            writer.add_page(page)
    for lead in leads:
        try:
            writer.add_page(_form_page(lead))
        except Exception:                      # one bad record must not kill the whole file
            log.exception('Could not render admission form for lead %s', lead.pk)
            writer.add_page(_error_page(lead))
        if message_pages and lead.message:
            for page in _message_page(lead).pages:
                writer.add_page(page)
    if not leads:
        for page in _summary_pdf([]).pages:
            writer.add_page(page)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
