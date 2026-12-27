"""API routes for AI Purification Assistant (Chat, RAG Knowledge Base, and Fine-Tuning)."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import get_data_manager, require_roles
from app.config.settings import get_settings
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse, CreateConversationRequest
from app.services.chatbot.conversation_service import ConversationService
from app.services.chatbot.rag_service import RAGKnowledgeService
from app.services.data_manager import CentralDataManager
from app.services.training.fine_tuning_service import FineTuningService

router = APIRouter(prefix="/chat", tags=["AI Purification Assistant"])


def _get_rag(request: Request, manager: CentralDataManager) -> RAGKnowledgeService:
    rag = getattr(request.app.state, "rag_service", None)
    if rag is None:
        rag = RAGKnowledgeService(manager)
        rag.ensure_indexed()
        request.app.state.rag_service = rag
    return rag


def _get_conv(request: Request) -> ConversationService:
    conv = getattr(request.app.state, "conv_service", None)
    if conv is None:
        conv = ConversationService()
        request.app.state.conv_service = conv
    return conv


def _get_training(request: Request, manager: CentralDataManager) -> FineTuningService:
    tr = getattr(request.app.state, "training_service", None)
    if tr is None:
        tr = FineTuningService(manager, _get_rag(request, manager))
        request.app.state.training_service = tr
    return tr


# Protected by genuine JWT/cookie RBAC (replaces Phase 7 X-User-Role check)


def require_chat_enabled() -> None:
    if not get_settings().chat_routes_enabled:
        raise HTTPException(status_code=404, detail="Chat endpoints are disabled in this environment.")


def require_training_enabled() -> None:
    if not get_settings().training_routes_enabled:
        raise HTTPException(status_code=404, detail="Fine-tuning routes are disabled in this environment.")


# --- Chat & Conversations ---

@router.post("/conversations", dependencies=[Depends(require_chat_enabled)])
def create_conversation(
    req: CreateConversationRequest,
    request: Request,
) -> Dict[str, Any]:
    return _get_conv(request).create_conversation(
        title=req.title,
        source_id=req.source_id,
        water_use_category=req.water_use_category,
    )


@router.get("/conversations", dependencies=[Depends(require_chat_enabled)])
def list_conversations(request: Request) -> List[Dict[str, Any]]:
    return _get_conv(request).list_conversations()


@router.get("/conversations/{conversation_id}", dependencies=[Depends(require_chat_enabled)])
def get_conversation(conversation_id: str, request: Request) -> Dict[str, Any]:
    conv = _get_conv(request).get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


@router.delete("/conversations/{conversation_id}", dependencies=[Depends(require_chat_enabled)])
def delete_conversation(conversation_id: str, request: Request) -> Dict[str, Any]:
    ok = _get_conv(request).delete_conversation(conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "conversation_id": conversation_id}


@router.post("/message", response_model=ChatMessageResponse, dependencies=[Depends(require_chat_enabled)])
def send_chat_message(
    req: ChatMessageRequest,
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> ChatMessageResponse:
    conv_svc = _get_conv(request)
    rag_svc = _get_rag(request, manager)

    cid = req.conversation_id
    if not cid or conv_svc.get_conversation(cid) is None:
        created = conv_svc.create_conversation(
            source_id=req.source_id,
            water_use_category=req.water_use_category,
        )
        cid = created["conversation_id"]

    try:
        conv_ctx = conv_svc.get_conversation(cid)
        ans = rag_svc.answer_question(
            message=req.message,
            source_id=req.source_id,
            water_use_category=req.water_use_category,
            top_k=req.top_k,
            conversation_context=conv_ctx,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    resolved_sid = ans.pop("resolved_source_id", None)
    conv_svc.append_turn(cid, req.message, {**ans, "resolved_source_id": resolved_sid})
    return ChatMessageResponse(conversation_id=cid, **ans)


# --- Knowledge Base (RAG) ---

@router.get("/knowledge/status")
def get_knowledge_status(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_rag(request, manager).get_status()


@router.post("/knowledge/reindex", dependencies=[Depends(require_roles("administrator", "authorized_editor"))])
def reindex_knowledge_base(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_rag(request, manager).ensure_indexed(force=True)


@router.get("/knowledge/records")
def get_knowledge_records(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> List[Dict[str, Any]]:
    return _get_rag(request, manager).get_records()


@router.get("/knowledge/versions")
def get_knowledge_versions(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> List[Dict[str, Any]]:
    return _get_rag(request, manager).get_versions()


# --- Supervised Fine-Tuning Experiment ---

@router.get("/training/status")
def get_training_status(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_training(request, manager).get_status()


@router.post(
    "/training/prepare-dataset",
    dependencies=[Depends(require_training_enabled), Depends(require_roles("administrator", "authorized_editor"))],
)
def prepare_training_dataset(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_training(request, manager).prepare_dataset()


@router.post(
    "/training/start",
    dependencies=[Depends(require_training_enabled), Depends(require_roles("administrator"))],
)
def start_fine_tuning(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_training(request, manager).start_training()


@router.get("/training/metrics")
def get_training_metrics(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return _get_training(request, manager).evaluate_rag_on_test_split()


@router.get("/models")
def list_models(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> List[Dict[str, Any]]:
    return _get_training(request, manager).list_models()


@router.get("/models/{model_version}")
def get_model_version(
    model_version: str,
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    m = _get_training(request, manager).get_model(model_version)
    if m is None:
        raise HTTPException(status_code=404, detail="Model version not found.")
    return m
