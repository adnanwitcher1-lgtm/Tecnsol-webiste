"""
Lead exports for the admin panel.

* build_excel(leads)  -> .xlsx bytes, one row per lead, every admission-form column.
* build_pdf(leads)    -> PDF bytes. Each lead is printed on the real TecNsol
                         Student Admission Form (core/static/core/pdf/
                         admission_form_template.pdf) with the data filled in
                         and the photo placed in the "Affix Photograph" box.
"""
from io import BytesIO
from pathlib import Path

from django.utils import timezone
from openpyxl import Workbook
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
EXCEL_COLUMNS = [
    ('Lead ID', 8, lambda l: l.pk),
    ('Submitted On', 17, lambda l: _fmt_dt(l.created_at)),
    ('Student Full Name', 24, lambda l: l.name),
    ("Father's Name", 24, lambda l: l.father_name),
    ('CNIC / B-Form Number', 21, lambda l: l.cnic),
    ('Date of Birth', 14, lambda l: _fmt_date(l.date_of_birth)),
    ('Gender', 10, lambda l: _choice(l, 'gender')),
    ('Contact Number', 17, lambda l: l.phone),
    ('Email Address', 30, lambda l: l.email),
    ('Home Address', 34, lambda l: l.home_address),
    ('City', 15, lambda l: l.city),
    ('Highest Qualification', 22, lambda l: l.highest_qualification),
    ('Guardian Name', 22, lambda l: l.guardian_name),
    ('Relationship with Student', 18, lambda l: l.guardian_relationship),
    ('Guardian Contact Number', 20, lambda l: l.guardian_phone),
    ('Course Enrolling For', 30, lambda l: l.course_label()),
    ('Service Applied On Website', 28, lambda l: l.service_needed.title if l.service_needed else ''),
    ('Preferred Batch Timing', 15, lambda l: _choice(l, 'batch_timing')),
    ('Mode of Class', 13, lambda l: _choice(l, 'class_mode')),
    ('Message', 50, lambda l: l.message),
    ('Status', 10, lambda l: 'Read' if l.is_read else 'New'),
]


def build_excel(leads):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Leads'

    head_fill = PatternFill('solid', start_color=BROWN.lstrip('#'))
    head_font = Font(bold=True, color='FFFFFF', name='Calibri', size=11)
    thin = Side(style='thin', color='D9C9A8')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    band = PatternFill('solid', start_color='FBF0DD')

    for col, (title, width, _) in enumerate(EXCEL_COLUMNS, start=1):
        c = ws.cell(row=1, column=col, value=title)
        c.fill, c.font, c.border = head_fill, head_font, border
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = 32

    for r, lead in enumerate(leads, start=2):
        for col, (_, _, getter) in enumerate(EXCEL_COLUMNS, start=1):
            value = getter(lead)
            c = ws.cell(row=r, column=col, value=value if value is not None else '')
            c.border = border
            c.alignment = Alignment(vertical='top', wrap_text=True)
            if r % 2 == 1:
                c.fill = band
            if isinstance(value, str) and value.isdigit():
                c.number_format = '@'          # keep leading zeros (03xx..., CNIC)
                c.value = str(value)

    ws.freeze_panes = 'D2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(EXCEL_COLUMNS))}{max(ws.max_row, 1)}'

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
        rows.append([Paragraph(_clean(v), small) for v in (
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
        writer.add_page(_form_page(lead))
        if message_pages and lead.message:
            for page in _message_page(lead).pages:
                writer.add_page(page)
    if not leads:
        for page in _summary_pdf([]).pages:
            writer.add_page(page)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
