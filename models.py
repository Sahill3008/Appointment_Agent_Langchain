# models.py
from pydantic import BaseModel, Field
from typing import Optional

class ChatMessage(BaseModel):
    role: str        # "user" or "assistant"
    content: str

class ChatRequest(BaseModel):
    message: str = Field(..., max_length=1000)
    history: list[ChatMessage] = []
    jwt_token: Optional[str] = None  # passed by frontend after login

class ChatResponse(BaseModel):
    reply: str

class HealthResponse(BaseModel):
    status: str
    agent: str
    llm: str
