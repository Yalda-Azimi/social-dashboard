"""Direct consultant <-> student/parent messaging."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ForbiddenError, NotFoundError, ValidationError
from app.models import Conversation, Message, ParentStudentLink, Role, StudentProfile, User, utcnow
from app.services import notification_service
from app.models import NotificationType


def _consultant_for_student(db: Session, student_id: uuid.UUID) -> uuid.UUID | None:
    profile = db.get(StudentProfile, student_id)
    return profile.consultant_id if profile else None


def _parent_linked_student_ids(db: Session, parent_id: uuid.UUID) -> list[uuid.UUID]:
    return list(db.scalars(select(ParentStudentLink.student_id).where(ParentStudentLink.parent_id == parent_id)))


def _can_participate(db: Session, *, consultant_id: uuid.UUID, participant: User, student_id: uuid.UUID | None) -> None:
    if participant.role == Role.STUDENT:
        if student_id is not None and student_id != participant.id:
            raise ValidationError("student_id must match the student participant.")
        assigned = _consultant_for_student(db, participant.id)
        if assigned != consultant_id:
            raise ForbiddenError("This student is not assigned to this consultant.")
        return
    if participant.role == Role.PARENT:
        if student_id is None:
            raise ValidationError("student_id is required for parent conversations.")
        linked = db.scalar(
            select(ParentStudentLink.id).where(
                ParentStudentLink.parent_id == participant.id,
                ParentStudentLink.student_id == student_id,
            )
        )
        if linked is None:
            raise ForbiddenError("Parent is not linked to this student.")
        assigned = _consultant_for_student(db, student_id)
        if assigned != consultant_id:
            raise ForbiddenError("This student's consultant does not match the conversation.")
        return
    raise ValidationError("Only students and parents can message the consultant.")


def get_or_create_conversation(
    db: Session,
    *,
    consultant: User,
    participant_id: uuid.UUID,
    student_id: uuid.UUID | None = None,
) -> Conversation:
    if consultant.role != Role.CONSULTANT:
        raise ForbiddenError("Only consultants can start this conversation type.")
    participant = db.get(User, participant_id)
    if participant is None or not participant.is_active:
        raise NotFoundError("Participant not found.")
    effective_student_id = student_id
    if participant.role == Role.STUDENT:
        effective_student_id = participant.id
    _can_participate(db, consultant_id=consultant.id, participant=participant, student_id=effective_student_id)

    stmt = select(Conversation).where(
        Conversation.consultant_id == consultant.id,
        Conversation.participant_id == participant.id,
    )
    if effective_student_id is None:
        stmt = stmt.where(Conversation.student_id.is_(None))
    else:
        stmt = stmt.where(Conversation.student_id == effective_student_id)
    existing = db.scalar(stmt)
    if existing:
        return existing

    convo = Conversation(
        consultant_id=consultant.id,
        participant_id=participant.id,
        student_id=effective_student_id,
        participant_role=participant.role,
    )
    db.add(convo)
    db.flush()
    return convo


def get_or_create_for_participant(
    db: Session,
    *,
    participant: User,
    consultant_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
) -> Conversation:
    if participant.role == Role.STUDENT:
        cid = consultant_id or _consultant_for_student(db, participant.id)
        if cid is None:
            raise NotFoundError("No consultant is assigned to this student.")
        consultant = db.get(User, cid)
        if consultant is None or consultant.role != Role.CONSULTANT:
            raise NotFoundError("Consultant not found.")
        return get_or_create_conversation(db, consultant=consultant, participant_id=participant.id, student_id=participant.id)

    if participant.role == Role.PARENT:
        linked_ids = _parent_linked_student_ids(db, participant.id)
        if not linked_ids:
            raise NotFoundError("No linked student found for this parent.")
        target_student_id = student_id or linked_ids[0]
        if target_student_id not in linked_ids:
            raise ForbiddenError("Parent is not linked to this student.")
        cid = consultant_id or _consultant_for_student(db, target_student_id)
        if cid is None:
            raise NotFoundError("No consultant is assigned to this student.")
        consultant = db.get(User, cid)
        if consultant is None or consultant.role != Role.CONSULTANT:
            raise NotFoundError("Consultant not found.")
        return get_or_create_conversation(db, consultant=consultant, participant_id=participant.id, student_id=target_student_id)

    raise ForbiddenError("This role cannot use direct messaging.")


def list_conversations(db: Session, *, user: User) -> list[dict]:
    if user.role == Role.CONSULTANT:
        stmt = select(Conversation).options(
            joinedload(Conversation.participant), joinedload(Conversation.student)
        ).where(Conversation.consultant_id == user.id)
    elif user.role in (Role.STUDENT, Role.PARENT):
        stmt = select(Conversation).options(
            joinedload(Conversation.consultant), joinedload(Conversation.student)
        ).where(Conversation.participant_id == user.id)
    else:
        raise ForbiddenError("Messaging is not available for this role.")

    convos = list(db.scalars(stmt.order_by(Conversation.last_message_at.desc().nullslast(), Conversation.updated_at.desc())))
    result = []
    for c in convos:
        unread = db.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == c.id,
                Message.read_at.is_(None),
                Message.sender_id != user.id,
            )
        ) or 0
        result.append(serialize_conversation(db, c, viewer=user, unread_count=unread))
    return result


def get_conversation_for_user(db: Session, *, conversation_id: uuid.UUID, user: User) -> Conversation:
    convo = db.get(Conversation, conversation_id)
    if convo is None:
        raise NotFoundError("Conversation not found.")
    if user.role == Role.CONSULTANT and convo.consultant_id != user.id:
        raise ForbiddenError("You do not have access to this conversation.")
    if user.role in (Role.STUDENT, Role.PARENT) and convo.participant_id != user.id:
        raise ForbiddenError("You do not have access to this conversation.")
    if user.role not in (Role.CONSULTANT, Role.STUDENT, Role.PARENT):
        raise ForbiddenError("Messaging is not available for this role.")
    return convo


def list_messages(db: Session, *, conversation: Conversation, limit: int = 100) -> list[Message]:
    msgs = list(
        db.scalars(
            select(Message)
            .options(joinedload(Message.sender))
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
    )
    msgs.reverse()
    return msgs


def mark_read(db: Session, *, conversation: Conversation, user: User) -> int:
    now = utcnow()
    msgs = list(
        db.scalars(
            select(Message).where(
                Message.conversation_id == conversation.id,
                Message.sender_id != user.id,
                Message.read_at.is_(None),
            )
        )
    )
    for m in msgs:
        m.read_at = now
    return len(msgs)


def send_message(db: Session, *, conversation: Conversation, sender: User, body: str) -> Message:
    body = (body or "").strip()
    if not body:
        raise ValidationError("Message body cannot be empty.")
    if len(body) > 4000:
        raise ValidationError("Message is too long.")
    # access check
    get_conversation_for_user(db, conversation_id=conversation.id, user=sender)

    msg = Message(conversation_id=conversation.id, sender_id=sender.id, body=body)
    db.add(msg)
    conversation.last_message_at = utcnow()
    conversation.last_message_preview = body[:200]
    conversation.updated_at = utcnow()
    db.flush()
    db.refresh(msg)
    msg.sender = sender

    # Notify the other party.
    recipient_id = conversation.participant_id if sender.id == conversation.consultant_id else conversation.consultant_id
    sender_name = sender.full_name
    notification_service.notify(
        db,
        user_id=recipient_id,
        notification_type=NotificationType.SYSTEM,
        title="پیام جدید",
        body=f"پیام جدید از {sender_name}",
        data={
            "kind": "chat_message",
            "conversation_id": str(conversation.id),
            "sender_id": str(sender.id),
        },
    )
    return msg


def serialize_conversation(db: Session, convo: Conversation, *, viewer: User, unread_count: int = 0) -> dict:
    participant = convo.participant or db.get(User, convo.participant_id)
    consultant = convo.consultant or db.get(User, convo.consultant_id)
    student = convo.student or (db.get(User, convo.student_id) if convo.student_id else None)
    # Display name: for consultant viewing parent, show parent + student.
    if viewer.role == Role.CONSULTANT:
        other = participant
        label = participant.full_name if participant else ""
        if convo.participant_role == Role.PARENT and student:
            label = f"{label} (والد {student.full_name})"
    else:
        other = consultant
        label = consultant.full_name if consultant else "مشاور"
    return {
        "id": str(convo.id),
        "consultant_id": str(convo.consultant_id),
        "participant_id": str(convo.participant_id),
        "participant_role": convo.participant_role.value if hasattr(convo.participant_role, 'value') else str(convo.participant_role),
        "student_id": str(convo.student_id) if convo.student_id else None,
        "other_user": {
            "id": str(other.id),
            "full_name": other.full_name,
            "role": other.role.value if hasattr(other.role, 'value') else str(other.role),
        } if other else None,
        "student": {"id": str(student.id), "full_name": student.full_name} if student else None,
        "label": label,
        "last_message_at": convo.last_message_at.isoformat() if convo.last_message_at else None,
        "last_message_preview": convo.last_message_preview,
        "unread_count": unread_count,
        "updated_at": convo.updated_at.isoformat() if convo.updated_at else None,
    }


def serialize_message(msg: Message, *, viewer_id: uuid.UUID) -> dict:
    sender = msg.sender
    return {
        "id": str(msg.id),
        "conversation_id": str(msg.conversation_id),
        "sender_id": str(msg.sender_id),
        "sender_name": sender.full_name if sender else None,
        "sender_role": sender.role.value if sender and hasattr(sender.role, "value") else None,
        "body": msg.body,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
        "read_at": msg.read_at.isoformat() if msg.read_at else None,
        "is_mine": str(msg.sender_id) == str(viewer_id),
    }
