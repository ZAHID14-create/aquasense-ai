"""Source-specific multi-page PDF Water Quality Report generator using ReportLab."""

from datetime import datetime, timezone
from io import BytesIO
import math
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager
from app.services.purification.recommendation_service import PurificationRecommendationService
from app.utils.validators import extract_unit_from_column, format_parameter_display_name


NAVY = colors.HexColor("#0f294a")
SLATE_BG = colors.HexColor("#f1f5f9")
WARN_BG = colors.HexColor("#fffbeb")
WARN_BORDER = colors.HexColor("#fde68a")
BORDER = colors.HexColor("#cbd5e1")
GREEN = colors.HexColor("#15803d")
RED = colors.HexColor("#b91c1c")
AMBER = colors.HexColor("#b45309")
GREY = colors.HexColor("#475569")


def _status_color_hex(status: str) -> str:
    s = status.lower()
    if "meets" in s or ("suitable" in s and "unsuitable" not in s):
        return "#15803d"
    if "exceeds" in s or "unsuitable" in s:
        return "#b91c1c"
    if "insufficient" in s or "not configured" in s:
        return "#475569"
    return "#b45309"


def _format_measured_value(value: float) -> str:
    """Format numeric measurements consistently while preserving genuine zeros and trace precision."""
    if value == 0:
        return "0"
    if float(value).is_integer():
        return f"{int(value):,}"
    abs_v = abs(value)
    if abs_v < 1.0:
        formatted = f"{value:,.4f}"
    elif abs_v < 100.0:
        formatted = f"{value:,.3f}"
    else:
        formatted = f"{value:,.2f}"
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return formatted


def _make_chrome_drawer(footer_text: str):
    def _draw_page_chrome(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GREY)
        canvas.drawString(16 * mm, 11 * mm, footer_text)
        canvas.drawRightString(A4[0] - 16 * mm, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()

    return _draw_page_chrome


class WaterQualityPDFReportService:
    """Generates separate source-specific Water Quality (A-E) and Water Purification (A-H) PDF reports."""

    METHODOLOGY_VERSION = "AquaSense-Engine-v2.0 (BIS IS 10500:2012 / FAO 29 / CPCB)"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self.assessment_engine = WaterQualityAssessmentEngine(data_manager)

    @staticmethod
    def _build_styles() -> Dict[str, ParagraphStyle]:
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "AquaTitle",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=colors.white,
            spaceAfter=2,
        )
        subtitle_style = ParagraphStyle(
            "AquaSub",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#dbeafe"),
        )
        section_style = ParagraphStyle(
            "AquaSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=5,
            keepWithNext=True,
        )
        cell_style = ParagraphStyle(
            "AquaCell",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.2,
            leading=11,
            textColor=colors.HexColor("#0f172a"),
        )
        cell_bold = ParagraphStyle(
            "AquaCellBold",
            parent=cell_style,
            fontName="Helvetica-Bold",
        )
        notice_style = ParagraphStyle(
            "AquaNotice",
            parent=cell_style,
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#78350f"),
        )
        return {
            "title": title_style,
            "subtitle": subtitle_style,
            "section": section_style,
            "cell": cell_style,
            "cell_bold": cell_bold,
            "notice": notice_style,
        }

    def _append_common_sections_a_to_d(
        self,
        story: List[Any],
        st: Dict[str, ParagraphStyle],
        usable_w: float,
        banner_title: str,
        source_id: str,
        src: Dict[str, Any],
        obs: Dict[str, Any],
        assessment: Dict[str, Any],
    ) -> None:
        title_style = st["title"]
        subtitle_style = st["subtitle"]
        section_style = st["section"]
        cell_style = st["cell"]
        cell_bold = st["cell_bold"]
        notice_style = st["notice"]
        measurements: Dict[str, Any] = obs.get("measurements", {})

        # Banner
        banner_tbl = Table(
            [[
                [
                    Paragraph(escape(banner_title), title_style),
                    Paragraph(
                        f"District: {escape(str(src.get('district') or 'Not Available'))} | "
                        f"Water Type: {escape(str(src.get('water_type') or 'Not Available'))} | "
                        f"Source ID: {escape(source_id)}",
                        subtitle_style,
                    ),
                ]
            ]],
            colWidths=[usable_w],
        )
        banner_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), NAVY),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ]))
        story.append(banner_tbl)
        story.append(Spacer(1, 6))

        # A. Source Details
        story.append(Paragraph("A. Source Details", section_style))
        river_val = src.get("river") or obs.get("river") or "Not Available"
        local_river_val = src.get("local_river") or obs.get("local_river") or "Not Available"
        source_rows = [
            ["Station / Source Name", str(src.get("station") or "Not Available"), "District", str(src.get("district") or "Not Available")],
            ["State", str(src.get("state") or obs.get("state") or "Not Available"), "Village", str(src.get("village") or obs.get("village") or "Not Available")],
            ["Block / Taluk", str(src.get("block") or obs.get("block") or "Not Available"), "Tehsil", str(src.get("tehsil") or obs.get("tehsil") or "Not Available")],
            ["Latitude", str(src.get("latitude") if src.get("latitude") is not None else "Not Available"), "Longitude", str(src.get("longitude") if src.get("longitude") is not None else "Not Available")],
            ["Source Agency", str(src.get("source_agency") or "Not Available"), "Water Source Type", str(src.get("water_type") or "Not Available")],
            ["River / Local River", f"{river_val} / {local_river_val}", "Source Identifier", source_id],
        ]
        src_tbl_data = [
            [
                Paragraph(escape(r[0]), cell_bold),
                Paragraph(escape(r[1]), cell_style),
                Paragraph(escape(r[2]), cell_bold),
                Paragraph(escape(r[3]), cell_style),
            ]
            for r in source_rows
        ]
        src_tbl = Table(src_tbl_data, colWidths=[38 * mm, 51 * mm, 38 * mm, 51 * mm], splitByRow=1)
        src_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (0, -1), SLATE_BG),
            ("BACKGROUND", (2, 0), (2, -1), SLATE_BG),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(src_tbl)

        # B. Water Parameters (ONLY actually recorded measurements; missing values excluded)
        story.append(Paragraph("B. Water Parameters", section_style))
        recorded_params: List[tuple[str, float]] = []
        for col_name, raw_val in measurements.items():
            if raw_val is None or isinstance(raw_val, bool):
                continue
            try:
                num_val = float(raw_val)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(num_val):
                continue
            recorded_params.append((str(col_name), num_val))

        if not recorded_params:
            story.append(
                Paragraph(
                    escape(
                        "No measured water-quality parameters are recorded for this water source in the active dataset. "
                        "Missing measurements are omitted and never substituted with zero."
                    ),
                    cell_style,
                )
            )
        else:
            story.append(
                Paragraph(
                    escape(
                        f"Showing {len(recorded_params)} recorded water-quality parameter(s) for this source. "
                        "Missing or unrecorded parameters are excluded; genuine zero readings are preserved."
                    ),
                    cell_style,
                )
            )
            story.append(Spacer(1, 4))
            param_rows: List[List[Any]] = [[
                Paragraph("<font color='#ffffff'><b>Water Quality Parameter</b></font>", cell_bold),
                Paragraph("<font color='#ffffff'><b>Recorded Value</b></font>", cell_bold),
            ]]
            dyn_units: Dict[str, str] = {}
            if getattr(self.data_manager, "store", None) is not None:
                for col_info in self.data_manager.store.list_dynamic_columns("water_quality"):
                    if col_info.get("unit"):
                        dyn_units[str(col_info["column_name"])] = str(col_info["unit"])

            for col_name, num_val in recorded_params:
                display_name = format_parameter_display_name(col_name)
                unit = extract_unit_from_column(col_name) or dyn_units.get(col_name)
                if unit and "(" not in display_name:
                    param_label = f"{display_name} ({unit})"
                else:
                    param_label = display_name

                val_str = _format_measured_value(num_val)
                if col_name == "Electric Conductivity (I 1/4 S/cm)":
                    val_disp = f"{val_str} µS/cm"
                elif unit and "raw header" not in unit and "flagged" not in unit:
                    val_disp = f"{val_str} {unit}"
                elif unit and "flagged" in unit:
                    val_disp = f"{val_str} (header unit: mS/cm; review needed)"
                else:
                    val_disp = val_str

                param_rows.append([
                    Paragraph(escape(param_label), cell_style),
                    Paragraph(escape(val_disp), cell_bold),
                ])

            param_tbl = Table(param_rows, colWidths=[118 * mm, 60 * mm], repeatRows=1, splitByRow=1)
            param_tbl.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(param_tbl)

        # C. Water-Quality Assessment
        story.append(Paragraph("C. Water-Quality Assessment", section_style))
        pi = assessment.get("purity_and_impurity") or {}
        if pi.get("score_status") == "Computed":
            score_text = f"{pi['water_quality_score']} / 100"
            purity_text = f"{pi['purity_pct']}% (Purity Indicator)"
            impurity_text = f"{pi['impurity_pct']}% (Impurity Indicator)"
        else:
            score_text = "Insufficient Data"
            purity_text = "Insufficient Data"
            impurity_text = "Insufficient Data"
        crit_pct = f"{pi['criteria_passed_pct']}%" if pi.get("criteria_passed_pct") is not None else "Insufficient Data"

        methodology_text = (
            f"1) Severity-Weighted Screening Score: {pi.get('scoring_method_note', '')} "
            f"2) Applicable Criteria Passed: {pi.get('criteria_pass_note', '')} "
            "Neither measure is a laboratory-certified measurement of actual chemical or microbiological water purity."
        )
        if pi.get("critical_exceedance_capped"):
            methodology_text += " Note: Score capped at 49.0 due to a critical health or microbiological exceedance."

        pi_rows = [
            [
                Paragraph("Water-Quality Score (0–100)", cell_bold),
                Paragraph(escape(score_text), cell_style),
                Paragraph("Applicable Criteria Passed", cell_bold),
                Paragraph(
                    escape(
                        f"{crit_pct} ({pi.get('passed_count', 0)} passed / "
                        f"{pi.get('failed_count', 0)} failed / {pi.get('unassessed_count', 0)} unassessed)"
                    ),
                    cell_style,
                ),
            ],
            [
                Paragraph("Purity Indicator", cell_bold),
                Paragraph(f"<font color='#15803d'><b>{escape(purity_text)}</b></font>", cell_style),
                Paragraph("Impurity Indicator", cell_bold),
                Paragraph(f"<font color='#b91c1c'><b>{escape(impurity_text)}</b></font>", cell_style),
            ],
            [
                Paragraph("Scoring Methodology &amp; Scope", cell_bold),
                Paragraph(escape(methodology_text), cell_style),
                "",
                "",
            ],
        ]
        pi_tbl = Table(pi_rows, colWidths=[42 * mm, 47 * mm, 42 * mm, 47 * mm], splitByRow=1)
        pi_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (0, -1), SLATE_BG),
            ("BACKGROUND", (2, 0), (2, 1), SLATE_BG),
            ("SPAN", (1, 2), (3, 2)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(pi_tbl)

        # D. Water Suitability
        story.append(Paragraph("D. Water Suitability", section_style))
        cat_rows: List[List[Any]] = [[
            Paragraph("<font color='#ffffff'><b>Water-Use Category</b></font>", cell_bold),
            Paragraph("<font color='#ffffff'><b>Status</b></font>", cell_bold),
            Paragraph("<font color='#ffffff'><b>Assessed / Coverage</b></font>", cell_bold),
            Paragraph("<font color='#ffffff'><b>Failed, Missing &amp; Limitations</b></font>", cell_bold),
        ]]
        for key in ("drinking_water", "domestic_non_drinking", "agricultural_irrigation", "aquatic_life"):
            c = assessment["categories"].get(key)
            if not c:
                continue
            raw_status = str(c["assessment_status"])
            display_status = "Insufficient Data" if raw_status == "Insufficient data" else raw_status
            col_hex = _status_color_hex(raw_status)

            details_parts: List[str] = []
            if c.get("exceeded_parameters"):
                details_parts.append(f"Failed: {', '.join(c['exceeded_parameters'])}.")
            missing_params = [
                e["standard_parameter"] for e in c.get("parameter_evaluations", []) if e.get("status") == "Missing measurement"
            ]
            unassessed_total = int(c.get("missing_measurements", 0)) + int(c.get("unconfigured_criteria", 0))
            if missing_params:
                preview = ", ".join(missing_params[:6])
                extra = f" (+{len(missing_params) - 6} more)" if len(missing_params) > 6 else ""
                details_parts.append(f"Missing/unassessed ({unassessed_total}): {preview}{extra}.")
            elif unassessed_total > 0:
                details_parts.append(f"Missing/unassessed: {unassessed_total}.")

            if c.get("limitations_and_warnings"):
                details_parts.append(str(c["limitations_and_warnings"][0]))
            elif not c.get("exceeded_parameters"):
                details_parts.append("Assessed parameters meet configured criteria; does not certify full safety where parameters are missing.")

            cat_rows.append([
                Paragraph(escape(c["category_label"]), cell_bold),
                Paragraph(f"<font color='{col_hex}'><b>{escape(display_status)}</b></font>", cell_style),
                Paragraph(
                    escape(f"{c['parameters_assessed']}/{c['applicable_parameters_total']} ({c['coverage_pct']}%)"),
                    cell_style,
                ),
                Paragraph(escape(" ".join(details_parts)), cell_style),
            ])

        cat_tbl = Table(cat_rows, colWidths=[42 * mm, 36 * mm, 26 * mm, 74 * mm], repeatRows=1, splitByRow=1)
        cat_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(cat_tbl)
        story.append(Spacer(1, 5))

        raw_reg = str(assessment.get("regulatory_use_status") or "DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.").strip()
        reg_status = raw_reg if raw_reg.endswith(".") else f"{raw_reg}."
        disclaimer_box = Table(
            [[
                Paragraph(
                    escape(
                        "Domestic Non-Drinking Proxy Notice: Domestic Non-Drinking uses irrigation criteria as a "
                        "project-configured proxy, not an official domestic-use standard. "
                        f"Regulatory Status: {reg_status} "
                        "Meeting configured criteria does not guarantee safety or potability without laboratory verification."
                    ),
                    notice_style,
                )
            ]],
            colWidths=[usable_w],
        )
        disclaimer_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), WARN_BG),
            ("BOX", (0, 0), (-1, -1), 0.6, WARN_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(disclaimer_box)

    def _append_metadata_section(
        self,
        story: List[Any],
        st: Dict[str, ParagraphStyle],
        section_heading: str,
        source_id: str,
        wq_meta: Dict[str, Any],
        pur_meta: Dict[str, Any],
        reg_status: str,
        references_note: str = "",
    ) -> None:
        section_style = st["section"]
        cell_style = st["cell"]
        cell_bold = st["cell_bold"]

        story.append(Paragraph(escape(section_heading), section_style))
        generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        meta_rows = [
            [
                Paragraph("Generated At", cell_bold),
                Paragraph(escape(generated_at), cell_style),
                Paragraph("Source Identifier", cell_bold),
                Paragraph(escape(source_id), cell_style),
            ],
            [
                Paragraph("Water Quality Dataset", cell_bold),
                Paragraph(escape(f"v{wq_meta.get('version', 1)} (Loaded: {wq_meta.get('loaded_at', 'N/A')})"), cell_style),
                Paragraph("Purification Dataset", cell_bold),
                Paragraph(escape(f"v{pur_meta.get('version', 1)} (Loaded: {pur_meta.get('loaded_at', 'N/A')})"), cell_style),
            ],
            [
                Paragraph("Methodology Version", cell_bold),
                Paragraph(escape(self.METHODOLOGY_VERSION), cell_style),
                Paragraph("Regulatory Status &amp; Scope", cell_bold),
                Paragraph(escape(f"{reg_status} Automated screening report; not a certified laboratory test."), cell_style),
            ],
        ]
        if references_note:
            meta_rows.append([
                Paragraph("References &amp; Provenance", cell_bold),
                Paragraph(escape(references_note), cell_style),
                Paragraph("", cell_style),
                Paragraph("", cell_style),
            ])
        meta_tbl = Table(meta_rows, colWidths=[38 * mm, 51 * mm, 38 * mm, 51 * mm], splitByRow=1)
        style_cmds = [
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (0, -1), SLATE_BG),
            ("BACKGROUND", (2, 0), (2, 2), SLATE_BG),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if references_note:
            style_cmds.append(("SPAN", (1, 3), (3, 3)))
        meta_tbl.setStyle(TableStyle(style_cmds))
        story.append(meta_tbl)

    def _load_source_context(self, source_id: str) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        detail = self.data_manager.get_source_detail(source_id)
        if detail is None or not detail.get("observations"):
            raise KeyError(f"Source ID '{source_id}' not found.")
        status_info = self.data_manager.get_data_status()
        wq_meta = next((d for d in status_info["datasets"] if d["dataset_key"] == "water_quality"), {})
        pur_meta = next((d for d in status_info["datasets"] if d["dataset_key"] == "purification_knowledge"), {})
        return detail["source"], detail["observations"][0], wq_meta, pur_meta

    def generate_source_pdf(self, source_id: str) -> tuple[bytes, str]:
        """Generate the Karnataka Water Map Water Quality Report (sections A-E, no purification content)."""
        src, obs, wq_meta, pur_meta = self._load_source_context(source_id)
        assessment = self.assessment_engine.assess(source_id=source_id)

        buf = BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=16 * mm,
            rightMargin=16 * mm,
            topMargin=16 * mm,
            bottomMargin=19 * mm,
            title=f"Water Quality Report - {src.get('station', source_id)}",
        )
        st = self._build_styles()
        story: List[Any] = []
        usable_w = A4[0] - 32 * mm

        self._append_common_sections_a_to_d(
            story=story,
            st=st,
            usable_w=usable_w,
            banner_title=f"Water Quality Report: {src.get('station') or source_id}",
            source_id=source_id,
            src=src,
            obs=obs,
            assessment=assessment,
        )

        raw_reg = str(assessment.get("regulatory_use_status") or "DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.").strip()
        reg_status = raw_reg if raw_reg.endswith(".") else f"{raw_reg}."
        self._append_metadata_section(
            story=story,
            st=st,
            section_heading="E. Report Metadata",
            source_id=source_id,
            wq_meta=wq_meta,
            pur_meta=pur_meta,
            reg_status=reg_status,
        )

        chrome = _make_chrome_drawer("AquaSense AI — Karnataka Water Quality Monitoring Report")
        doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
        safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(src.get("station") or source_id))
        filename = f"AquaSense_Report_{safe_name}.pdf"
        return buf.getvalue(), filename

    def generate_purification_pdf(self, source_id: str) -> tuple[bytes, str]:
        """Generate the Water Purification Page PDF Report (sections A-H with treatment guidance)."""
        src, obs, wq_meta, pur_meta = self._load_source_context(source_id)
        assessment = self.assessment_engine.assess(source_id=source_id)
        pur_service = PurificationRecommendationService(self.data_manager)
        pur_result = pur_service.recommend(source_id=source_id, water_use_category="drinking_water", scale="community")

        buf = BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=16 * mm,
            rightMargin=16 * mm,
            topMargin=16 * mm,
            bottomMargin=19 * mm,
            title=f"Water Purification Report - {src.get('station', source_id)}",
        )
        st = self._build_styles()
        section_style = st["section"]
        cell_style = st["cell"]
        cell_bold = st["cell_bold"]
        notice_style = st["notice"]
        story: List[Any] = []
        usable_w = A4[0] - 32 * mm

        self._append_common_sections_a_to_d(
            story=story,
            st=st,
            usable_w=usable_w,
            banner_title=f"Water Purification Report: {src.get('station') or source_id}",
            source_id=source_id,
            src=src,
            obs=obs,
            assessment=assessment,
        )

        # E. Water Purification Recommendations
        story.append(Paragraph("E. Water Purification Recommendations", section_style))
        story.append(
            Paragraph(
                escape(
                    f"Target Water Use: Drinking Water (BIS IS 10500:2012) | "
                    f"Treatment Context: Community / Municipal Scale | "
                    f"Purification Knowledge Base: v{pur_result.get('purification_dataset_version', 1)}."
                ),
                cell_style,
            )
        )
        story.append(Spacer(1, 4))

        recs = pur_result.get("recommendations") or []
        if not recs:
            no_exc_box = Table(
                [[
                    Paragraph(
                        escape(
                            "No verified drinking-water exceedances were detected among measured parameters for this source. "
                            "Missing, unverified, or unconfigured parameters cannot be assumed safe; laboratory verification "
                            "is required before potable use."
                        ),
                        cell_style,
                    )
                ]],
                colWidths=[usable_w],
            )
            no_exc_box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ecfdf5")),
                ("BOX", (0, 0), (-1, -1), 0.6, GREEN),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(no_exc_box)
        else:
            for rec in recs:
                m_val = rec.get("measured_value")
                m_str = _format_measured_value(float(m_val)) if isinstance(m_val, (int, float)) else "Not Available"
                unit_str = str(rec.get("unit") or "").strip()
                measured_disp = f"{m_str} {unit_str}".strip()
                post_ver = (
                    f"{rec.get('dosage', 'Not specified in supplied reference')}. "
                    f"Contact time: {rec.get('contact_time', 'Not specified')}. "
                    f"Removal efficiency: {rec.get('expected_removal_efficiency', 'Not specified')}. "
                    f"Mandatory laboratory testing must confirm post-treatment {rec.get('target_contaminant')} "
                    "levels and full BIS IS 10500:2012 drinking-water compliance before potable distribution."
                )
                rec_rows = [
                    [
                        Paragraph(
                            f"<font color='#ffffff'><b>1. Parameter &amp; Measured Value: "
                            f"{escape(str(rec.get('target_contaminant', '')))}</b></font>",
                            cell_bold,
                        ),
                        Paragraph(
                            f"<font color='#ffffff'><b>{escape(measured_disp)} | "
                            f"Criterion: {escape(str(rec.get('applicable_reference_criterion', '')))} | "
                            "Status: Exceeds drinking-water criterion</b></font>",
                            cell_bold,
                        ),
                    ],
                    [
                        Paragraph("2. Recommended Purification Methods", cell_bold),
                        Paragraph(escape(str(rec.get("treatment_method") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("3. Purification Substances / Materials", cell_bold),
                        Paragraph(escape(str(rec.get("purification_substance_or_medium") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("4. Treatment Mechanism", cell_bold),
                        Paragraph(escape(str(rec.get("treatment_mechanism") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("5. Operating Conditions", cell_bold),
                        Paragraph(escape(str(rec.get("operating_conditions") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("6. Limitations", cell_bold),
                        Paragraph(escape(str(rec.get("limitations") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("7. Safety Considerations", cell_bold),
                        Paragraph(escape(str(rec.get("safety_considerations") or "Not specified")), cell_style),
                    ],
                    [
                        Paragraph("8. Post-Treatment Verification", cell_bold),
                        Paragraph(escape(post_ver), cell_style),
                    ],
                ]
                rec_tbl = Table(rec_rows, colWidths=[64 * mm, 114 * mm], splitByRow=1)
                rec_tbl.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("BACKGROUND", (0, 0), (-1, 0), RED),
                    ("BACKGROUND", (0, 1), (0, -1), SLATE_BG),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.append(rec_tbl)
                story.append(Spacer(1, 5))

        # F. Process Interactions and Treatment Sequencing
        story.append(Paragraph("F. Process Interactions and Treatment Sequencing", section_style))
        compat = pur_result.get("compatibility_and_sequencing") or {}
        seq_notes = list(compat.get("multi_contaminant_notes") or [])
        csp_satisfied = list(compat.get("csp_satisfied_constraints") or [])
        seq_lines: List[str] = []
        if seq_notes:
            seq_lines.extend(seq_notes)
        elif len(recs) > 1:
            seq_lines.append(
                "Multiple drinking-water exceedances require a staged treatment train validated via bench, jar, "
                "or pilot testing before full-scale operation."
            )
        elif len(recs) == 1:
            seq_lines.append(
                f"Single verified exceedance ({recs[0].get('target_contaminant')}); verify pre-filtration, pH/background ions, "
                "and residual management via bench or jar testing prior to implementation."
            )
        else:
            seq_lines.append("No treatment-train sequencing required based on currently measured parameters.")
        if csp_satisfied:
            seq_lines.append("Constraint Checks: " + "; ".join(str(x) for x in csp_satisfied))

        story.append(Paragraph(escape(" ".join(seq_lines)), cell_style))

        # G. Safety and Post-Treatment Reassessment
        story.append(Paragraph("G. Safety and Post-Treatment Reassessment", section_style))
        safety_bullets = [
            "Treatment recommendations are technical screening guidance, not a guarantee of potable water.",
            "Laboratory verification is mandatory before drinking.",
            "Post-treatment drinking-water suitability must be reassessed after treatment.",
            "Drinking-water compliance does not automatically establish suitability for Agricultural Irrigation, Domestic Non-Drinking Use, or Aquatic Life.",
            "All four water-use suitability categories must be reassessed independently.",
        ]
        safety_box = Table(
            [[Paragraph("<br/>".join(f"&bull; {escape(item)}" for item in safety_bullets), notice_style)]],
            colWidths=[usable_w],
        )
        safety_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), WARN_BG),
            ("BOX", (0, 0), (-1, -1), 0.6, WARN_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(safety_box)

        # H. Report Metadata
        raw_reg = str(
            pur_result.get("regulatory_use_status")
            or assessment.get("regulatory_use_status")
            or "DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED."
        ).strip()
        reg_status = raw_reg if raw_reg.endswith(".") else f"{raw_reg}."
        refs = sorted({str(r.get("reference_information")).strip() for r in recs if r.get("reference_information")})
        ref_note = (
            "Master Knowledge CSV (AquaSense_AI_Master_Purification_Knowledge.csv). "
            + ("Cited references: " + "; ".join(refs) if refs else "Standards: BIS IS 10500:2012, FAO 29 Rev. 1, CPCB Class D/E.")
        )
        self._append_metadata_section(
            story=story,
            st=st,
            section_heading="H. Report Metadata",
            source_id=source_id,
            wq_meta=wq_meta,
            pur_meta=pur_meta,
            reg_status=reg_status,
            references_note=ref_note,
        )

        chrome = _make_chrome_drawer("AquaSense AI — Karnataka Water Purification Report")
        doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
        safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(src.get("station") or source_id))
        filename = f"AquaSense_Purification_Report_{safe_name}.pdf"
        return buf.getvalue(), filename
