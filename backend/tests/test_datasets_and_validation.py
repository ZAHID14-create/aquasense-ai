"""Unit & integration tests for dataset loading, validation, source identity, and versioning."""

from app.config.settings import get_settings
from app.services.data_manager import CentralDataManager
from app.utils.source_identity import build_composite_source_id
from app.utils.validators import validate_coordinates, validate_date_value


def test_datasets_load_and_primary_sheet_selected():
    settings = get_settings()
    manager = CentralDataManager(settings=settings)
    manager.initialize()

    assert manager.is_ready
    wq_summary = manager.get_water_quality_summary()
    assert wq_summary["selected_sheet"] == "CLE_combined_water_quality_by_d"
    assert "Backup_261113_163642" in wq_summary["available_sheets"]
    assert wq_summary["total_rows"] == 2342
    assert wq_summary["total_columns"] == 60
    assert wq_summary["district_count"] == 29
    assert wq_summary["water_type_counts"] == {
        "Groundwater": 2029,
        "Surface water": 309,
        "Suspended sediments": 4,
    }

    assert settings.purification_path.name == "AquaSense_AI_Master_Purification_Knowledge.csv"
    pur_summary = manager.get_purification_summary()
    assert pur_summary["total_records"] == 90
    assert pur_summary["total_columns"] == 35
    assert pur_summary["missing_cells"] == 0
    assert pur_summary["exact_duplicate_rows"] == 0
    assert pur_summary["domestic_criteria_count"] == pur_summary["irrigation_guidance_count"]
    assert pur_summary["domestic_criteria_count"] > 0
    assert "project-configured irrigation proxy" in pur_summary["domestic_display_policy"].lower()


def test_missing_values_preserved_and_not_replaced_with_zero():
    settings = get_settings()
    manager = CentralDataManager(settings=settings)
    manager.initialize()

    params = {p["name"]: p for p in manager.get_water_quality_parameters()}
    # Biochemical Oxygen Demand has 2032 missing values out of 2342
    bod = params["Biochemical Oxygen Demand (mg/L)"]
    assert bod["non_missing_count"] == 310
    assert bod["missing_count"] == 2032
    assert bod["zero_count"] == 0

    # Silica has 40 negative values preserved and flagged
    silica = params["Silica(mg/L)"]
    assert silica["negative_count"] == 40


def test_duplicate_detection_and_composite_source_identity():
    settings = get_settings()
    manager = CentralDataManager(settings=settings)
    manager.initialize()

    report = manager.get_validation_report()
    assert report["water_quality_report"]["exact_duplicate_rows"] == 0
    assert report["water_quality_report"]["unique_composite_sources"] == 2342

    # Repeated station names in different districts must produce distinct source IDs
    sid_begur_blru = build_composite_source_id(525, "Bangalore Urban", "Groundwater", "CGWB", "Begur", 12.88333, 77.62139)
    sid_begur_cham = build_composite_source_id(531, "Chamarajanagara", "Groundwater", "CGWB", "Begur", 11.93750, 76.67083)
    assert sid_begur_blru != sid_begur_cham


def test_coordinate_and_date_validation():
    settings = get_settings()
    manager = CentralDataManager(settings=settings)
    manager.initialize()

    wq_summary = manager.get_water_quality_summary()
    assert wq_summary["valid_coordinates_count"] == 2342
    assert wq_summary["missing_coordinates_count"] == 0

    ok_in, _ = validate_coordinates(12.9716, 77.5946)
    assert ok_in is True
    ok_out, err_out = validate_coordinates(28.6139, 77.2090)
    assert ok_out is False
    assert "outside_karnataka_bounds" in err_out

    d_ok, d_iso, _ = validate_date_value("2025-05-01")
    assert d_ok is True and d_iso == "2025-05-01"
    d_bad, _, d_err = validate_date_value("not-a-date")
    assert d_bad is False and d_err == "invalid_date_format"


def test_version_tracking_and_change_detection():
    settings = get_settings()
    manager = CentralDataManager(settings=settings)
    manager.initialize()

    versions = manager.get_version_history()
    assert len(versions) == 2
    assert all(v["status"] == "active" and v["version"] == 1 for v in versions)

    changes = manager.detect_changes()
    assert changes == {"water_quality_changed": False, "purification_changed": False}
