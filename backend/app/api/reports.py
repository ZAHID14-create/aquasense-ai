"""Source-specific PDF report API routes."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.api.deps import get_data_manager
from app.middleware.rate_limit import rate_limit
from app.services.data_manager import CentralDataManager
from app.services.reports.pdf_service import WaterQualityPDFReportService

router = APIRouter(prefix="/reports", tags=["PDF Reports"])


@router.get("/source/{source_id}/pdf", dependencies=[Depends(rate_limit("pdf_report", max_requests=20, window_seconds=60))])
def download_source_pdf_report(
    source_id: str,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Response:
    """Generate and download the Karnataka Water Map Water Quality PDF report (sections A-E)."""
    try:
        pdf_bytes, filename = WaterQualityPDFReportService(manager).generate_source_pdf(source_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/source/{source_id}/purification-pdf", dependencies=[Depends(rate_limit("pdf_report", max_requests=20, window_seconds=60))])
def download_purification_pdf_report(
    source_id: str,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Response:
    """Generate and download the Water Purification PDF report (sections A-H)."""
    try:
        pdf_bytes, filename = WaterQualityPDFReportService(manager).generate_purification_pdf(source_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
