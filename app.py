import streamlit as st
import io
import os
import base64
from datetime import date
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from num2words import num2words
from PIL import Image

# ── Register TTF fonts (Calibri supports ₹ and full Unicode) ─────────────────
_FONT_DIR = r'C:\Windows\Fonts'
_fonts_registered = False

def _ensure_fonts():
    global _fonts_registered
    if _fonts_registered:
        return
    try:
        pdfmetrics.registerFont(TTFont('Calibri',      os.path.join(_FONT_DIR, 'calibri.ttf')))
        pdfmetrics.registerFont(TTFont('Calibri-Bold', os.path.join(_FONT_DIR, 'calibrib.ttf')))
        _fonts_registered = True
    except Exception:
        # Fallback — Helvetica (no ₹)
        pass

_ensure_fonts()

# Font aliases so the drawing code stays readable
FONT_REG  = 'Calibri'      if _fonts_registered else FONT_REG
FONT_BOLD = 'Calibri-Bold' if _fonts_registered else FONT_BOLD

# ── Brand colours ─────────────────────────────────────────────────────────────
DARK_GREEN  = colors.HexColor('#0D2B1A')
BURGUNDY    = colors.HexColor('#5C1010')
OLIVE       = colors.HexColor('#7A9651')   # amount-badge olive (sampled from ref PDF)
GREY        = colors.HexColor('#888888')
LIGHT_GREY  = colors.HexColor('#DDDDDD')
MID_GREY    = colors.HexColor('#F4F4F4')
BLACK       = colors.black
WHITE       = colors.white

ASSETS_DIR = os.path.join(os.path.dirname(__file__), 'assets')
LOGO_PATH  = os.path.join(ASSETS_DIR, '1.png')

# ── Helpers ───────────────────────────────────────────────────────────────────

def indian_format(amount: float) -> str:
    """Return number formatted with Indian lakh/crore commas (no ₹, no decimals)."""
    s = str(int(amount))
    if len(s) <= 3:
        return s
    result = s[-3:]
    s = s[:-3]
    while len(s) > 2:
        result = s[-2:] + ',' + result
        s = s[:-2]
    if s:
        result = s + ',' + result
    return result

def fmt_currency(amount: float) -> str:
    return f"\u20b9{indian_format(amount)}.00"

def amount_to_words(amount: float) -> str:
    """Return 'Indian Rupee Sixty Thousand Only' style string."""
    try:
        # Use lang='en_IN' without to='currency' for clean number words
        w = num2words(int(amount), lang='en_IN')
        w = w.replace('-', ' ').replace(' and ', ' ')
        w = ' '.join(word.capitalize() for word in w.split())
        return f"Indian Rupee {w} Only"
    except Exception:
        w = num2words(int(amount), lang='en').replace('-', ' ').replace(' and ', ' ')
        w = ' '.join(word.capitalize() for word in w.split())
        return f"Indian Rupee {w} Only"

# ── PDF generation ─────────────────────────────────────────────────────────────

def draw_letter_spaced(c, text, x, y, font, size, spacing=2.5, align='left'):
    """Draw text with extra letter spacing; align='left'|'center'|'right'."""
    c.setFont(font, size)
    if align in ('center', 'right'):
        total = sum(c.stringWidth(ch, font, size) for ch in text) + spacing * (len(text) - 1)
        if align == 'center':
            x = x - total / 2
        else:
            x = x - total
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
        img = ImageReader(LOGO_PATH)
        c.drawImage(img, lb_x, lb_y, width=lb_w, height=lb_h, mask='auto')
    else:
        c.setFillColor(WHITE)
        c.setFont(FONT_BOLD, 34)
        c.drawCentredString(lb_x + lb_w / 2, lb_y + lb_h / 2 - 14, 'ah')

    # ── Company info ──────────────────────────────────────────────────────────
    ix = lb_x + lb_w + 22
    iy = ph - mg - 20

    c.setFillColor(BLACK)
    c.setFont(FONT_BOLD, 15)
    c.drawString(ix, iy, 'Ace House Media')

    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8.5)
    for i, line in enumerate(['Maharashtra', 'India', '91-7823896003', 'communications@acehousemedia.com']):
        c.drawString(ix, iy - 16 - i * 13, line)

    # ── Separator ─────────────────────────────────────────────────────────────
    sep_y = ph - mg - lb_h - 22
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(mg, sep_y, pw - mg, sep_y)

    # ── Title ─────────────────────────────────────────────────────────────────
    title_y = sep_y - 38
    c.setFillColor(BLACK)
    draw_letter_spaced(c, 'PAYMENT RECEIPT', pw / 2, title_y, FONT_REG, 12, spacing=3.5, align='center')

    # ── Amount badge ──────────────────────────────────────────────────────────
    bw, bh = 148, 68
    bx = pw - mg - bw
    by = title_y - 90

    c.setFillColor(OLIVE)
    c.roundRect(bx, by, bw, bh, 4, fill=1, stroke=0)

    c.setFillColor(WHITE)
    c.setFont(FONT_REG, 8.5)
    c.drawCentredString(bx + bw / 2, by + bh - 20, 'Amount Received')
    c.setFont(FONT_BOLD, 17)
    c.drawCentredString(bx + bw / 2, by + bh - 46, fmt_currency(data['amount_received']))

    # ── Fields ────────────────────────────────────────────────────────────────
    val_x   = mg + 135          # where bold values start
    right_x = bx - 18           # where field underlines end
    fy      = title_y - 28
    gap     = 34

    fields = [
        ('Payment Date',               data['payment_date'].strftime('%d/%m/%Y')),
        ('Reference Number',            data['reference_number']),
        ('Payment Mode',                data['payment_mode']),
        ('Amount Received In\nWords',   data['amount_words']),
    ]

    for label, value in fields:
        if '\n' in label:
            parts = label.split('\n')
            c.setFillColor(GREY)
            c.setFont(FONT_REG, 8.5)
            c.drawString(mg, fy + 6, parts[0])
            c.drawString(mg, fy - 6, parts[1])
        else:
            c.setFillColor(GREY)
            c.setFont(FONT_REG, 8.5)
            c.drawString(mg, fy, label)

        c.setFillColor(BLACK)
        c.setFont(FONT_BOLD, 8.5)
        c.drawString(val_x, fy, value)

        # underline
        c.setStrokeColor(LIGHT_GREY)
        c.setLineWidth(0.4)
        c.line(val_x, fy - 10, right_x, fy - 10)

        fy -= gap

    # ── Bottom section ────────────────────────────────────────────────────────
    bot_sep_y = fy - 20
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(mg, bot_sep_y, pw - mg, bot_sep_y)

    recv_y = bot_sep_y - 28
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8.5)
    c.drawString(mg, recv_y, 'Received From')

    c.setFillColor(BLACK)
    c.setFont(FONT_BOLD, 11)
    c.drawString(mg, recv_y - 18, data['client_name'])

    # Signature block
    sig_x  = pw - mg - 155
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8.5)
    c.drawString(sig_x, recv_y, 'Authorized Signature')
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(sig_x, recv_y - 32, sig_x + 155, recv_y - 32)

    # ── Footer ────────────────────────────────────────────────────────────────
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(mg, mg + 18, pw - mg, mg + 18)
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8)
    c.drawRightString(pw - mg, mg + 4, '1')


def draw_page2(c, pw, ph, mg, data):
    # ── "Payment for" title ───────────────────────────────────────────────────
    ty = ph - mg - 40
    c.setFillColor(BLACK)
    c.setFont(FONT_BOLD, 14)
    c.drawString(mg, ty, 'Payment for')

    # ── Table ─────────────────────────────────────────────────────────────────
    table_top = ty - 18
    rh = 28                          # row height
    full_w = pw - 2 * mg
    col_w = [full_w * p for p in (0.22, 0.26, 0.26, 0.26)]
    headers = ['Invoice Number', 'Invoice Date', 'Invoice Amount', 'Payment Amount']
    values  = [
        data['invoice_number'],
        data['invoice_date'].strftime('%d/%m/%Y'),
        fmt_currency(data['invoice_amount']),
        fmt_currency(data['amount_received']),
    ]

    # Header row background
    c.setFillColor(MID_GREY)
    c.rect(mg, table_top - rh, full_w, rh, fill=1, stroke=0)

    # Header text
    x = mg
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8.5)
    for header, w in zip(headers, col_w):
        c.drawString(x + 8, table_top - rh + 9, header)
        x += w

    # Data row
    data_y = table_top - 2 * rh
    c.setFillColor(WHITE)
    c.rect(mg, data_y, full_w, rh, fill=1, stroke=0)

    x = mg
    c.setFillColor(BLACK)
    c.setFont(FONT_REG, 8.5)
    for val, w in zip(values, col_w):
        c.drawString(x + 8, data_y + 9, val)
        x += w

    # Table border
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.5)
    c.rect(mg, data_y, full_w, 2 * rh, stroke=1, fill=0)
    c.line(mg, table_top - rh, mg + full_w, table_top - rh)   # header divider

    # ── Footer ────────────────────────────────────────────────────────────────
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.line(mg, mg + 18, pw - mg, mg + 18)
    c.setFillColor(GREY)
    c.setFont(FONT_REG, 8)
    c.drawRightString(pw - mg, mg + 4, '2')


def generate_pdf(data: dict) -> bytes:
    buf = io.BytesIO()
    pw, ph = A4
    mg = 42

    cv = canvas.Canvas(buf, pagesize=A4)
    draw_page1(cv, pw, ph, mg, data)
    cv.showPage()
    draw_page2(cv, pw, ph, mg, data)
    cv.showPage()
    cv.save()

    buf.seek(0)
    return buf.read()

# ── Streamlit UI ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title='Ace House Media — Receipt Generator',
    page_icon='🧾',
    layout='wide',
)

st.markdown("""
<style>
  /* sidebar background */
  section[data-testid="stSidebar"] { background-color: #0D2B1A; }
  section[data-testid="stSidebar"] * { color: #FFFFFF !important; }
  section[data-testid="stSidebar"] .stSelectbox label,
  section[data-testid="stSidebar"] .stTextInput label,
  section[data-testid="stSidebar"] .stDateInput label,
  section[data-testid="stSidebar"] .stNumberInput label { color: #ccddcc !important; font-size: 0.82rem; }

  /* header bar */
  .ah-header {
    background: #0D2B1A;
    color: white;
    padding: 18px 28px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    gap: 20px;
    margin-bottom: 24px;
  }
  .ah-header h1 { margin: 0; font-size: 1.4rem; font-weight: 700; }
  .ah-header p  { margin: 0; font-size: 0.82rem; opacity: 0.65; }

  /* download button */
  .stDownloadButton > button {
    background-color: #7A9651 !important;
    color: white !important;
    border: none !important;
    padding: 10px 28px !important;
    border-radius: 6px !important;
    font-weight: 600 !important;
    font-size: 0.95rem !important;
  }
  .stDownloadButton > button:hover { background-color: #5C7A3A !important; }
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
col_logo, col_title = st.columns([1, 6])
with col_logo:
    if os.path.exists(LOGO_PATH):
        st.image(LOGO_PATH, width=70)
with col_title:
    st.markdown("""
    <div style='padding-top:8px'>
      <span style='font-size:1.5rem;font-weight:700;color:#0D2B1A'>Ace House Media</span><br>
      <span style='font-size:0.85rem;color:#888'>Payment Receipt Generator</span>
    </div>
    """, unsafe_allow_html=True)

st.divider()

# ── Sidebar inputs ─────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## Receipt Details")
    st.markdown("---")

    doc_type = st.selectbox('Document Type', ['Payment Receipt', 'Invoice'])

    invoice_number = st.text_input('Invoice Number', value='Inv_kra')

    invoice_date = st.date_input('Invoice Date', value=date.today())

    payment_date = st.date_input('Payment Date', value=date.today())

    client_name = st.text_input('Client Name', value='Kraayonz Tattoo Studio')

    invoice_amount = st.number_input(
        'Total Invoice Amount (₹)', min_value=0.0, value=120000.0, step=1000.0, format='%.2f'
    )

    amount_received = st.number_input(
        'Amount Received (₹)', min_value=0.0, value=60000.0, step=1000.0, format='%.2f'
    )

    payment_mode = st.selectbox('Payment Mode', ['Cash', 'UPI', 'Bank Transfer', 'Cheque'])

    reference_number = st.text_input('Reference Number (optional)', value='')

    st.markdown("---")
    generate_btn = st.button('Generate PDF', use_container_width=True)

# ── Main panel: live preview ──────────────────────────────────────────────────
balance_due    = invoice_amount - amount_received
words          = amount_to_words(amount_received)

# Summary cards
c1, c2, c3 = st.columns(3)
c1.metric('Invoice Amount', fmt_currency(invoice_amount))
c2.metric('Amount Received', fmt_currency(amount_received))
c3.metric('Balance Due', fmt_currency(balance_due))

st.markdown(f"**Amount in words:** {words}")
st.divider()

# Build data dict
data = {
    'doc_type':         doc_type,
    'invoice_number':   invoice_number,
    'invoice_date':     invoice_date,
    'payment_date':     payment_date,
    'client_name':      client_name,
    'invoice_amount':   invoice_amount,
    'amount_received':  amount_received,
    'balance_due':      balance_due,
    'payment_mode':     payment_mode,
    'reference_number': reference_number,
    'amount_words':     words,
}

# Generate PDF on button click OR always for preview
pdf_bytes = generate_pdf(data)

# Download button
st.download_button(
    label='⬇  Download PDF',
    data=pdf_bytes,
    file_name=f"receipt_{invoice_number}_{payment_date.strftime('%Y%m%d')}.pdf",
    mime='application/pdf',
)

# Inline PDF preview
b64 = base64.b64encode(pdf_bytes).decode()
st.markdown("### Preview")
st.markdown(
    f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="750px" '
    f'style="border:1px solid #ddd;border-radius:6px"></iframe>',
    unsafe_allow_html=True,
)
