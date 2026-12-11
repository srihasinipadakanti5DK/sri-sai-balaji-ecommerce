"""Pure-Python A4 PDF generator for Sri Sai Balaji Kirana and General Stores invoices & receipts."""
from typing import Iterable, List, Optional, Tuple


def _pdf_escape(text: str) -> str:
    """Escape text for PDF Type1 Helvetica strings (ASCII-safe)."""
    safe = (
        str(text or "")
        .replace("\u20b9", "Rs. ")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\r", " ")
        .replace("\n", " ")
    )
    ascii_safe = safe.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int) -> List[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _build_pdf_bytes(page_streams: List[str]) -> bytes:
    """Assemble valid multi-page PDF 1.4 bytes from content streams."""
    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_regular_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    pages_placeholder_id = add_obj(b"")  # reserved for /Pages
    page_ids: List[int] = []

    for stream_text in page_streams:
        stream_bytes = stream_text.encode("latin-1", "replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_placeholder_id} 0 R "
                f"/MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = (
        f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_ids)} >>".encode("ascii")
    )
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode("ascii"))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = []
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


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
) -> bytes:
    """Render an A4 invoice or receipt PDF with automatic multi-page pagination."""
    pages: List[List[str]] = []
    cmds: List[str] = []
    y = 795

    def start_page():
        nonlocal cmds, y
        cmds = []
        pages.append(cmds)
        y = 795

    def text(x: int, y_pos: int, s: str, size: int = 10, bold: bool = False):
        font = "F2" if bold else "F1"
        cmds.append(f"BT /{font} {size} Tf {x} {y_pos} Td ({_pdf_escape(s)}) Tj ET")

    def hline(y_pos: int):
        cmds.append(f"0.6 w 45 {y_pos} m 550 {y_pos} l S")

    def ensure_space(needed: int):
        nonlocal y
        if y - needed < 65:
            start_page()
            text(45, y, f"{business_name}  |  {title}: {doc_number} (contd.)", size=9, bold=True)
            y -= 18
            hline(y)
            y -= 18

    start_page()
    text(45, y, business_name or "Sri Sai Balaji Kirana and General Stores", size=15, bold=True)
    y -= 16
    for addr_line in _wrap_text(business_address or "Medak, Telangana - 502110, India", 78):
        text(45, y, addr_line, size=9)
        y -= 12
    if business_contact:
        text(45, y, f"Contact: {business_contact}", size=9)
        y -= 12
    if gstin:
        text(45, y, f"GSTIN: {gstin}", size=9, bold=True)
        y -= 12

    y -= 4
    hline(y)
    y -= 18
    text(45, y, title.upper(), size=13, bold=True)
    text(350, y, f"No: {doc_number}", size=10, bold=True)
    y -= 15
    text(45, y, f"{reference_label}: {reference_value}", size=9)
    text(350, y, f"Date: {doc_date}", size=9)
    y -= 14

    for k, v in meta_lines:
        text(45, y, f"{k}: {v}", size=9)
        y -= 13

    cust_list = [c for c in customer_lines if str(c or "").strip()]
    if cust_list:
        y -= 4
        text(45, y, "Customer / Billing Details:", size=9, bold=True)
        y -= 13
        for cl in cust_list:
            for wl in _wrap_text(cl, 78):
                ensure_space(16)
                text(45, y, wl, size=9)
                y -= 12

    item_list = list(items)
    if item_list:
        y -= 6
        ensure_space(36)
        hline(y)
        y -= 14
        text(45, y, "Item", size=9, bold=True)
        text(310, y, "Qty", size=9, bold=True)
        text(370, y, "Rate", size=9, bold=True)
        text(465, y, "Amount", size=9, bold=True)
        y -= 8
        hline(y)
        y -= 14

        for it in item_list:
            name = str(it.get("name") or "Item")
            variant = str(it.get("variant") or "").strip()
            label = f"{name} ({variant})" if variant else name
            wrapped = _wrap_text(label, 42)
            ensure_space(14 * len(wrapped) + 6)
            text(45, y, wrapped[0], size=9)
            text(310, y, str(it.get("quantity", "")), size=9)
            text(370, y, f"Rs. {float(it.get('unit_price', 0)):.2f}", size=9)
            text(465, y, f"Rs. {float(it.get('line_total', 0)):.2f}", size=9)
            y -= 13
            for extra in wrapped[1:]:
                text(52, y, extra, size=8)
                y -= 11

    y -= 4
    ensure_space(24 + 14 * len(list(summary_lines)))
    hline(y)
    y -= 16
    for label, val in summary_lines:
        is_grand = "grand" in label.lower() or "total paid" in label.lower()
        text(320, y, f"{label}:", size=10 if is_grand else 9, bold=is_grand)
        text(465, y, val, size=10 if is_grand else 9, bold=is_grand)
        y -= 15 if is_grand else 13

    if footer_text:
        y -= 10
        ensure_space(28)
        hline(y)
        y -= 14
        for fl in _wrap_text(footer_text, 82):
            text(45, y, fl, size=8)
            y -= 11

    return _build_pdf_bytes(["\n".join(p) for p in pages])
