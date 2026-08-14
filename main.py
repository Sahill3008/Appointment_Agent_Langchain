# main.py
import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv(override=True)

from config import ALLOWED_ORIGINS, LOG_LEVEL
from models import ChatRequest, ChatResponse, HealthResponse
from agent import (
    patient_agent, doctor_agent,
    get_agent_for_role, extract_role_from_token,
    convert_history
)

logging.basicConfig(level=getattr(logging, LOG_LEVEL))
logger = logging.getLogger(__name__)

app = FastAPI(
    title="MediBot — Meditrust Hospital AI Agent",
    description="Role-aware conversational AI for patients and doctors",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        # Validate if a valid token is provided
        is_token_valid = (
            request.jwt_token 
            and request.jwt_token.strip() 
            and request.jwt_token != "null" 
            and request.jwt_token != "undefined"
        )

        if is_token_valid:
            role = extract_role_from_token(request.jwt_token)
            agent = get_agent_for_role(role)
            logger.info(f"Using agent for role: {role}")
        else:
            agent = patient_agent
            logger.info("No token provided — using patient agent")

        chat_history = convert_history([
            {"role": msg.role, "content": msg.content}
            for msg in request.history
        ])

        result = agent.invoke({
            "input": request.message,
            "chat_history": chat_history,
            "jwt_token": request.jwt_token if is_token_valid else "None",
        })

        return ChatResponse(reply=result["output"])

    except Exception as e:
        logger.error(f"Agent error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        status="ok",
        agent="ready",
        llm="gemini-1.5-flash"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
