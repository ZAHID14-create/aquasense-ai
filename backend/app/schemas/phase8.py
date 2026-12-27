"""Pydantic schemas for Phase 8 Authentication, RBAC, Dataset Editing, and Admin Controls."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=200)


class BootstrapAdminRequest(BaseModel):
    setup_secret: str = Field(..., min_length=1)
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=200)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(public_user|authorized_editor|administrator)$")
    password: str = Field(..., min_length=8, max_length=200)


class UpdateUserRequest(BaseModel):
    email: Optional[str] = Field(default=None, min_length=3, max_length=120)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[str] = Field(default=None, pattern="^(public_user|authorized_editor|administrator)$")


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=200)


class AddWaterQualityRecordRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    district: str = Field(..., min_length=2, max_length=80)
    district_lgd_code: Optional[int] = None
    water_type: str = Field(..., pattern="^(Groundwater|Surface water|Suspended sediments)$")
    source_agency: str = Field(..., pattern="^(CGWB|CPCB|CWC)$")
    station: str = Field(..., min_length=1, max_length=160)
    latitude: float
    longitude: float
    sampling_date: Optional[str] = None
    river: Optional[str] = None
    local_river: Optional[str] = None
    measurements: Dict[str, Optional[float]] = Field(default_factory=dict)
    extra_fields: Dict[str, Any] = Field(default_factory=dict)


class UpdateWaterQualityRecordRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    measurements: Dict[str, Any] = Field(default_factory=dict)
    sampling_date: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=300)


class AddColumnRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    column_name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=3, max_length=400)
    data_type: str = Field(..., pattern="^(float|int|string|date)$")
    unit: Optional[str] = Field(default=None, max_length=60)
    parameter_category: str = Field(..., min_length=2, max_length=80)
    validation_rules: Optional[str] = Field(default=None, max_length=300)


class AddPurificationRecordRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    parameter: str = Field(..., min_length=2, max_length=150)
    unit_or_reporting_basis: str = Field(..., min_length=1, max_length=120)
    parameter_role: str = Field(..., min_length=2, max_length=120)
    drinking_water_limit: str = Field(..., min_length=1)
    domestic_use_limit: str = Field(
        default="No validated universal numerical household-water threshold established in the cited references for bathing, laundry or cleaning; do not substitute drinking-water or organised outdoor-bathing criteria."
    )
    irrigation_limit_or_guidance: str = Field(..., min_length=1)
    aquatic_life_limit_or_guidance: str = Field(..., min_length=1)
    purification_substances: str = Field(..., min_length=1)
    purification_methods: str = Field(..., min_length=1)
    treatment_conditions: str = Field(..., min_length=1)
    treatment_notes_and_limitations: str = Field(..., min_length=1)
    reference_standard: str = Field(..., min_length=2)
    validation_status: str = Field(default="Needs verification")
    applicable_sampling_point: str = Field(default="Representative raw/source-water sample")


class UpdatePurificationRecordRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    updates: Dict[str, str] = Field(..., min_length=1)
    reference_note: Optional[str] = Field(default=None, max_length=300)


class CreateBackupRequest(BaseModel):
    dataset_key: str = Field(..., pattern="^(water_quality|purification_knowledge)$")
    notes: str = Field(default="Manual administrator backup", max_length=300)


class BatchCellEdit(BaseModel):
    row_index: int = Field(..., ge=0)
    column: str = Field(..., min_length=1, max_length=160)
    value: Any = None


class BatchCommitRequest(BaseModel):
    expected_version: int = Field(..., ge=1)
    cell_edits: List[BatchCellEdit] = Field(default_factory=list)
    added_rows: List[Dict[str, Any]] = Field(default_factory=list)
    deleted_row_indices: List[int] = Field(default_factory=list)
    column_order: Optional[List[str]] = None
    notes: Optional[str] = Field(default=None, max_length=300)


class ImportCommitRequest(BaseModel):
    preview_token: str = Field(..., min_length=8, max_length=120)
    expected_version: int = Field(..., ge=1)
