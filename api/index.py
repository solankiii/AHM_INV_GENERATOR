"""
Ace House Media — Receipt Generator API
FastAPI backend, deployable on Vercel via Mangum adapter.
"""
import io
import os
import base64
from datetime import date, datetime
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from mangum import Mangum
from pydantic import BaseModel

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from num2words import num2words

# ── Paths ─────────────────────────────────────────────────────────────────────
# Works both locally (api/index.py → ../assets) and on Vercel (/var/task/assets)
BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(BASE_DIR, 'assets')
FONTS_DIR  = os.path.join(ASSETS_DIR, 'fonts')
LOGO_PATH  = os.path.join(ASSETS_DIR, '1.png')
PUBLIC_DIR = os.path.join(BASE_DIR, 'public')

# ── Font registration ──────────────────────────────────────────────────────────
def _register_fonts() -> tuple[str, str]:
    """Return (regular_font, bold_font) names. Tries Noto → Calibri → Helvetica."""
    candidates = [
        # Bundled Noto Sans (works everywhere, Apache 2.0)
        (os.path.join(FONTS_DIR, 'NotoSans-Regular.ttf'),
         os.path.join(FONTS_DIR, 'NotoSans-Bold.ttf'),
         'NotoSans', 'NotoSans-Bold'),
        # Windows Calibri fallback
        (r'C:\Windows\Fonts\calibri.ttf',
         r'C:\Windows\Fonts\calibrib.ttf',
         'Calibri', 'Calibri-Bold'),
        # Linux DejaVu fallback
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
         'DejaVuSans', 'DejaVuSans-Bold'),
    ]
    for reg_path, bold_path, reg_name, bold_name in candidates:
        if os.path.exists(reg_path) and os.path.exists(bold_path):
            try:
                pdfmetrics.registerFont(TTFont(reg_name,  reg_path))
                pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                return reg_name, bold_name
            except Exception:
                continue
    return 'Helvetica', 'Helvetica-Bold'  # last resort (no ₹ support)

FONT_REG, FONT_BOLD = _register_fonts()

# ── Brand colours ──────────────────────────────────────────────────────────────
DARK_GREEN = colors.HexColor('#0D2B1A')
OLIVE      = colors.HexColor('#7A9651')
GREY       = colors.HexColor('#888888')
LIGHT_GREY = colors.HexColor('#DDDDDD')
MID_GREY   = colors.HexColor('#F4F4F4')
BLACK      = colors.black
WHITE      = colors.white

# ── Helpers ────────────────────────────────────────────────────────────────────
def indian_format(amount: float) -> str:
    s = str(int(amount))
    if len(s) <= 3:
        return s
    result, rest = s[-3:], s[:-3]
    while len(rest) > 2:
        result, rest = rest[-2:] + ',' + result, rest[:-2]
    return (rest + ',' + result) if rest else result

def fmt_currency(amount: float) -> str:
    return f'\u20b9{indian_format(amount)}.00'

def amount_to_words(amount: float) -> str:
    try:
        w = num2words(int(amount), lang='en_IN')
        w = w.replace('-', ' ').replace(' and ', ' ')
        return 'Indian Rupee ' + ' '.join(w.split()).title() + ' Only'
    except Exception:
        w = num2words(int(amount), lang='en').replace('-', ' ')
        return 'Indian Rupee ' + ' '.join(w.split()).title() + ' Only'

# ── PDF drawing ────────────────────────────────────────────────────────────────
def _draw_letter_spaced(c, text, cx, y, font, size, spacing=3.0):
    """Draw text centred at cx with extra letter spacing."""
    c.setFont(font, size)
    total = sum(c.stringWidth(ch, font, size) for ch in text) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch in text:
        c.drawString(x, y, ch)
        x += c.stringWidth(ch, font, size) + spacing

def draw_page1(c, pw, ph, mg, data):
    # ── Logo block ────────────────────────────────────────────────────────────
    lb_w, lb_h = 155, 120
    lb_x, lb_y = mg, ph - mg - lb_h

    c.setFillColor(DARK_GREEN)
    c.roundRect(lb_x, lb_y, lb_w, lb_h, 4, fill=1, stroke=0)
    if os.path.exists(LOGO_PATH):
        c.drawImage(ImageReader(LOGO_PATH), lb_x, lb_y,
                    width=lb_w, height=lb_h, mask='auto')

    # ── Company info ──────────────────────────────────────────────────────────
    ix, iy = lb_x + lb_w + 22, ph - mg - 20
    c.setFillColor(BLACK)
    c.setFont(FONT_BOLD, 15)
    c.drawString(ix, iy, 'Ace House Media')
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8.5)
    for i, line in enumerate(['Maharashtra', 'India', '91-7823896003',
                               'communications@acehousemedia.com']):
        c.drawString(ix, iy - 16 - i * 13, line)

    # ── Separator ─────────────────────────────────────────────────────────────
    sep_y = ph - mg - lb_h - 22
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(mg, sep_y, pw - mg, sep_y)

    # ── Title ─────────────────────────────────────────────────────────────────
    title_y = sep_y - 38
    c.setFillColor(BLACK)
    _draw_letter_spaced(c, 'PAYMENT RECEIPT', pw / 2, title_y, FONT_REG, 12)

    # ── Amount badge ──────────────────────────────────────────────────────────
    bw, bh = 148, 68
    bx, by = pw - mg - bw, title_y - 90
    c.setFillColor(OLIVE)
    c.roundRect(bx, by, bw, bh, 4, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont(FONT_REG, 8.5)
    c.drawCentredString(bx + bw / 2, by + bh - 20, 'Amount Received')
    c.setFont(FONT_BOLD, 17)
    c.drawCentredString(bx + bw / 2, by + bh - 46, fmt_currency(data['amount_received']))

    # ── Fields ────────────────────────────────────────────────────────────────
    val_x, right_x = mg + 135, bx - 18
    fy, gap = title_y - 28, 34
    fields = [
        ('Payment Date',            data['payment_date']),
        ('Reference Number',        data['reference_number']),
        ('Payment Mode',            data['payment_mode']),
        ('Amount Received In\nWords', data['amount_words']),
    ]
    for label, value in fields:
        if '\n' in label:
            c.setFillColor(GREY); c.setFont(FONT_REG, 8.5)
            p1, p2 = label.split('\n')
            c.drawString(mg, fy + 6, p1)
            c.drawString(mg, fy - 6, p2)
        else:
            c.setFillColor(GREY); c.setFont(FONT_REG, 8.5)
            c.drawString(mg, fy, label)
        c.setFillColor(BLACK); c.setFont(FONT_BOLD, 8.5)
        c.drawString(val_x, fy, value)
        c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.4)
        c.line(val_x, fy - 10, right_x, fy - 10)
        fy -= gap

    # ── Bottom ────────────────────────────────────────────────────────────────
    bot_sep_y = fy - 20
    c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.6)
    c.line(mg, bot_sep_y, pw - mg, bot_sep_y)

    recv_y = bot_sep_y - 28
    c.setFillColor(GREY); c.setFont(FONT_REG, 8.5)
    c.drawString(mg, recv_y, 'Received From')
    c.setFillColor(BLACK); c.setFont(FONT_BOLD, 11)
    c.drawString(mg, recv_y - 18, data['client_name'])

    sig_x = pw - mg - 155
    c.setFillColor(GREY); c.setFont(FONT_REG, 8.5)
    c.drawString(sig_x, recv_y, 'Authorized Signature')
    c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.6)
    c.line(sig_x, recv_y - 32, sig_x + 155, recv_y - 32)

    c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.6)
    c.line(mg, mg + 18, pw - mg, mg + 18)
    c.setFillColor(GREY); c.setFont(FONT_REG, 8)
    c.drawRightString(pw - mg, mg + 4, '1')


def draw_page2(c, pw, ph, mg, data):
    ty = ph - mg - 40
    c.setFillColor(BLACK); c.setFont(FONT_BOLD, 14)
    c.drawString(mg, ty, 'Payment for')

    rh, full_w = 28, pw - 2 * mg
    col_w = [full_w * p for p in (0.22, 0.26, 0.26, 0.26)]
    headers = ['Invoice Number', 'Invoice Date', 'Invoice Amount', 'Payment Amount']
    values  = [data['invoice_number'], data['invoice_date'],
                fmt_currency(data['invoice_amount']), fmt_currency(data['amount_received'])]

    table_top = ty - 18
    c.setFillColor(MID_GREY)
    c.rect(mg, table_top - rh, full_w, rh, fill=1, stroke=0)

    x = mg
    c.setFillColor(GREY); c.setFont(FONT_REG, 8.5)
    for h, w in zip(headers, col_w):
        c.drawString(x + 8, table_top - rh + 9, h)
        x += w

    data_y = table_top - 2 * rh
    x = mg
    c.setFillColor(BLACK); c.setFont(FONT_REG, 8.5)
    for v, w in zip(values, col_w):
        c.drawString(x + 8, data_y + 9, v)
        x += w

    c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.5)
    c.rect(mg, data_y, full_w, 2 * rh, stroke=1, fill=0)
    c.line(mg, table_top - rh, mg + full_w, table_top - rh)

    c.setStrokeColor(LIGHT_GREY); c.setLineWidth(0.6)
    c.line(mg, mg + 18, pw - mg, mg + 18)
    c.setFillColor(GREY); c.setFont(FONT_REG, 8)
    c.drawRightString(pw - mg, mg + 4, '2')


def generate_pdf(data: dict) -> bytes:
    buf = io.BytesIO()
    pw, ph = A4
    cv = canvas.Canvas(buf, pagesize=A4)
    draw_page1(cv, pw, ph, 42, data)
    cv.showPage()
    draw_page2(cv, pw, ph, 42, data)
    cv.showPage()
    cv.save()
    return buf.getvalue()

# ── FastAPI app ────────────────────────────────────────────────────────────────
app = FastAPI(title='Ace House Media Receipt Generator')

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_methods=['*'],
    allow_headers=['*'],
)

class ReceiptRequest(BaseModel):
    invoice_number:  str
    invoice_date:    str       # ISO format YYYY-MM-DD
    payment_date:    str
    client_name:     str
    invoice_amount:  float
    amount_received: float
    payment_mode:    str
    reference_number: Optional[str] = ''

@app.get('/', response_class=HTMLResponse)
async def serve_ui():
    html_path = os.path.join(PUBLIC_DIR, 'index.html')
    if os.path.exists(html_path):
        with open(html_path, encoding='utf-8') as f:
            return HTMLResponse(f.read())
    return HTMLResponse('<h1>UI not found</h1>', status_code=404)

@app.get('/logo.png')
async def serve_logo():
    if os.path.exists(LOGO_PATH):
        return FileResponse(LOGO_PATH, media_type='image/png')
    return Response(status_code=404)

@app.post('/api/generate')
async def generate(req: ReceiptRequest):
    try:
        inv_date = datetime.strptime(req.invoice_date, '%Y-%m-%d').date()
        pmt_date = datetime.strptime(req.payment_date, '%Y-%m-%d').date()
    except ValueError:
        raise HTTPException(400, 'Invalid date format. Use YYYY-MM-DD.')

    data = {
        'invoice_number':   req.invoice_number or 'N/A',
        'invoice_date':     pmt_date.strftime('%d/%m/%Y'),   # formatted for PDF
        'payment_date':     pmt_date.strftime('%d/%m/%Y'),
        'client_name':      req.client_name,
        'invoice_amount':   req.invoice_amount,
        'amount_received':  req.amount_received,
        'payment_mode':     req.payment_mode,
        'reference_number': req.reference_number or '',
        'amount_words':     amount_to_words(req.amount_received),
    }

    pdf_bytes = generate_pdf(data)
    filename  = f"receipt_{req.invoice_number}_{pmt_date.strftime('%Y%m%d')}.pdf"

    return Response(
        content=pdf_bytes,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )

@app.get('/api/health')
async def health():
    return {'status': 'ok', 'font': FONT_REG}

# Vercel handler
handler = Mangum(app, lifespan='off')
