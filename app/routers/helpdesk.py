from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, get_current_user_optional
from app.db.database import get_db
from app.models.helpdesk import SupportTicket
from app.models.user import User
from app.schemas.helpdesk import ChatRequest, ChatResponse, TicketCreate, TicketResponse
from app.services.ai_helpdesk import answer_helpdesk_question

router = APIRouter(prefix="/helpdesk", tags=["AI Help Desk"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_helpdesk(
    payload: ChatRequest,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Ask the AI Help Desk a question answered strictly from fixed database functions."""
    answer, can_answer, offer_ticket, sources = answer_helpdesk_question(
        db=db,
        question=payload.question.strip(),
        current_user=current_user,
        history=payload.history,
    )
    return ChatResponse(
        answer=answer,
        can_answer=can_answer,
        offer_ticket=offer_ticket,
        sources=sources,
    )


@router.post("/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_help_ticket(
    payload: TicketCreate,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> TicketResponse:
    """Create a help ticket when the AI Help Desk cannot answer."""
    ticket = SupportTicket(
        user_id=current_user.id if current_user is not None else None,
        visitor_email=payload.visitor_email.lower() if payload.visitor_email else (
            current_user.email if current_user is not None else None
        ),
        subject=payload.subject.strip(),
        message=payload.message.strip(),
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return TicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        visitor_email=ticket.visitor_email,
        subject=ticket.subject,
        message=ticket.message,
        status=ticket.status,
        admin_reply=ticket.admin_reply,
        created_at=ticket.created_at,
    )


@router.get("/tickets/my", response_model=list[TicketResponse])
def list_my_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TicketResponse]:
    """List help tickets created by the logged-in user."""
    rows = (
        db.query(SupportTicket)
        .filter(SupportTicket.user_id == current_user.id)
        .order_by(SupportTicket.created_at.desc())
        .all()
    )
    return [
        TicketResponse(
            id=t.id,
            user_id=t.user_id,
            visitor_email=t.visitor_email,
            subject=t.subject,
            message=t.message,
            status=t.status,
            admin_reply=t.admin_reply,
            created_at=t.created_at,
        )
        for t in rows
    ]
