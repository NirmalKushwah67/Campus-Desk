from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class KBDocumentCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    content: str = Field(..., min_length=5, max_length=2000)
    category: str = Field(default="general", max_length=50)
    is_public: bool = True


class KBDocumentResponse(BaseModel):
    id: int
    title: str
    content: str
    category: str
    is_public: bool
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=1000)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)


class ChatResponse(BaseModel):
    answer: str
    can_answer: bool
    offer_ticket: bool
    sources: list[str] = []


class TicketCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=150)
    message: str = Field(..., min_length=5, max_length=1000)
    visitor_email: EmailStr | None = None


class TicketUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved"]
    admin_reply: str | None = Field(default=None, max_length=500)


class TicketResponse(BaseModel):
    id: int
    user_id: int | None = None
    visitor_email: str | None = None
    subject: str
    message: str
    status: str
    admin_reply: str | None = None
    created_at: datetime
