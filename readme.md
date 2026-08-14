
**PRODUCT REQUIREMENTS DOCUMENT**

**AI-Powered Appointment Booking Agent**

LangChain + FastAPI Integration Layer on Spring Boot

|**Version**|1\.0.0|
| :-: | :-: |
|**Date**|May 2026|
|**Author**|Sahil Deshmukh|
|**Status**|**APPROVED FOR DEVELOPMENT**|


# **1. Executive Summary**
This PRD defines the design, integration contracts, and production requirements for an AI-powered conversational agent layer built on top of the existing Secure Appointment Booking System (Spring Boot + PostgreSQL). The agent enables users to search, book, view, and cancel appointments using natural language rather than navigating UI forms.

The system introduces a Python FastAPI microservice as an AI middleware layer. This service hosts a LangChain ReAct agent powered by OpenAI GPT-4o-mini. The agent reasons over user intent, calls the existing Java REST API as tools, and returns structured responses to a React chat interface.

|<p>**Core Value Proposition**</p><p>Zero changes to the existing Java backend business logic. The AI layer is a pure additive service that calls existing, battle-tested REST endpoints. The Java system remains the single source of truth for all data and transactions.</p>|
| :- |


# **2. System Architecture**
## **2.1 High-Level Architecture**
The system follows a layered microservice architecture with clear separation of concerns across three tiers:

|**Tier**|**Component**|**Responsibility**|
| :- | :- | :- |
|Presentation|React + Vite + TypeScript|Chat UI, slot browsing, user dashboard|
|AI Middleware|Python FastAPI + LangChain|Intent parsing, tool orchestration, agent reasoning|
|Business Logic|Spring Boot 3.2 + Java 17|Auth, booking logic, notifications, scheduling|
|Data|PostgreSQL 15|Users, slots, appointments, messages, notifications|


## **2.2 Request Flow — Booking via AI Agent**
The following sequence describes a complete booking interaction from user message to database commit:

- User types natural language message in React chat UI
- React sends POST /chat to FastAPI with message + conversation history
- FastAPI invokes the LangChain AgentExecutor
- Agent reasons using GPT-4o-mini: determines intent, selects tool(s)
- Agent calls get\_available\_slots tool → FastAPI calls GET /api/slots on Java backend
- Java returns paginated slot data → Agent formats and presents options to user
- User selects a slot and provides credentials
- Agent calls login\_user tool → FastAPI calls POST /api/auth/login on Java backend
- Java returns JWT token → Agent extracts and holds token for session duration
- Agent calls book\_appointment tool → FastAPI calls POST /api/appointments with Bearer token
- Java executes transactional booking: validates slot, increments bookedCount, sends email, fires WebSocket
- Confirmation propagates back through FastAPI to React chat UI


## **2.3 Port Registry**

|**Service**|**Port**|**Notes**|
| :- | :- | :- |
|Spring Boot (Java)|8080|Primary business logic and data API|
|FastAPI (Python Agent)|8001|AI middleware — new service|
|React Frontend (Vite)|5173|Existing dev server|
|PostgreSQL|5432|No change|


# **3. Java Backend — Required Changes**

|<p>**Design Principle**</p><p>The Java backend requires minimal changes. The AI agent is designed to consume existing endpoints as-is. The changes below are hardening measures — security, observability, and CORS — required to safely expose the API to a second internal service.</p>|
| :- |

## **3.1 CORS Configuration Update**
The Python FastAPI service runs on port 8001. It does not call the Java backend from a browser — it calls server-to-server. Therefore CORS is technically not required for agent-to-Java communication. However, if you ever serve the React app and want it to directly hit the Java API as well, port 8001 should be whitelisted.

Required change in application.properties:

app.cors.allowed-origins=http://localhost:3000,http://localhost:5173,http://localhost:8001

|<p>**No code change required**</p><p>This is a single line in application.properties. Spring Security reads it at startup. No Java class modification needed.</p>|
| :- |


## **3.2 Login Response Contract — Token Field Standardization**
The current login response from POST /api/auth/login returns a token field. This is correct. However the field name must be verified and locked down because the Python agent parses it by field name. If a future refactor renames the field, the agent breaks silently.

Verify and lock the JwtResponse DTO to always return:

{ "token": "eyJhbGci...", "id": 1, "email": "user@example.com", "name": "John Doe", "role": "ROLE\_CUSTOMER" }

If your actual response uses accessToken or jwt instead of token, update the Python agent's tools.py login\_user function to match — one line change. Do not change the Java DTO unless you own the frontend too.


## **3.3 Slot Search — Provider Name in Response**
The GET /api/slots endpoint returns paginated TimeSlot objects. The Python agent needs to display provider name to the user when listing slots. Verify that the TimeSlotResponse DTO includes a providerName field or a nested provider object with a name field.

If currently absent, add to TimeSlotResponse.java:

private String providerName; // from slot.getProvider().getName()

In DtoMapper.java, populate it:

response.setProviderName(slot.getProvider().getName());

|<p>**Impact Assessment**</p><p>LOW risk. Adding a field to a DTO response is non-breaking — existing clients that do not consume the field are unaffected. The React frontend may benefit from this too.</p>|
| :- |


## **3.4 Slot Search Endpoint — Date Filtering**
The GET /api/slots endpoint currently supports providerId, startDate, and endDate query parameters per the SlotController. The Python agent passes a date parameter. Verify the Java endpoint accepts date as a query param and maps it correctly to startDate/endDate logic, or update the agent to use the correct param names.

If the Java endpoint uses startDate and endDate:

\# In tools.py get\_available\_slots — update params dict:

params = { 'page': 0, 'size': 10, 'startDate': date, 'endDate': date }


## **3.5 Security — No Service Account Required**
The agent authenticates as the actual user, not as a privileged service account. This is intentional and correct. The agent:

- Calls GET /api/slots without any token (public endpoint)
- Obtains a user JWT by calling POST /api/auth/login with user credentials
- Uses that JWT for all subsequent user-scoped operations

This means the agent inherits the user's permissions exactly. A ROLE\_CUSTOMER user via the agent cannot access provider or admin endpoints. No security changes required on the Java side.

|<p>**Security Note**</p><p>The agent handles user credentials in memory only during the conversation turn. Credentials are never logged, stored in a database, or persisted across sessions. The JWT token is held in the LangChain agent's scratchpad memory for the duration of the session only.</p>|
| :- |


## **3.6 Optional — Add a Dedicated AI Agent Endpoint (Future)**
This is NOT required for the current implementation but is the production-grade long-term approach. Instead of the agent calling multiple Java endpoints, expose a single compound endpoint:

POST /api/agent/search-and-book

This endpoint accepts structured intent data from the Python agent and executes the full booking flow atomically in Java. Benefits: fewer network round trips, single transaction boundary, cleaner audit trail.

Defer this to v2.0 after the agent is proven in production.


# **4. Python AI Agent Layer — Full Specification**
## **4.1 Project Structure**
The ai-agent/ directory lives alongside the existing backend/ and frontend/ directories in the mono-repo root:

SecureAppointmentBookingSystem/

├── backend/                    # Existing Spring Boot project

├── frontend/                   # Existing React project

└── ai-agent/                   # NEW — Python AI layer

`    `├── main.py                 # FastAPI app entrypoint

`    `├── agent.py                # LangChain AgentExecutor builder

`    `├── tools.py                # 5 LangChain tools wrapping Java APIs

`    `├── prompts.py              # System prompt and prompt templates

`    `├── config.py               # Environment config with validation

`    `├── models.py               # Pydantic request/response schemas

`    `├── middleware.py           # Request logging, error handling

`    `├── requirements.txt        # Pinned dependencies

`    `├── .env.example            # Environment template

`    `└── README.md               # Developer setup guide


## **4.2 Technology Stack**

|**Component**|**Technology**|**Rationale**|
| :- | :- | :- |
|API Framework|FastAPI 0.111|Async, auto-docs via OpenAPI, Pydantic validation|
|ASGI Server|Uvicorn 0.29|Production-grade async server, reload support|
|AI Framework|LangChain 0.2|Tool-calling, ReAct agent loop, conversation memory|
|LLM|OpenAI GPT-4o-mini|Cost-efficient, strong tool-calling, low latency|
|Validation|Pydantic v2|Request/response schema enforcement|
|HTTP Client|requests 2.32|Synchronous calls to Java backend from tools|
|Config|python-dotenv 1.0|Environment variable loading from .env file|


## **4.3 LangChain Tools — Contract Specification**
Each tool is a Python function decorated with @tool. The docstring is the tool's contract — the LLM reads it to decide when and how to call the tool. Docstrings must be precise and unambiguous.

|**Tool Name**|**Java Endpoint**|**Inputs**|**Returns**|
| :- | :- | :- | :- |
|login\_user|POST /api/auth/login|email: str, password: str|LOGIN\_SUCCESS:{token} or error message|
|get\_available\_slots|GET /api/slots|date: str (optional), provider\_name: str (optional)|Formatted list of slots with IDs, times, availability|
|book\_appointment|POST /api/appointments|slot\_id: int, jwt\_token: str|Confirmation string or error|
|get\_my\_appointments|GET /api/appointments/upcoming|jwt\_token: str|Formatted list of upcoming appointments|
|cancel\_appointment|DELETE /api/appointments/{id}|appointment\_id: int, jwt\_token: str|Success confirmation or error|


## **4.4 Agent Behavior Specification**
### **4.4.1 ReAct Agent Loop**
The agent uses the ReAct (Reason + Act) pattern. On each turn:

- Thought: LLM reasons about what to do next based on conversation history and available tools
- Action: LLM selects a tool and provides input parameters
- Observation: Tool executes and returns result
- Repeat until LLM produces a Final Answer without calling another tool

### **4.4.2 Conversation State Management**
Conversation history is maintained client-side in the React component and sent with every request. The agent receives the full conversation context on each turn. This is stateless server-side — no session storage, no Redis required for v1.0.

|<p>**Tradeoff Acknowledged**</p><p>Client-side history has a context window limit. At approximately 20 conversation turns, older history should be truncated from the front to stay within GPT-4o-mini's token limit. The React component should implement history trimming at 15 turns.</p>|
| :- |

### **4.4.3 Safety Guards**
- Max iterations: 8 — prevents infinite tool-calling loops
- handle\_parsing\_errors: True — graceful recovery from LLM output format errors
- Temperature: 0 — deterministic tool selection, no creative deviation
- Credentials never echoed back in agent responses
- User must confirm slot selection before book\_appointment is called


## **4.5 API Contract — POST /chat**
### **Request Schema**
{

`  `"message": "Book me an appointment for tomorrow",

`  `"history": [

`    `{ "role": "user",      "content": "Show me available slots" },

`    `{ "role": "assistant", "content": "Here are the available slots..." }

`  `]

}

### **Response Schema**
{

`  `"reply": "I found 3 available slots for tomorrow. Slot ID 7 with..."

}

### **Error Response**
{

`  `"detail": "Internal agent error: <message>"

}


## **4.6 Configuration — Environment Variables**

|**Variable**|**Default**|**Description**|
| :- | :- | :- |
|OPENAI\_API\_KEY|Required — no default|OpenAI API key for GPT-4o-mini|
|JAVA\_API\_BASE\_URL|http://localhost:8080|Base URL of the Spring Boot backend|
|AGENT\_MAX\_ITERATIONS|8|Max LangChain ReAct loop iterations|
|AGENT\_TEMPERATURE|0|LLM temperature — 0 for determinism|
|LOG\_LEVEL|INFO|Python logging level (DEBUG for verbose)|
|ALLOWED\_ORIGINS|http://localhost:5173|Comma-separated CORS origins|


# **5. React Frontend — Required Changes**
## **5.1 New Component: AiBookingChat.jsx**
A self-contained chat component that handles the full AI conversation. Drop it into src/components/ and add a route. No changes to existing components required.

The component manages:

- Local conversation history state (useState)
- API calls to FastAPI /chat endpoint
- Message rendering with role-based bubble styling
- Typing indicator while agent is reasoning
- Quick action buttons for common intents
- Auto-scroll to latest message
- History trimming at 15 turns to stay within LLM context window


## **5.2 Routing**
Add to your existing React Router configuration:

import AiBookingChat from '../components/AiBookingChat';

// Inside your <Routes>:

<Route path='/ai-assistant' element={<AiBookingChat />} />

Add a navigation entry in the client dashboard sidebar or navbar pointing to /ai-assistant. Label it 'AI Assistant' or 'Book with AI'.


## **5.3 API Base URL Configuration**
Do not hardcode localhost:8001 in the component. Use an environment variable:

\# In frontend/.env.local:

VITE\_AI\_API\_URL=http://localhost:8001

// In AiBookingChat.jsx:

const AI\_API = import.meta.env.VITE\_AI\_API\_URL || 'http://localhost:8001';


# **6. Java ↔ Python Sync Matrix**
This table is the authoritative contract between the two services. If either side changes a field name, endpoint path, or response structure, this table must be updated first.

|**Java Contract**|**HTTP Method**|**Python Tool**|**Critical Fields**|
| :- | :- | :- | :- |
|/api/auth/login|POST|login\_user|Request: email, password | Response: token|
|/api/slots|GET|get\_available\_slots|Response: content[].id, startTime, endTime, bookedCount, capacity, provider.name|
|/api/appointments|POST|book\_appointment|Request: slotId | Header: Authorization Bearer | Response: id, status, slot.startTime|
|/api/appointments/upcoming|GET|get\_my\_appointments|Header: Authorization Bearer | Response: id, status, slot.startTime, slot.provider.name|
|/api/appointments/{id}|DELETE|cancel\_appointment|Header: Authorization Bearer | Response: 200 OK|


|<p>**Contract Versioning Rule**</p><p>Any change to the fields listed in the 'Critical Fields' column of either service must be communicated to the other service owner before deployment. In production, these contracts should be enforced via OpenAPI schema validation in the CI/CD pipeline.</p>|
| :- |


# **7. Production-Grade Engineering Practices**
## **7.1 Error Handling Strategy**

|**Failure Mode**|**Layer**|**Handling Strategy**|
| :- | :- | :- |
|Java backend down|Python tools|requests timeout=10s, return user-friendly error string to agent|
|Invalid credentials|login\_user tool|Parse HTTP 401, return 'Login failed' — agent tells user to recheck credentials|
|Slot no longer available|book\_appointment tool|Parse HTTP 400/409 from Java, surface specific reason to user|
|LLM API timeout|AgentExecutor|handle\_parsing\_errors=True catches it, FastAPI returns 500 with detail|
|Agent infinite loop|AgentExecutor|max\_iterations=8 hard stops the loop and returns partial answer|
|Missing OPENAI\_API\_KEY|app startup|config.py validates on startup and raises RuntimeError before serving requests|


## **7.2 Logging Strategy**
In development, verbose=True in AgentExecutor prints the full ReAct reasoning chain to stdout. This is intentional — show this during demo interviews.

In production, set verbose=False and implement structured logging:

- Log each /chat request with a unique request\_id, user message length, and response time
- Log each tool invocation with tool name, input params (mask credentials), and execution time
- Log agent errors with full stack trace
- Never log raw credentials or JWT tokens


## **7.3 Security Hardening**
- **Credential handling:** Passwords are passed to the agent in plain text over the internal network. Acceptable for v1 demo. For production, implement a pre-auth flow where the React app obtains the JWT directly and passes only the token to the agent.
- **Rate limiting:** Add a per-IP rate limit on /chat using slowapi (pip install slowapi). Limit to 30 requests/minute to prevent LLM cost abuse.
- **Input sanitization:** Pydantic validates all inputs. Additionally, limit message length to 1000 characters in the ChatRequest schema to prevent prompt injection via oversized inputs.
- **HTTPS in production:** Run FastAPI behind an nginx reverse proxy with SSL termination. Never expose port 8001 directly to the internet.


## **7.4 Cost Management**
GPT-4o-mini pricing (as of 2026): approximately $0.15 per million input tokens, $0.60 per million output tokens. A typical booking conversation is 5-8 turns at roughly 2,000 tokens total. Cost per booking conversation: under $0.001.

Cost controls to implement:

- max\_iterations=8 caps token consumption per request
- History trimming at 15 turns prevents context window bloat
- max\_tokens=1000 in OpenAI call caps output length
- Log token usage from OpenAI API response headers for monitoring


## **7.5 Testing Strategy**

|**Test Type**|**Tool**|**What to Test**|
| :- | :- | :- |
|Unit|pytest|Each tool function in isolation with mocked HTTP responses|
|Integration|pytest + running Java|Full booking flow — login, get slots, book, verify in DB|
|Agent behavior|LangChain test utils|Test agent selects correct tools for given natural language inputs|
|API contract|FastAPI TestClient|POST /chat returns correct schema, handles errors|
|Load|locust|100 concurrent users, measure agent response latency|


# **8. Implementation Roadmap**
## **8.1 Phase 1 — Core Agent (Day 1)**

|**#**|**Task**|**Owner**|**Status**|
| :- | :- | :- | :- |
|1|Create ai-agent/ directory and project scaffold|Python|TODO|
|2|Install requirements and configure .env|Python|TODO|
|3|Implement 5 LangChain tools in tools.py|Python|TODO|
|4|Build AgentExecutor in agent.py|Python|TODO|
|5|Implement POST /chat endpoint in main.py|Python|TODO|
|6|Verify Java login response field name is 'token'|Java|TODO|
|7|Seed test users (CLIENT role) and 3+ future slots in DB|Java|TODO|
|8|Test /chat via FastAPI Swagger UI at localhost:8001/docs|Python|TODO|


## **8.2 Phase 2 — Frontend Integration (Day 2)**

|**#**|**Task**|**Owner**|**Status**|
| :- | :- | :- | :- |
|9|Add AiBookingChat.jsx to frontend/src/components/|React|TODO|
|10|Add /ai-assistant route to React Router|React|TODO|
|11|Add VITE\_AI\_API\_URL to frontend/.env.local|React|TODO|
|12|Add 'AI Assistant' link in client dashboard nav|React|TODO|
|13|Update Java CORS to include localhost:8001|Java|TODO|
|14|End-to-end demo flow test: browse → pick → login → book|All|TODO|


## **8.3 Phase 3 — Polish and Demo Prep (Day 3)**

|**#**|**Task**|**Owner**|**Status**|
| :- | :- | :- | :- |
|15|Verify providerName appears in slot list responses|Java|TODO|
|16|Implement history trimming at 15 turns in React|React|TODO|
|17|Add message length validation (max 1000 chars) to ChatRequest|Python|TODO|
|18|Record 2-minute Loom demo with terminal visible|All|TODO|
|19|Push to GitHub with README including architecture diagram|All|TODO|
|20|Update resume with Python, FastAPI, LangChain, Agentic AI|Career|TODO|


# **9. Interview Reference — Technical Talking Points**

|<p>**Usage**</p><p>This section is for interview preparation only. Memorize the answers to these questions cold — they will be asked.</p>|
| :- |

## **9.1 Core Concepts You Must Own**
- **What is an AI agent?:** An LLM that can reason about what actions to take and use tools to complete a goal, rather than just generating text. It operates in a loop: think, act, observe, repeat.
- **What is ReAct?:** Reason + Act. The agent alternates between reasoning steps (what should I do next?) and action steps (call this tool with these inputs). LangChain implements this loop.
- **What is LangChain?:** A Python framework for building LLM-powered applications. It provides abstractions for tool-calling, conversation memory, agent loops, and prompt management.
- **What is FastAPI?:** A modern Python web framework for building APIs. It uses Pydantic for validation and generates OpenAPI docs automatically. It is async-first and significantly faster than Flask.
- **Why Python for AI on top of a Java backend?:** The AI/ML ecosystem — LangChain, HuggingFace, PyTorch, OpenAI SDK — is Python-first. Running a thin Python AI middleware on top of a robust Java business logic layer is a real-world production pattern used by companies like Uber, Airbnb, and Netflix.

## **9.2 Architecture Defense**
- **Why not add AI directly to Spring Boot?:** LangChain4j exists but is immature compared to the Python ecosystem. The Python agent is a thin stateless service — it holds no data, runs no business logic. Keeping it separate follows the single responsibility principle and makes it independently deployable and scalable.
- **What happens if the Python agent goes down?:** The Java backend and React frontend continue to operate normally. Users lose AI-assisted booking but can still use the standard UI. The AI layer has zero coupling with the core system.
- **How does security work?:** The agent authenticates as the actual user using their JWT token. It inherits their permissions exactly. No privileged service accounts, no elevated access.

## **9.3 What Would You Improve Next?**
- Stream responses using FastAPI StreamingResponse and LangChain streaming callbacks — eliminates the wait for the agent to finish thinking
- Pre-authentication — React obtains JWT directly, passes only the token to the agent, so credentials never transit through Python
- Vector database (Pinecone or pgvector) for semantic slot search — find 'afternoon slots near downtown' without structured filters
- Conversation memory persistence in Redis — users can resume conversations across sessions
- Docker Compose for the full three-service stack — one command to start everything


# **10. Appendix — Startup Commands**
## **Start Everything (Development)**
Terminal 1 — Java Backend:

cd backend

./mvnw spring-boot:run

Terminal 2 — Python AI Agent:

cd ai-agent

pip install -r requirements.txt

python main.py

Terminal 3 — React Frontend:

cd frontend

npm install

npm run dev

Verify all three services:

http://localhost:8080/swagger-ui.html   # Java API docs

http://localhost:8001/docs              # Python agent API docs

http://localhost:5173                   # React frontend


## **Demo Seed Data**
Before the demo, ensure the database has:

- At least 1 PROVIDER user with profile complete (name visible)
- At least 3 future TimeSlots created by that provider (use Swagger UI)
- At least 1 CLIENT user with known credentials for live demo login

|<p>**Final Note**</p><p>The strength of this project in an interview is not the code — it is your ability to explain the architecture, justify every decision, and articulate what you would do differently at scale. The code is just the proof that you built it.</p>|
| :- |

AI Appointment Agent PRD  |  Confidential  |  Page 
