# AI Agent System — Claude Code Prompt

> Paste this into your Claude Code CLI as the initial prompt.

---

```
Build a multi-agent AI system powered by Ollama with three specialized agents, a full browser automation pipeline, and a real-time frontend dashboard.

## Hardware Constraint
- GPU: NVIDIA RTX 4060 8GB VRAM
- Only ONE model can be loaded in VRAM at a time
- Use a single model (qwen2.5-coder:7b, ~4.5GB VRAM) for all agents, differentiated by system prompts
- Set OLLAMA_NUM_PARALLEL=1 to avoid OOM
- Use num_ctx=4096 to keep memory usage safe
- If a larger model is needed, offload layers to CPU via num_gpu in Ollama modelfile
- Implement agent queue so only one agent runs inference at a time (no concurrent LLM calls)

## Design Philosophy — OpenClaw-Inspired Architecture
This system should follow the same architectural patterns used by modern agent frameworks like OpenClaw, Browser Use, and Skyvern:

- **Gateway Layer**: A central orchestrator that receives user input, determines intent, routes to the correct agent, and manages session state.
- **ReAct Loop**: Each agent operates in a Reason → Act → Observe loop. The LLM reasons about the current state, picks a tool/action, executes it, observes the result, and repeats until the goal is met or max iterations reached.
- **Tool Layer**: Agents don't just generate text — they call tools. Each agent has a defined set of tools (browser actions, file system, code execution, shell commands) exposed as structured function schemas.
- **Skill System**: Domain-specific expertise loaded on demand via system prompt injection. A scraping skill, a coding skill, a PM skill — each is a prompt + tool set that can be hot-swapped.
- **Persistent Memory**: Agent context survives across sessions. Conversation history, extracted data, learned selectors, and task state stored in SQLite and loaded into context on resume.
- **Proactive Scheduling**: Agents can run on cron schedules (e.g., scrape prices daily at 6AM), not just on-demand.

## Agents

### 1. Product Manager Agent
- Takes a high-level product goal or user story
- Breaks it into detailed technical requirements and acceptance criteria
- Outputs a structured task spec (markdown or JSON) for the Coding Agent
- System prompt optimized for planning/decomposition
- Tools: file_write (write specs), task_create (create tasks in the task queue)

### 2. Coding Agent
- Receives task specs from PM Agent
- Generates code, writes files, runs commands
- Can read existing codebase for context
- Self-reviews and iterates on its own output (run → check errors → fix → repeat)
- System prompt optimized for code generation
- Tools: file_read, file_write, shell_exec, code_lint, code_test

### 3. Scraping Agent (Full Browser Control Pipeline)
- NOT just an LLM parser — this is a full autonomous browser pilot
- Receives a natural language scraping goal and executes end-to-end
- System prompt optimized for web navigation, observation, and extraction
- This is the core agent — the most complex one

#### Browser Control Pipeline (ReAct Loop)
The scraping agent operates as a continuous ReAct loop with discrete stages:

**Stage 1: Planning**
- LLM receives the goal, generates a step-by-step navigation plan
- Output: ordered list of actions (go to URL, find search box, type query, click submit, wait for results, extract data, paginate)
- Plan is stored and can be revised mid-execution if the agent encounters unexpected state

**Stage 2: Observation**
- Agent captures current page state via:
  - DOM accessibility tree (primary, lightweight) — similar to how Browser Use and agent-browser extract page state as compact text (~200-400 tokens)
  - Screenshot → base64 → vision model fallback (only when DOM is insufficient, e.g. canvas-rendered content, icon-only buttons)
  - Console logs and network requests (detect API endpoints the site calls internally)
  - Current URL, page title, cookies, localStorage state
- Page state is summarized and fed back to the LLM as context

**Stage 3: Action Execution**
- LLM outputs a structured action from a defined tool schema (JSON function calling format):
  - click(selector) — click an element
  - type(selector, text) — fill input fields
  - scroll(direction, amount) — scroll the page
  - wait(seconds) — wait for dynamic content
  - wait_for_selector(selector, timeout) — wait for specific element to appear
  - hover(selector) — trigger hover menus/tooltips
  - select_option(selector, value) — dropdowns
  - press_key(key) — keyboard input (Enter, Escape, Tab)
  - navigate(url) — go to a URL
  - back() / forward() — browser history
  - extract(selector, schema) — extract data into Pydantic model
  - screenshot() — capture current state for debugging or vision model input
  - intercept_network(pattern) — capture XHR/fetch responses matching a pattern (steal API responses directly)
  - evaluate_js(code) — run arbitrary JS in page context
  - set_cookie(name, value, domain) — manage cookies
  - get_cookies() — dump current cookies
- Actions are executed via Camoufox (Playwright API underneath)

**Stage 4: Evaluation**
- After each action, agent observes the new page state
- LLM evaluates: did the action succeed? unexpected popup? captcha? login wall? cloudflare challenge?
- Decision tree: continue plan → retry action → adapt plan → escalate → abort
- Max retries per action: configurable (default 3)
- Max total iterations per task: configurable (default 50)

**Stage 5: Data Extraction**
- Once target content is reached, LLM generates extraction logic
- Structured output via Pydantic models
- Handles tables, lists, nested data, pagination
- Validates extracted data against schema before storing

**Stage 6: Pagination & Crawl Loop**
- Agent autonomously detects pagination (next button, infinite scroll, URL patterns, load more buttons)
- Continues extraction across pages until completion criteria met (max pages, no more data, timeout)
- Deduplication of extracted records

#### Network Interception (Smart Mode)
- Before brute-force DOM scraping, agent inspects network requests during page load
- If the site loads data via XHR/fetch API calls, intercept and use those directly
- This is faster, cleaner, and less detectable than DOM scraping
- LLM decides: use intercepted API data vs DOM extraction based on what's available
- Can replay API calls with modified parameters (e.g., change page number, date range)

#### Error Recovery & Self-Healing
- If a selector breaks (site changed), LLM attempts to find the new selector from current DOM
- Cookie/session expiry → re-authenticate if credentials provided
- Captcha detected → pause and notify user via frontend (or integrate solver if available)
- Rate limited → back off with exponential delay
- Anti-bot challenge (Cloudflare, DataDome, AWS WAF) → log and notify, optionally retry with different fingerprint
- Crash recovery → persist pipeline state to SQLite, resume from last checkpoint

#### Selector Strategy
- Prefer data-testid, aria-label, role-based selectors over fragile CSS paths
- Fallback chain: data-testid → aria-label → text content → CSS selector → XPath
- LLM can generate new selectors on the fly if stored ones break

## Architecture
- Python 3.11+, async throughout
- FastAPI API layer to interact with all agents
- Agent orchestrator with a sequential execution queue (one LLM call at a time to respect 8GB VRAM)
- Ollama OpenAI-compatible endpoint (http://localhost:11434/v1)
- Each agent has its own system prompt, tools, and output schema
- Agents communicate via a shared message/task queue (in-memory for MVP, Kafka-ready interface)
- WebSocket server (FastAPI WebSocket or Socket.IO) for real-time frontend updates

## Agent Communication Flow
PM Agent → writes spec → Coding Agent picks it up → writes code
PM Agent → defines scraping target → Scraping Agent executes → returns data
Coding Agent can call Scraping Agent as a tool if it needs web data
Any agent can emit status events to the frontend via WebSocket

## Core Infrastructure
- Pydantic models for inter-agent messages (TaskSpec, CodeOutput, ScrapeResult)
- Pydantic models for browser actions (ActionClick, ActionType, ActionScroll, ActionExtract, etc.)
- Pydantic models for ReAct loop (Thought, Action, Observation, AgentStep)
- structlog for structured logging
- Config via env vars (OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_NUM_CTX, MAX_ITERATIONS, etc.)
- Task state machine: pending → planning → executing → extracting → paginating → done / failed
- SQLite for task/history persistence, pipeline checkpoint/resume, and agent memory
- Alembic for database migrations

## VRAM Management
- Implement an async semaphore/lock around all Ollama calls (asyncio.Semaphore(1))
- Add a model warmup check on startup (verify model fits in VRAM)
- Log VRAM usage via nvidia-smi subprocess calls
- Graceful fallback: if inference fails with OOM, retry with reduced num_ctx (2048)
- Model unload endpoint: POST /api/generate with keep_alive=0 to free VRAM when switching tasks

## Anti-bot (Scraping Agent)
- Camoufox browser context with full fingerprint spoofing
- Randomized human-like delays between actions (gaussian distribution, not fixed sleep)
- User agent rotation from a realistic pool
- Mouse movement simulation (bezier curves, don't teleport clicks)
- Randomized viewport sizes within realistic ranges
- TLS fingerprint management (JA3/JA4 aware)
- Proxy support (HTTP/SOCKS5, rotation interface for BrightData or residential proxies)
- Respect robots.txt optionally (configurable flag)

## Frontend — Chat + Task Dashboard

### Tech Stack
- Next.js 15 (App Router) + TypeScript
- Tailwind CSS + shadcn/ui for components
- Zustand for client state management
- WebSocket (native WebSocket API) for real-time updates from backend
- TanStack Query v5 for REST API calls (task history, agent config)

### Layout (Split View — Resizable Panels)
Left panel: Agent Chat Interface
Right panel: Task Pipeline Dashboard

### Chat Interface (Left Panel)
- Chat input at the bottom with send button, message history scrolling up
- User sends natural language commands like:
  - "Scrape all flight prices from Traveloka CGK→DPS for June 1-7"
  - "Build me a REST API for user management"
  - "Create a PRD for a hotel price comparison feature"
- Messages are routed to the appropriate agent (PM, Coding, Scraping) based on intent — the gateway LLM call classifies intent
- Agent responses stream back in real-time via WebSocket
- Each message shows:
  - Sender badge (You / PM Agent / Coding Agent / Scraping Agent) with distinct colors
  - Timestamp
  - Message content (markdown rendered)
  - For scraping agent: inline screenshots of what the browser is seeing at each step (thumbnail, click to expand)
  - For coding agent: code blocks with syntax highlighting and copy button
  - For PM agent: structured spec cards with acceptance criteria checkboxes
- Chat history persisted in SQLite, loadable on page refresh
- Agent selector dropdown to force-route to a specific agent

### Task Pipeline Dashboard (Right Panel)
- When a chat command triggers a task, a task card appears in the dashboard
- Each task card shows:
  - Task ID and title (derived from the command)
  - Agent assigned (PM / Coding / Scraping) with icon
  - Status badge with real-time updates:
    - 🟡 Queued
    - 🔵 Planning (agent is reasoning about the approach)
    - 🟢 Executing (with step counter: "Step 3/12" and current action description)
    - 🟠 Extracting (data being pulled)
    - 🔴 Failed (with error message, expandable stack trace)
    - ⏸️ Paused (waiting for user input, e.g. captcha)
    - ✅ Done
  - Progress bar showing pipeline stage
  - Expandable detail section showing:
    - ReAct loop visualization: each iteration as a card showing Thought → Action → Observation
    - Action log timeline: "Clicked search button", "Typing 'CGK' into origin field", "Waiting for results..."
    - Screenshots captured at each step (thumbnail gallery, click to expand)
    - Network requests intercepted (collapsible JSON viewer)
    - Extracted data preview (JSON tree viewer or auto-formatted table)
    - Agent's internal reasoning/thoughts (collapsible, for debugging)
  - Duration timer (elapsed time, live updating)
  - Token usage counter (total tokens consumed by this task)
  - Actions: Pause / Resume / Cancel / Retry / Download Results (JSON/CSV)

### Real-time Updates via WebSocket
- Backend emits events for every state change:
  - task_created, task_status_changed
  - agent_thinking (with thought text)
  - agent_action (with action type and parameters)
  - agent_observation (with page state summary)
  - screenshot_captured (with base64 image)
  - data_extracted (with partial results)
  - error_occurred (with error details)
  - task_completed (with final results)
- Frontend Zustand store subscribes to WebSocket and updates UI reactively
- Reconnection logic with exponential backoff on WebSocket disconnect

### Additional Frontend Features
- Dark/light theme toggle (persist preference)
- Task history page: list of all past tasks with status, duration, results
- Settings page: configure Ollama endpoint, model, proxy settings, anti-bot parameters
- Export: download extracted data as JSON or CSV
- Responsive layout for desktop (primary target)

## Project Structure

```
ai-agent-scraper/
├── backend/
│   ├── main.py                    # FastAPI app entry point
│   ├── config.py                  # Environment config with pydantic-settings
│   ├── database.py                # SQLite + SQLAlchemy setup
│   ├── models/
│   │   ├── task.py                # Task, AgentStep, ScrapeResult ORM models
│   │   ├── message.py             # Chat message ORM model
│   │   └── schemas.py             # Pydantic request/response schemas
│   ├── agents/
│   │   ├── base.py                # Base agent class with ReAct loop
│   │   ├── orchestrator.py        # Gateway: intent classification + routing + VRAM queue
│   │   ├── pm_agent.py            # PM agent: system prompt + tools
│   │   ├── coding_agent.py        # Coding agent: system prompt + tools
│   │   ├── scraping_agent.py      # Scraping agent: system prompt + tools
│   │   └── prompts/
│   │       ├── pm_system.md       # PM system prompt
│   │       ├── coder_system.md    # Coder system prompt
│   │       └── scraper_system.md  # Scraper system prompt
│   ├── browser/
│   │   ├── controller.py          # Camoufox browser lifecycle management
│   │   ├── actions.py             # Action execution layer (click, type, scroll, etc.)
│   │   ├── observer.py            # Page state capture (DOM tree, screenshot, network)
│   │   ├── interceptor.py         # Network request interception and API response capture
│   │   └── stealth.py             # Anti-bot: fingerprint, delays, mouse simulation
│   ├── pipeline/
│   │   ├── planner.py             # LLM planning stage
│   │   ├── executor.py            # ReAct action loop with evaluation
│   │   ├── extractor.py           # Data extraction and schema validation
│   │   ├── paginator.py           # Pagination detection and crawl loop
│   │   └── checkpoint.py          # State persistence for crash recovery/resume
│   ├── tools/
│   │   ├── browser_tools.py       # Tool schemas for browser actions
│   │   ├── file_tools.py          # Tool schemas for file operations
│   │   ├── shell_tools.py         # Tool schemas for shell commands
│   │   └── registry.py            # Tool registry: name → function mapping
│   ├── llm/
│   │   ├── client.py              # Ollama OpenAI-compatible client wrapper
│   │   ├── vram_manager.py        # VRAM semaphore, OOM fallback, nvidia-smi logging
│   │   └── function_calling.py    # Parse LLM output into structured tool calls
│   ├── websocket/
│   │   ├── manager.py             # WebSocket connection manager
│   │   └── events.py              # Event types and emission helpers
│   ├── api/
│   │   ├── chat.py                # POST /chat, GET /messages
│   │   ├── tasks.py               # GET /tasks, POST /tasks/{id}/pause, etc.
│   │   ├── agents.py              # GET /agents, agent config endpoints
│   │   └── ws.py                  # WebSocket endpoint /ws
│   ├── migrations/                # Alembic migrations
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx               # Main split-view layout
│   │   ├── settings/
│   │   │   └── page.tsx           # Settings page
│   │   └── history/
│   │       └── page.tsx           # Task history page
│   ├── components/
│   │   ├── chat/
│   │   │   ├── ChatPanel.tsx      # Left panel container
│   │   │   ├── ChatInput.tsx      # Message input with send button
│   │   │   ├── ChatMessage.tsx    # Single message bubble with agent badge
│   │   │   ├── AgentBadge.tsx     # Colored agent identifier
│   │   │   └── ScreenshotInline.tsx # Inline screenshot thumbnail
│   │   ├── dashboard/
│   │   │   ├── TaskPanel.tsx      # Right panel container
│   │   │   ├── TaskCard.tsx       # Individual task card with status
│   │   │   ├── TaskProgress.tsx   # Progress bar and step counter
│   │   │   ├── ActionLog.tsx      # Timeline of agent actions
│   │   │   ├── ReActViewer.tsx    # Thought → Action → Observation cards
│   │   │   ├── DataPreview.tsx    # JSON tree or table view of results
│   │   │   └── ScreenshotGallery.tsx # Thumbnail grid of captured screenshots
│   │   ├── layout/
│   │   │   ├── SplitView.tsx      # Resizable left/right panels
│   │   │   ├── Header.tsx         # Top nav with theme toggle, settings link
│   │   │   └── AgentSelector.tsx  # Dropdown to force-route to agent
│   │   └── ui/                    # shadcn/ui components
│   ├── stores/
│   │   ├── chatStore.ts           # Zustand: messages, active agent
│   │   ├── taskStore.ts           # Zustand: tasks, status updates
│   │   └── wsStore.ts             # Zustand: WebSocket connection, event handling
│   ├── hooks/
│   │   ├── useWebSocket.ts        # WebSocket connection + reconnect logic
│   │   └── useTaskUpdates.ts      # Subscribe to task events
│   ├── lib/
│   │   ├── api.ts                 # REST API client (TanStack Query)
│   │   └── types.ts               # TypeScript types matching backend schemas
│   ├── package.json
│   ├── tailwind.config.ts
│   └── tsconfig.json
├── docker-compose.yml             # Backend + Frontend + Ollama services
├── .env.example
└── README.md
```

## Docker Compose Setup
- Service 1: backend (FastAPI, port 8000)
- Service 2: frontend (Next.js, port 3000)
- Service 3: ollama (Ollama server, port 11434, GPU passthrough with nvidia runtime)
- Shared volume for SQLite database
- Environment variables from .env file

## Getting Started Flow
1. docker-compose up
2. Ollama auto-pulls qwen2.5-coder:7b on first run
3. Frontend loads at localhost:3000
4. User types a command in chat → agent picks it up → task appears in dashboard → real-time updates flow

Start with project structure, then implement in this order:
1. LLM client + VRAM manager
2. Base agent with ReAct loop
3. Tool registry + browser tools
4. Browser controller (Camoufox)
5. Scraping agent pipeline (plan → observe → act → evaluate → extract → paginate)
6. PM and Coding agents
7. Orchestrator (gateway + intent routing)
8. FastAPI endpoints + WebSocket
9. Frontend: chat panel
10. Frontend: task dashboard
11. Docker compose

Give me a working MVP I can iterate on.
```
