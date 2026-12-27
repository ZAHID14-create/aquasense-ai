"""Pydantic schemas for Phase 7 AI Purification Assistant, RAG, and Training."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    source_id: Optional[str] = None
    water_use_category: str = Field(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    )


class ChatMessageRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=2000)
    source_id: Optional[str] = None
    water_use_category: str = Field(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    )
    top_k: int = Field(default=4, ge=1, le=10)


class CitationOut(BaseModel):
    record_id: str
    source_dataset: str
    parameter: str
    treatment_method: str
    reference_field: str
    excerpt: str
    similarity_score: float


class ChatMessageResponse(BaseModel):
    conversation_id: str
    mode: str  # "general" | "selected_source"
    answer: str
    dataset_facts: List[str]
    assessment_facts: List[str]
    unavailable_information: List[str]
    citations: List[CitationOut]
    insufficient_evidence: bool
    knowledge_index_version: int
    purification_dataset_version: int
    water_quality_dataset_version: int
    disclaimer: str
