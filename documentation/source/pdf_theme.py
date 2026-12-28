"""Reusable A4 PDF design system for ShopEase official documentation."""
from pathlib import Path
from fpdf import FPDF
from fpdf.fonts import FontFace

ROOT = Path(__file__).resolve().parents[2]
FONTS_DIR = ROOT / "backend" / "assets" / "fonts"

NAVY = (23, 54, 93)       # #17365D
TEAL = (15, 118, 110)     # #0F766E
BODY = (31, 41, 55)       # #1F2937
MUTED = (100, 116, 139)   # #64748B
LIGHT = (248, 250, 252)   # #F8FAFC
WHITE = (255, 255, 255)
BORDER = (203, 213, 225)


class ShopEaseDocPDF(FPDF):
    def __init__(self, doc_title: str, doc_code: str, version: str = "1.0"):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = doc_title
        self.doc_code = doc_code
        self.version = version
        self._is_cover = True

        self.set_margins(18, 22, 18)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_title(f"{doc_title} — Sri Sai Balaji Kirana and General Stores (ShopEase)")
        self.set_author("P. Sri Hasini (Sri Hasini Padakanti)")
        self.set_creator("ShopEase Academic Documentation Generator (fpdf2)")

        self.add_font("NotoSans", "", str(FONTS_DIR / "NotoSans-Regular.ttf"))
        self.add_font("NotoSans", "B", str(FONTS_DIR / "NotoSans-Bold.ttf"))
        self.add_font("NotoSansTelugu", "", str(FONTS_DIR / "NotoSansTelugu-Regular.ttf"))
        self.add_font("NotoSansTelugu", "B", str(FONTS_DIR / "NotoSansTelugu-Bold.ttf"))
        self.set_fallback_fonts(["NotoSansTelugu"], exact_match=True)

    def header(self):
        if self._is_cover or self.page_no() == 1:
            return
        self.set_y(9)
        self.set_font("NotoSans", "B", 8.5)
        self.set_text_color(*NAVY)
        self.cell(100, 5, "Sri Sai Balaji Kirana & General Stores — ShopEase", align="L")
        self.set_font("NotoSans", "", 8.5)
        self.set_text_color(*MUTED)
        self.cell(0, 5, self.doc_title, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*BORDER)
        self.line(18, 15.5, 192, 15.5)
        self.set_y(20)

    def footer(self):
        if self._is_cover or self.page_no() == 1:
            return
        self.set_y(-13)
        self.set_draw_color(*BORDER)
        self.line(18, self.get_y() - 1.5, 192, self.get_y() - 1.5)
        self.set_font("NotoSans", "", 8)
        self.set_text_color(*MUTED)
        self.cell(110, 5, f"{self.doc_code} | Version {self.version} | Academic Portfolio Demonstration", align="L")
        self.cell(0, 5, f"Page {self.page_no()}", align="R")

    def add_cover_page(self, subtitle: str, summary: str):
        self._is_cover = True
        self.add_page()
        # Top navy banner
        self.set_fill_color(*NAVY)
        self.rect(0, 0, 210, 74, "F")
        self.set_fill_color(*TEAL)
        self.rect(0, 74, 210, 4, "F")

        self.set_y(18)
        self.set_font("NotoSans", "B", 11)
        self.set_text_color(200, 225, 245)
        self.cell(0, 6, "ACADEMIC PORTFOLIO PROJECT DOCUMENTATION", new_x="LMARGIN", new_y="NEXT")
        self.ln(3)
        self.set_font("NotoSans", "B", 20)
        self.set_text_color(*WHITE)
        self.multi_cell(0, 9, "Sri Sai Balaji Kirana and General Stores\nShopEase E-Commerce Platform")
        self.ln(2)
        self.set_font("NotoSans", "", 11)
        self.set_text_color(215, 235, 248)
        self.cell(0, 6, "Bilingual (Telugu te-IN & English en-IN) Storefront, Admin & POS System", new_x="LMARGIN", new_y="NEXT")

        self.set_y(92)
        self.set_font("NotoSans", "B", 22)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 10, self.doc_title)
        self.ln(2)
        self.set_font("NotoSans", "B", 11.5)
        self.set_text_color(*TEAL)
        self.multi_cell(0, 6, subtitle)
        self.ln(4)
        self.set_font("NotoSans", "", 10)
        self.set_text_color(*BODY)
        self.multi_cell(0, 5.5, summary)

        # Metadata card
        self.set_y(165)
        self.set_fill_color(*LIGHT)
        self.set_draw_color(*BORDER)
        self.rect(18, 165, 174, 82, "DF")
        self.set_y(171)
        meta = [
            ("Developer", "P. Sri Hasini (Sri Hasini Padakanti)"),
            ("Institution", "B.V. Raju Institute of Technology (Autonomous)"),
            ("Department / Degree", "Computer Science and Engineering — B.Tech (Batch 2025–2029)"),
            ("Document ID & Version", f"{self.doc_code}  |  Version {self.version} (2026-12-28)"),
            ("Live Website (Vercel)", "https://sri-sai-balaji-ecommerce.vercel.app/"),
            ("Live Backend (Render)", "https://sri-sai-balaji-ecommerce.onrender.com/api/health"),
            ("Public Repository", "https://github.com/srihasinipadakanti5DK/sri-sai-balaji-ecommerce"),
            ("Project Scope", "Academic Demonstration & Portfolio (Non-Commercial, Rs. 0/month Free Tier)"),
        ]
        for k, v in meta:
            self.set_x(24)
            self.set_font("NotoSans", "B", 9)
            self.set_text_color(*NAVY)
            self.cell(48, 7.5, k + ":")
            self.set_font("NotoSans", "", 9)
            self.set_text_color(*BODY)
            self.cell(118, 7.5, v, new_x="LMARGIN", new_y="NEXT")

        self.set_y(258)
        self.set_font("NotoSans", "", 8.5)
        self.set_text_color(*MUTED)
        self.multi_cell(
            0, 4.5,
            "Academic Demonstration Notice: All catalog items, customer accounts, orders, and transactions in the hosted "
            "demonstration are synthetic. Real payments, external notifications, and physical deliveries are disabled.",
        )
        self._is_cover = False

    def render_toc_placeholder(self):
        self.add_page()
        self.set_font("NotoSans", "B", 16)
        self.set_text_color(*NAVY)
        self.cell(0, 9, "Table of Contents", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*TEAL)
        self.set_line_width(0.6)
        self.line(18, self.get_y() + 1, 65, self.get_y() + 1)
        self.set_line_width(0.2)
        self.ln(5)
        self._toc_entries = []
        self._toc_start_page = self.page_no()
        # Reserve space or insert TOC dynamically using insert_toc_placeholder
        # fpdf2 has built-in insert_toc_placeholder!

    def init_toc(self):
        self.add_page()
        self.set_font("NotoSans", "B", 16)
        self.set_text_color(*NAVY)
        self.cell(0, 9, "Table of Contents", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*TEAL)
        self.set_line_width(0.6)
        self.line(18, self.get_y() + 1, 65, self.get_y() + 1)
        self.set_line_width(0.2)
        self.ln(4)

        def _render_toc(pdf, outline):
            pdf.set_font("NotoSans", "", 9.5)
            for item in outline:
                link = pdf.add_link()
                pdf.set_link(link, page=item.page_number)
                indent = item.level * 6
                pdf.set_x(18 + indent)
                if item.level == 0:
                    pdf.set_font("NotoSans", "B", 9.5)
                    pdf.set_text_color(*NAVY)
                else:
                    pdf.set_font("NotoSans", "", 9)
                    pdf.set_text_color(*BODY)
                title = item.name
                if len(title) > 78:
                    title = title[:75] + "..."
                pdf.cell(154 - indent, 5.5, title, link=link)
                pdf.set_text_color(*MUTED)
                pdf.cell(20, 5.5, str(item.page_number), align="R", link=link, new_x="LMARGIN", new_y="NEXT")

        self.insert_toc_placeholder(_render_toc, pages=1)

    def h1(self, title: str, new_page: bool = False):
        if new_page:
            self.add_page()
        elif self.get_y() > 245:
            self.add_page()
        else:
            self.ln(4)
        self.start_section(title, level=0)
        self.set_font("NotoSans", "B", 13.5)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 7, title)
        self.set_draw_color(*TEAL)
        self.set_line_width(0.5)
        self.line(18, self.get_y() + 0.5, 192, self.get_y() + 0.5)
        self.set_line_width(0.2)
        self.ln(3)

    def h2(self, title: str):
        if self.get_y() > 255:
            self.add_page()
        else:
            self.ln(2.5)
        self.start_section(title, level=1)
        self.set_font("NotoSans", "B", 11)
        self.set_text_color(*TEAL)
        self.multi_cell(0, 6, title)
        self.ln(1)

    def p(self, text: str):
        self.set_font("NotoSans", "", 9.5)
        self.set_text_color(*BODY)
        self.multi_cell(0, 5.2, text)
        self.ln(1.8)

    def bullets(self, items: list[str]):
        self.set_font("NotoSans", "", 9.5)
        self.set_text_color(*BODY)
        for it in items:
            if self.get_y() > 272:
                self.add_page()
            self.set_x(22)
            self.cell(5, 5.2, "•")
            self.multi_cell(165, 5.2, it)
        self.ln(1.5)

    def callout(self, title: str, text: str):
        if self.get_y() > 250:
            self.add_page()
        y0 = self.get_y()
        self.set_fill_color(*LIGHT)
        self.set_draw_color(*TEAL)
        self.set_x(21)
        self.set_font("NotoSans", "B", 9.5)
        self.set_text_color(*NAVY)
        self.multi_cell(168, 5.2, title)
        self.set_x(21)
        self.set_font("NotoSans", "", 9)
        self.set_text_color(*BODY)
        self.multi_cell(168, 4.8, text)
        y1 = self.get_y() + 2
        self.set_line_width(0.8)
        self.line(18.5, y0, 18.5, y1)
        self.set_line_width(0.2)
        self.ln(3)

    def code_block(self, text: str):
        if self.get_y() > 240:
            self.add_page()
        self.set_fill_color(*LIGHT)
        self.set_draw_color(*BORDER)
        self.set_font("NotoSans", "", 8.2)
        self.set_text_color(*BODY)
        self.multi_cell(0, 4.4, text, border=1, fill=True)
        self.ln(2.5)

    def styled_table(self, headers: list[str], rows: list[list[str]], col_widths: list[int] | None = None):
        if self.get_y() > 245:
            self.add_page()
        self.set_font("NotoSans", "", 8.5)
        self.set_text_color(*BODY)
        headings_style = FontFace(emphasis="BOLD", color=WHITE, fill_color=NAVY)
        with self.table(
            col_widths=col_widths,
            headings_style=headings_style,
            borders_layout="HORIZONTAL_LINES",
            cell_fill_color=LIGHT,
            cell_fill_mode="ROWS",
            line_height=5.0,
            padding=(1.8, 2.2, 1.8, 2.2),
            repeat_headings=1,
        ) as table:
            hdr = table.row()
            for h in headers:
                hdr.cell(h)
            for r in rows:
                row = table.row()
                for c in r:
                    row.cell(str(c))
        self.ln(3)

    def add_diagram(self, img_path: Path, caption: str):
        if self.get_y() > 165:
            self.add_page()
        self.image(str(img_path), x=18, w=174)
        self.ln(2)
        self.set_font("NotoSans", "B", 8.5)
        self.set_text_color(*MUTED)
        self.multi_cell(0, 4.5, caption, align="C")
        self.ln(3)
