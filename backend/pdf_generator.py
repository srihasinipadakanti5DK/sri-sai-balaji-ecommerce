"""Unicode A4 PDF generator (fpdf2 + HarfBuzz) for Sri Sai Balaji Kirana and General Stores."""
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from fpdf import FPDF

FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
_NOTO_LATIN_REG = FONTS_DIR / "NotoSans-Regular.ttf"
_NOTO_LATIN_BOLD = FONTS_DIR / "NotoSans-Bold.ttf"
_NOTO_TE_REG = FONTS_DIR / "NotoSansTelugu-Regular.ttf"
_NOTO_TE_BOLD = FONTS_DIR / "NotoSansTelugu-Bold.ttf"


def fonts_available() -> bool:
    return all(p.is_file() for p in (_NOTO_LATIN_REG, _NOTO_LATIN_BOLD, _NOTO_TE_REG, _NOTO_TE_BOLD))


class _ShopEasePDF(FPDF):
    def __init__(self, contd_header: str = "") -> None:
        super().__init__(orientation="P", unit="pt", format="A4")
        self.pdf_version = "1.4"
        self._contd_header = contd_header
        self.set_margins(45, 45, 45)
        self.set_auto_page_break(auto=True, margin=45)

    def header(self) -> None:
        if self.page_no() > 1 and self._contd_header:
            self.set_font("NotoSans", "B", 9)
            self.cell(0, 14, self._contd_header, new_x="LMARGIN", new_y="NEXT")
            y = self.get_y()
            self.line(45, y + 2, 550, y + 2)
            self.ln(8)


_LABELS = {
    "en-IN": {
        "contact": "Contact",
        "gstin": "GSTIN",
        "no": "No",
        "date": "Date",
        "customer_details": "Customer / Billing Details",
        "item": "Item",
        "qty": "Qty",
        "rate": "Rate",
        "amount": "Amount",
        "contd": "contd.",
    },
    "te-IN": {
        "contact": "సంప్రదింపు",
        "gstin": "GSTIN",
        "no": "నం.",
        "date": "తేదీ",
        "customer_details": "కస్టమర్ / బిల్లింగ్ వివరాలు",
        "item": "వస్తువు",
        "qty": "పరిమాణం",
        "rate": "ధర",
        "amount": "మొత్తం",
        "contd": "కొనసాగింపు",
    },
}


def render_document_pdf(
    *,
    title: str,
    business_name: str,
    business_address: str,
    business_contact: str = "",
    gstin: str = "",
    doc_number: str,
    doc_date: str,
    reference_label: str,
    reference_value: str,
    customer_lines: Iterable[str] = (),
    meta_lines: Iterable[Tuple[str, str]] = (),
    items: Iterable[dict] = (),
    summary_lines: Iterable[Tuple[str, str]] = (),
    footer_text: str = "",
    language: str = "en-IN",
) -> bytes:
    """Render a Unicode A4 invoice or receipt PDF with HarfBuzz Telugu & English shaping."""
    if not fonts_available():
        raise RuntimeError(f"Required Noto Sans / Noto Sans Telugu fonts missing in {FONTS_DIR}")

    lang = "te-IN" if str(language or "").strip().lower().startswith("te") else "en-IN"
    lbl = _LABELS[lang]

    safe_biz = business_name or (
        "శ్రీ సాయి బాలాజీ కిరాణా మరియు జనరల్ స్టోర్స్" if lang == "te-IN" else "Sri Sai Balaji Kirana and General Stores"
    )
    safe_addr = business_address or (
        "మెదక్, తెలంగాణ - 502110, భారతదేశం" if lang == "te-IN" else "Medak, Telangana - 502110, India"
    )
    contd_text = f"{safe_biz}  |  {title}: {doc_number} ({lbl['contd']})"

    pdf = _ShopEasePDF(contd_header=contd_text)
    pdf.add_font("NotoSans", "", str(_NOTO_LATIN_REG))
    pdf.add_font("NotoSans", "B", str(_NOTO_LATIN_BOLD))
    pdf.add_font("NotoSansTelugu", "", str(_NOTO_TE_REG))
    pdf.add_font("NotoSansTelugu", "B", str(_NOTO_TE_BOLD))
    pdf.set_fallback_fonts(["NotoSansTelugu"], exact_match=True)
    pdf.set_text_shaping(use_shaping_engine=True)

    pdf.add_page()
    pdf.set_draw_color(80, 80, 80)
    pdf.set_line_width(0.6)

    # Header block
    pdf.set_font("NotoSans", "B", 14)
    pdf.multi_cell(505, 19, safe_biz, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("NotoSans", "", 9)
    pdf.multi_cell(505, 13, safe_addr, new_x="LMARGIN", new_y="NEXT")
    if business_contact:
        pdf.cell(505, 13, f"{lbl['contact']}: {business_contact}", new_x="LMARGIN", new_y="NEXT")
    if gstin:
        pdf.set_font("NotoSans", "B", 9)
        pdf.cell(505, 13, f"{lbl['gstin']}: {gstin}", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    pdf.line(45, pdf.get_y(), 550, pdf.get_y())
    pdf.ln(8)

    # Document title & metadata
    y_title = pdf.get_y()
    pdf.set_font("NotoSans", "B", 12)
    pdf.set_xy(45, y_title)
    pdf.cell(300, 17, title.upper() if lang == "en-IN" else title)
    pdf.set_font("NotoSans", "B", 10)
    pdf.set_xy(350, y_title)
    pdf.cell(200, 17, f"{lbl['no']}: {doc_number}", align="R", new_x="LMARGIN", new_y="NEXT")

    y_ref = pdf.get_y()
    pdf.set_font("NotoSans", "", 9)
    pdf.set_xy(45, y_ref)
    pdf.cell(300, 14, f"{reference_label}: {reference_value}")
    pdf.set_xy(350, y_ref)
    pdf.cell(200, 14, f"{lbl['date']}: {doc_date}", align="R", new_x="LMARGIN", new_y="NEXT")

    for k, v in meta_lines:
        pdf.multi_cell(505, 13, f"{k}: {v}", new_x="LMARGIN", new_y="NEXT")

    cust_list = [str(c).strip() for c in customer_lines if str(c or "").strip()]
    if cust_list:
        pdf.ln(4)
        pdf.set_font("NotoSans", "B", 9)
        pdf.cell(505, 14, f"{lbl['customer_details']}:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("NotoSans", "", 9)
        for cl in cust_list:
            pdf.multi_cell(505, 13, cl, new_x="LMARGIN", new_y="NEXT")

    # Line items table
    item_list = list(items)
    if item_list:
        pdf.ln(6)
        pdf.line(45, pdf.get_y(), 550, pdf.get_y())
        pdf.ln(4)
        y_hdr = pdf.get_y()
        pdf.set_font("NotoSans", "B", 9)
        pdf.set_xy(45, y_hdr)
        pdf.cell(260, 15, lbl["item"])
        pdf.cell(55, 15, lbl["qty"], align="R")
        pdf.cell(90, 15, lbl["rate"], align="R")
        pdf.cell(100, 15, lbl["amount"], align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.line(45, pdf.get_y(), 550, pdf.get_y())
        pdf.ln(4)

        pdf.set_font("NotoSans", "", 9)
        for it in item_list:
            name = str(it.get("name") or lbl["item"])
            variant = str(it.get("variant") or "").strip()
            label = f"{name} ({variant})" if variant else name
            if pdf.get_y() > 745:
                pdf.add_page()
            y_row = pdf.get_y()
            pdf.set_xy(45, y_row)
            pdf.multi_cell(255, 13, label)
            y_after_name = pdf.get_y()

            pdf.set_xy(305, y_row)
            pdf.cell(55, 13, str(it.get("quantity", "")), align="R")
            pdf.cell(90, 13, f"₹{float(it.get('unit_price', 0)):.2f}", align="R")
            pdf.cell(100, 13, f"₹{float(it.get('line_total', 0)):.2f}", align="R")
            pdf.set_y(max(y_after_name, y_row + 15))

    # Totals summary
    summary_list = list(summary_lines)
    if pdf.get_y() + 24 + 16 * len(summary_list) > 780:
        pdf.add_page()
    pdf.ln(4)
    pdf.line(45, pdf.get_y(), 550, pdf.get_y())
    pdf.ln(6)
    for label, val in summary_list:
        low = label.lower()
        is_grand = "grand" in low or "total paid" in low or "మొత్తం" in label
        pdf.set_font("NotoSans", "B" if is_grand else "", 10 if is_grand else 9)
        y_sum = pdf.get_y()
        pdf.set_xy(280, y_sum)
        pdf.cell(170, 15 if is_grand else 13, f"{label}:", align="R")
        pdf.cell(100, 15 if is_grand else 13, str(val), align="R", new_x="LMARGIN", new_y="NEXT")

    if footer_text:
        pdf.ln(8)
        if pdf.get_y() > 750:
            pdf.add_page()
        pdf.line(45, pdf.get_y(), 550, pdf.get_y())
        pdf.ln(5)
        pdf.set_font("NotoSans", "", 8)
        pdf.multi_cell(505, 12, footer_text, new_x="LMARGIN", new_y="NEXT")

    raw = pdf.output()
    return bytes(raw)
