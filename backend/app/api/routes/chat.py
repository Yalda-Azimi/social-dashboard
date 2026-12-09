"""Direct messaging endpoints (consultant <-> student/parent)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant
from app.models import User
from app.schemas.common import APIModel, Message
from app.services import chat_service

router = APIRouter(prefix="/chat", tags=["Chat"])


class ConversationCreate(APIModel):
    participant_id: uuid.UUID
    student_id: uuid.UUID | None = None


class MessageCreate(APIModel):
    body: str


@router.get("/conversations", summary="List my conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return chat_service.list_conversations(db, user=user)


@router.get("/conversations/{conversation_id}", summary="Get a conversation")
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = chat_service.get_conversation_for_user(db, conversation_id=conversation_id, user=user)
    unread = 0
    return chat_service.serialize_conversation(db, convo, viewer=user, unread_count=unread)


@router.post("/conversations", summary="Create/get a conversation (consultant)")
def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    convo = chat_service.get_or_create_conversation(
        db,
        consultant=user,
        participant_id=payload.participant_id,
        student_id=payload.student_id,
    )
    db.commit()
    db.refresh(convo)
    return chat_service.serialize_conversation(db, convo, viewer=user, unread_count=0)


@router.post("/conversations/start", summary="Create/get conversation for current student/parent")
def start_conversation(
    student_id: uuid.UUID | None = None,
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = chat_service.get_or_create_for_participant(
        db, participant=user, consultant_id=consultant_id, student_id=student_id
    )
    db.commit()
    db.refresh(convo)
    return chat_service.serialize_conversation(db, convo, viewer=user, unread_count=0)


@router.get("/conversations/{conversation_id}/messages", summary="List messages")
def list_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(100, ge=1, le=300),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = chat_service.get_conversation_for_user(db, conversation_id=conversation_id, user=user)
    msgs = chat_service.list_messages(db, conversation=convo, limit=limit)
    chat_service.mark_read(db, conversation=convo, user=user)
    db.commit()
    return [chat_service.serialize_message(m, viewer_id=user.id) for m in msgs]


@router.post("/conversations/{conversation_id}/messages", summary="Send a message")
def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = chat_service.get_conversation_for_user(db, conversation_id=conversation_id, user=user)
    msg = chat_service.send_message(db, conversation=convo, sender=user, body=payload.body)
    db.commit()
    db.refresh(msg)
    return chat_service.serialize_message(msg, viewer_id=user.id)
