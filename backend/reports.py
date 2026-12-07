"""
backend/reports.py - generates a downloadable monthly financial summary
report PDF for Kiasi.
"""

from __future__ import annotations

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

TEAL = colors.HexColor("#0F3D3E")
CORAL = colors.HexColor("#C1443B")
EMERALD = colors.HexColor("#1F9D73")
LINE = colors.HexColor("#DCE6E3")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="KiasiTitle", fontSize=20, leading=24, textColor=TEAL, spaceAfter=4))
    styles.add(ParagraphStyle(name="KiasiSubtitle", fontSize=10, textColor=colors.grey, spaceAfter=14))
    styles.add(ParagraphStyle(name="SectionHeading", fontSize=13, leading=16, textColor=TEAL, spaceBefore=14, spaceAfter=6))
    styles.add(ParagraphStyle(name="BodyText2", fontSize=9.5, leading=14, textColor=colors.HexColor("#2A2A2A")))
    return styles


def generate_pdf_report(user: dict, ctx: dict, currency: str = "KSh") -> io.BytesIO:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, topMargin=18 * mm, bottomMargin=16 * mm, leftMargin=18 * mm, rightMargin=18 * mm,
        title=f"Financial Summary - {user['full_name']}",
    )
    styles = _styles()
    story = [
        Paragraph("Kiasi", styles["KiasiTitle"]),
        Paragraph(
            f"AI Personal Finance Management Agent &nbsp;|&nbsp; Report generated "
            f"{datetime.now().strftime('%d %B %Y, %H:%M')}", styles["KiasiSubtitle"],
        ),
    ]

    if not ctx.get("has_data"):
        story.append(Paragraph("No income or expenses have been recorded yet.", styles["BodyText2"]))
        doc.build(story)
        buf.seek(0)
        return buf

    info_table = Table(
        [["User", user["full_name"], "Months on record", str(ctx["n_months_history"])]],
        colWidths=[26 * mm, 90 * mm, 34 * mm, 30 * mm],
    )
    info_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.grey), ("TEXTCOLOR", (2, 0), (2, -1), colors.grey),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"), ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LINEBELOW", (0, -1), (-1, -1), 0.5, LINE),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Summary", styles["SectionHeading"]))
    summary_rows = [
        [f"Total recorded income", f"{currency} {ctx['total_income']:,.0f}"],
        [f"Total recorded expenses", f"{currency} {ctx['total_expense']:,.0f}"],
        ["Savings rate", f"{ctx['savings_rate']:.1f}%"],
        ["Average monthly income", f"{currency} {ctx['avg_monthly_income']:,.0f}"],
        ["Average monthly expenses", f"{currency} {ctx['avg_monthly_expense']:,.0f}"],
    ]
    summary_table = Table(summary_rows, colWidths=[60 * mm, 120 * mm])
    summary_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LINEBELOW", (0, 0), (-1, -2), 0.3, LINE),
    ]))
    story.append(summary_table)

    story.append(Paragraph("Spending by Category", styles["SectionHeading"]))
    cat_rows = [["Category", "Total", "% of spend", "Avg. transaction"]]
    for c in ctx["category_totals"]:
        cat_rows.append([
            c["category"], f"{currency} {c['total']:,.0f}", f"{c['percent_of_total']:.0f}%",
            f"{currency} {c['average']:,.0f}",
        ])
    cat_table = Table(cat_rows, colWidths=[55 * mm, 40 * mm, 35 * mm, 50 * mm])
    cat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F4")]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(cat_table)

    if ctx["budget_status"]:
        story.append(Paragraph("Budget Status", styles["SectionHeading"]))
        for b in ctx["budget_status"]:
            color = CORAL if b["status"] == "over" else (colors.HexColor("#B8862E") if b["status"] == "warning" else EMERALD)
            story.append(Paragraph(
                f"<font color='{color.hexval()}'><b>{b['category']}</b></font>: {currency} {b['spent']:,.0f} "
                f"of {currency} {b['limit']:,.0f} ({b['percent_used']:.0f}%, {b['status']})",
                styles["BodyText2"],
            ))

    if ctx["unusual_spending"]:
        story.append(Paragraph("Unusual Spending This Month", styles["SectionHeading"]))
        for u in ctx["unusual_spending"]:
            story.append(Paragraph(u["message"], styles["BodyText2"]))

    if ctx["large_transactions"]:
        story.append(Paragraph("Unusually Large Transactions", styles["SectionHeading"]))
        for t in ctx["large_transactions"][:5]:
            story.append(Paragraph(t["message"], styles["BodyText2"]))

    story.append(Paragraph("50/30/20 Guideline Comparison", styles["SectionHeading"]))
    split = ctx["fifty_thirty_twenty"]
    if split.get("available"):
        story.append(Paragraph(
            f"Needs: {split['needs_pct']:.0f}% (guideline ~50%) &middot; Wants: {split['wants_pct']:.0f}% "
            f"(guideline ~30%) &middot; Savings: {split['savings_pct']:.0f}% (guideline ~20%)",
            styles["BodyText2"],
        ))

    story.append(Paragraph("Forecast", styles["SectionHeading"]))
    forecast = ctx["expense_forecast"]
    story.append(Paragraph(forecast.get("explanation") or forecast.get("message", ""), styles["BodyText2"]))

    story.append(Paragraph("Recommendations", styles["SectionHeading"]))
    story.append(ListFlowable(
        [ListItem(Paragraph(p, styles["BodyText2"])) for p in ctx["savings_plan"]["priorities"]],
        bulletType="bullet", start="circle",
    ))

    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "This report is generated from a rule-based analysis of the income and expenses you recorded. "
        "All forecasts and projections are estimates based on historical patterns and are not guaranteed "
        "outcomes.", ParagraphStyle(name="Disclaimer", fontSize=8, textColor=colors.grey),
    ))

    doc.build(story)
    buf.seek(0)
    return buf
