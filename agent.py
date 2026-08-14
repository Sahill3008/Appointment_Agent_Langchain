# agent.py
import jwt as pyjwt
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage

from config import GEMINI_API_KEY, AGENT_MAX_ITERATIONS, AGENT_TEMPERATURE
from tools import PATIENT_TOOLS, DOCTOR_TOOLS
from prompts import PATIENT_SYSTEM_PROMPT, DOCTOR_SYSTEM_PROMPT


def _build_agent(tools: list, system_prompt: str) -> AgentExecutor:
    llm = ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        google_api_key=GEMINI_API_KEY,
        temperature=AGENT_TEMPERATURE,
    )

    extended_prompt = (
        system_prompt + 
        "\n\nActive Session Token: {jwt_token}\n"
        "Instructions: If the Active Session Token is not 'None', use this token "
        "automatically for any tools that require a 'jwt_token'. Do not prompt "
        "the user to log in or ask for credentials if a token is already present. "
        "Never reveal, print, or repeat the Active Session Token in your responses."
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", extended_prompt),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(
        llm=llm,
        tools=tools,
        prompt=prompt
    )

    return AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=AGENT_MAX_ITERATIONS,
        handle_parsing_errors=True,
    )


# Build both agents once at startup
patient_agent = _build_agent(PATIENT_TOOLS, PATIENT_SYSTEM_PROMPT)
doctor_agent = _build_agent(DOCTOR_TOOLS, DOCTOR_SYSTEM_PROMPT)


def get_agent_for_role(role: str) -> AgentExecutor:
    if "DOCTOR" in role or "PROVIDER" in role:
        return doctor_agent
    return patient_agent  # default to patient for PATIENT, CLIENT, unknown


def extract_role_from_token(token: str) -> str:
    """
    Decode JWT without verification to extract role.
    Java already validated the token — we just need the claims.
    """
    try:
        payload = pyjwt.decode(
            token,
            options={"verify_signature": False}
        )
        # Try common claim names
        return (
            payload.get("role")
            or payload.get("roles", ["ROLE_PATIENT"])[0]
            or "ROLE_PATIENT"
        )
    except Exception:
        return "ROLE_PATIENT"  # safe fallback


def convert_history(raw_history: list[dict]) -> list:
    messages = []
    for msg in raw_history:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))
    return messages
