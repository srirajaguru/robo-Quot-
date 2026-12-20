import os
from fpdf import FPDF


WINDOWS_FONT_REGULAR = r"C:\Windows\Fonts\segoeui.ttf"
WINDOWS_FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"


def _setup_fonts(pdf: FPDF) -> tuple[str, str]:
    if os.path.exists(WINDOWS_FONT_REGULAR) and os.path.exists(WINDOWS_FONT_BOLD):
        pdf.add_font("AppFont", "", WINDOWS_FONT_REGULAR)
        pdf.add_font("AppFont", "B", WINDOWS_FONT_BOLD)
        return "AppFont", "₹"
    return "Helvetica", "Rs. "


def _safe_text(text: str, currency: str) -> str:
    val = str(text or "")
    if currency != "₹":
        val = val.replace("₹", "Rs. ")
    return val


def generate_quote_pdf(quote: dict, items: list[dict], settings: dict[str, str]) -> bytes:
    """Build a clean, text-header PDF quotation without GST or staff attribution."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    font_family, curr = _setup_fonts(pdf)

    def fmt_money(amount: float) -> str:
        return f"{curr}{float(amount or 0):,.2f}"

    company_name = settings.get("company_name") or "ROBO DIGITAL COMPUTERS"
    company_proprietor = settings.get("company_proprietor") or ""
    company_address = settings.get("company_address") or ""
    company_phone = settings.get("company_phone") or ""
    company_email = settings.get("company_email") or ""
    company_website = settings.get("company_website") or ""

    # Header Left: Clean Text Office Letterhead
    pdf.set_xy(10, 12)
    pdf.set_font(font_family, "B", 15)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(120, 6.5, _safe_text(company_name, curr), new_x="LEFT", new_y="NEXT")

    pdf.set_font(font_family, "", 8.8)
    pdf.set_text_color(71, 85, 105)
    if company_proprietor:
        pdf.cell(120, 4.5, _safe_text(company_proprietor, curr), new_x="LEFT", new_y="NEXT")
    if company_address:
        pdf.multi_cell(120, 4.3, _safe_text(company_address, curr), new_x="LEFT", new_y="NEXT")
    if company_phone:
        pdf.cell(120, 4.5, _safe_text(company_phone, curr), new_x="LEFT", new_y="NEXT")
    web_parts = []
    if company_email:
        web_parts.append(f"Email: {company_email}")
    if company_website:
        web_parts.append(f"Web: {company_website}")
    if web_parts:
        pdf.cell(120, 4.5, _safe_text(" | ".join(web_parts), curr), new_x="LEFT", new_y="NEXT")

    # Header Right: Quotation Meta
    pdf.set_xy(125, 12)
    pdf.set_font(font_family, "B", 15)
    pdf.set_text_color(30, 64, 175)
    pdf.cell(75, 7, "QUOTATION", align="R", new_x="LEFT", new_y="NEXT")

    pdf.set_x(125)
    pdf.set_font(font_family, "B", 10)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(75, 5, _safe_text(quote["quote_number"], curr), align="R", new_x="LEFT", new_y="NEXT")

    pdf.set_x(125)
    pdf.set_font(font_family, "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(75, 5, f"Date: {str(quote['created_at'])[:10]}", align="R", new_x="LEFT", new_y="NEXT")

    if quote.get("valid_until"):
        pdf.set_x(125)
        pdf.cell(75, 5, f"Valid Until: {quote['valid_until']}", align="R", new_x="LEFT", new_y="NEXT")

    top_after_header = max(pdf.get_y(), 38) + 4
    pdf.set_draw_color(15, 23, 42)
    pdf.set_line_width(0.5)
    pdf.line(10, top_after_header, 200, top_after_header)
    pdf.set_y(top_after_header + 5)

    # Customer Block
    pdf.set_font(font_family, "B", 8.5)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 4.5, "QUOTED TO", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font(font_family, "B", 11)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 5.5, _safe_text(quote["customer_name"], curr), new_x="LMARGIN", new_y="NEXT")

    pdf.set_font(font_family, "", 9.5)
    pdf.set_text_color(71, 85, 105)
    if quote.get("customer_company"):
        pdf.cell(0, 4.8, _safe_text(quote["customer_company"], curr), new_x="LMARGIN", new_y="NEXT")
    if quote.get("customer_address"):
        pdf.cell(0, 4.8, _safe_text(quote["customer_address"], curr), new_x="LMARGIN", new_y="NEXT")
    contact_parts = []
    if quote.get("customer_phone"):
        contact_parts.append(f"Phone: {quote['customer_phone']}")
    if quote.get("customer_email"):
        contact_parts.append(f"Email: {quote['customer_email']}")
    if contact_parts:
        pdf.cell(0, 4.8, _safe_text("  |  ".join(contact_parts), curr), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)

    col_widths = [9, 23, 74, 28, 15, 12, 29]
    headers = ["#", "Category", "Item & Material", "Price", "Disc", "Qty", "Total"]
    aligns = ["L", "L", "L", "R", "R", "R", "R"]

    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(203, 213, 225)
    pdf.set_line_width(0.25)
    pdf.set_font(font_family, "B", 8.5)
    pdf.set_text_color(51, 65, 85)

    for w, h, a in zip(col_widths, headers, aligns):
        pdf.cell(w, 7, h, border="TB", align=a, fill=True)
    pdf.ln()

    for idx, it in enumerate(items, start=1):
        start_x = pdf.get_x()
        start_y = pdf.get_y()

        item_title = _safe_text(it["product_name"], curr)
        item_mat = _safe_text(f"Material: {it['material']}", curr)

        pdf.set_xy(start_x + col_widths[0] + col_widths[1], start_y + 1.5)
        pdf.set_font(font_family, "B", 9)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(col_widths[2], 4.2, item_title)
        pdf.set_x(start_x + col_widths[0] + col_widths[1])
        pdf.set_font(font_family, "", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(col_widths[2], 3.8, item_mat)
        row_end_y = max(pdf.get_y() + 1.5, start_y + 9)

        if row_end_y > 275:
            pdf.add_page()
            start_y = pdf.get_y()
            pdf.set_xy(start_x + col_widths[0] + col_widths[1], start_y + 1.5)
            pdf.set_font(font_family, "B", 9)
            pdf.set_text_color(15, 23, 42)
            pdf.multi_cell(col_widths[2], 4.2, item_title)
            pdf.set_x(start_x + col_widths[0] + col_widths[1])
            pdf.set_font(font_family, "", 8)
            pdf.set_text_color(71, 85, 105)
            pdf.multi_cell(col_widths[2], 3.8, item_mat)
            row_end_y = max(pdf.get_y() + 1.5, start_y + 9)

        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(15, 23, 42)

        pdf.set_xy(start_x, start_y + 1.5)
        pdf.cell(col_widths[0], 5, str(idx), align="L")
        pdf.cell(col_widths[1], 5, _safe_text(it["category_name"], curr), align="L")

        pdf.set_xy(start_x + col_widths[0] + col_widths[1] + col_widths[2], start_y + 1.5)
        pdf.cell(col_widths[3], 5, fmt_money(it["unit_price"]), align="R")

        disc_pct = float(it.get("discount_percent") or 0)
        pdf.cell(col_widths[4], 5, f"{disc_pct:.1f}%" if disc_pct > 0 else "-", align="R")
        pdf.cell(col_widths[5], 5, str(it["quantity"]), align="R")

        pdf.set_font(font_family, "B", 9)
        pdf.cell(col_widths[6], 5, fmt_money(it["line_total"]), align="R")

        pdf.set_draw_color(226, 232, 240)
        pdf.line(10, row_end_y, 200, row_end_y)
        pdf.set_xy(10, row_end_y)

    pdf.ln(5)

    summary_y = pdf.get_y()
    if quote.get("notes"):
        pdf.set_xy(10, summary_y)
        pdf.set_font(font_family, "B", 8.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(100, 5, "NOTES & TERMS", new_x="LEFT", new_y="NEXT")
        pdf.set_font(font_family, "", 8.5)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(105, 4.3, _safe_text(quote["notes"], curr))

    notes_end_y = pdf.get_y()

    pdf.set_xy(120, summary_y)
    pdf.set_font(font_family, "", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(45, 6, "Subtotal", align="L")
    pdf.set_font(font_family, "B", 9.5)
    pdf.cell(35, 6, fmt_money(quote["subtotal"]), align="R", new_x="LEFT", new_y="NEXT")

    if float(quote.get("discount_amount") or 0) > 0:
        pdf.set_x(120)
        pdf.set_font(font_family, "", 9.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(45, 5.5, f"Extra Discount ({float(quote['discount_percent']):.1f}%)", align="L")
        pdf.cell(35, 5.5, f"-{fmt_money(quote['discount_amount'])}", align="R", new_x="LEFT", new_y="NEXT")

    pdf.set_x(120)
    pdf.set_draw_color(15, 23, 42)
    pdf.set_line_width(0.4)
    pdf.line(120, pdf.get_y() + 1, 200, pdf.get_y() + 1)
    pdf.set_y(pdf.get_y() + 2.5)
    pdf.set_x(120)
    pdf.set_font(font_family, "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(45, 7, "Grand Total", align="L")
    pdf.cell(35, 7, fmt_money(quote["total_amount"]), align="R")

    pdf.set_y(max(notes_end_y, pdf.get_y()) + 6)
    return bytes(pdf.output())
