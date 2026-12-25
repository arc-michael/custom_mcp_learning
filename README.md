# context-mcp — Albert, Local Coding Assistant with Safe File Access

A local MCP (Model Context Protocol) server + chat client for a coding assistant named
**Albert**. The project combines four components: an MCP server with safe file read/write
tools, a chat client connected to a local model via Ollama, an automatic two-tier memory
system (short-term and long-term), and a security layer for file access based on block rules.

Everything runs locally: no data leaves the machine, the LLM is served by Ollama, and every
file access is validated by a policy layer before touching the disk.

## Portfolio Highlights

This project demonstrates skills relevant to backend / AI engineering work:

| Aspect | What this project delivers |
|---|---|
| LLM tool-calling integration | OpenAI-format `tool_calls` loop executed against an MCP server over stdio |
| Client–server architecture | MCP protocol (JSON-RPC over stdio) with `initialize` → `list_tools` → `call_tool` lifecycle |
| Security by design | File policy layer: root allowlist, path traversal checks, file/extension/directory blocklists |
| Prompt-layer defense | Security rules injected into tool docstrings so the model reads them as context |
| Memory management | Short-term window (JSON) + long-term summaries (SQLite) for small-context local models |
| Modern Python packaging | `uv`, `pyproject.toml`, entry-point scripts, Python 3.14 |

## Design System

This section documents the project's internal design system: the principles, patterns, and
conventions shared by every module. Any new code in this repository is expected to follow
the rules below.

### Design principles

1. **Security first, deny by default.** Every file access must pass through `blocked_rules.py`
   before any I/O happens. If a path is not provably safe, access is denied, not allowed.
2. **Single source of truth for policy.** Block rules are defined only in `blocked_rules.py`
   (`BLOCKED_FILES`, `BLOCKED_EXTENSIONS`, `BLOCKED_DIRS`, `ALLOWED_ROOTS`). Tool modules must
   never define their own rules.
3. **Layered defense.** Validation happens twice, through different mechanisms: hard path
   checks in code (the model cannot bypass them) and soft rule instructions in the tool
   docstring (read by the model as context). One layer failing does not open a hole in another.
4. **Automatic, not opt-in, memory.** The client invokes `AutoMemoryManager` before and after
   every turn. The model never needs to (and cannot) call a memory tool.
5. **Configuration via environment variables with safe defaults.** No secrets in code;
   endpoint and model can be swapped without touching source (`OLLAMA_BASE_URL`,
   `OLLAMA_MODEL`, `ALLOWED_ROOTS`).
6. **Tools never throw exceptions at the model.** Every failure is returned as a readable
   string so the tool-calling loop stays healthy when errors occur.

### Architecture patterns

```
Transport        Tool layer              Policy layer              Storage
─────────        ────────────            ─────────────             ────────
stdio JSON-RPC → server.py (registry) → blocked_rules.py        → filesystem
                 tools/read_context.py     resolve_target()
                 tools/write_context.py    is_allowed() + blocklists
                 utils/manager.py        → parent_memory/ (JSON + SQLite)
```

- **Tool registry.** `server.py` only registers modules; each file in `tools/` exports a
  single `<name>_tools(mcp)` function that mounts its tool via the `@mcp.tool()` decorator.
  Adding a new tool = adding one file under `tools/` plus one registration line in
  `server.py`. No tool logic is written directly in `server.py`.
- **Separate policy module.** `blocked_rules.py` exports the rule constants and two pure
  helpers (`resolve_target`, `is_allowed`). The module itself is listed in `BLOCKED_FILES`,
  so the AI cannot rewrite the rules it runs under.
- **Manager class for state.** `AutoMemoryManager` (`utils/manager.py`) is the sole owner of
  conversation state: the SQLite schema, the short-term window, and message assembly for the
  LLM. The client only calls its two public methods: `build_messages_for_llm()` and
  `save_turn()`.
- **Summarizer injection point.** `save_turn()` accepts an optional `summarizer_fn`; the
  default truncates to 500 characters. A smarter summarizer can be plugged in without
  changing the client.
- **The client as orchestrator.** `client.py` owns the session lifecycle: spawn the server
  (`uv run --project <root> context-mcp`), `initialize`, `list_tools`, convert MCP tool
  schemas to OpenAI function format, run the `tool_calls` loop, and persist memory. The
  server knows nothing about the LLM; the client knows nothing about file rules.

### Code and naming conventions

| Convention | Rule |
|---|---|
| Package layout | `src/context_mcp/` layout; subfolders `tools/` (MCP tools) and `utils/` (state & helpers) |
| Tool file naming | `<verb>_context.py` for tools touching project context (`read_context`, `write_context`) |
| Entry points | `context-mcp` (server), `context-mcp-chat` (client), declared in `[project.scripts]` |
| Tool & resource naming | snake_case, verb first (`read_context`, `write_context`, `add`); resources use URI schemes (`greeting://{name}`) |
| Tool docstrings | Written for two readers at once: humans and the model. Model-facing security rules are injected dynamically from the `blocked_rules.py` constants, never typed by hand |
| Error handling | `try/except` at the I/O boundary, return `"Access denied: ..."` / `"error: ..."` strings; no tracebacks leak into the chat loop |
| Configuration | `os.environ.get(NAME, default)` at module entry points; defaults are always local and safe |
| Runtime state storage | Only inside `parent_memory/` (that directory is also blocked from tool access) |
| Dead artifacts | Obsolete files unused by code (e.g. `src/memory.json`) are kept in the repo but noted in the README |

### Security conventions (the core of this design system)

The same rules apply to all file tools, current and future:

1. **Root boundary.** Relative paths are anchored to the project root; absolute paths are
   allowed only inside the project root or extra directories from `ALLOWED_ROOTS`
   (`:`-separated). Traversal outside a root is rejected by `is_allowed()`.
2. **Self-protection.** `server.py` and `blocked_rules.py` are listed in `BLOCKED_FILES`, so
   the AI cannot disable its own block rules through the write tool.
3. **Sensitive file blocklist.** `.env*`, private SSH keys (`id_rsa`, `id_ed25519`, etc.),
   `known_host`, `authorized_keys`.
4. **Extension blocklist.** `.pem`, `.key`, `.ppk`, `.pub`.
5. **Directory blocklist.** `.git`, `.ssh`, `.venv`, `__pycache__`, `parent_memory`.
6. **Refusal without leakage.** If the user asks to access a blocked target, the model is
   instructed to refuse without quoting the contents or the details of the rules (this
   instruction lives in the `write_context` docstring).

## Architecture

```mermaid
flowchart TB
    subgraph CLIENT["Client (context-mcp-chat)"]
        UI["Terminal chat loop<br/>(user input / print replies)"]
        MEM["AutoMemoryManager"]
        ST["short_term.json<br/>(last 2 turns of messages)"]
        LT["long_term.db<br/>(SQLite, conversation summaries)"]
        LLM["AsyncOpenAI client<br/>→ Ollama /v1"]
        UI --> MEM
        MEM --> ST
        MEM --> LT
        MEM --> LLM
    end

    subgraph SERVER["MCP Server 'albert' (context-mcp)"]
        TOOLS["MCP Tools"]
        RC["read_context"]
        WC["write_context"]
        ADD["add / greeting<br/>(tool &amp; resource demo)"]
        RULES["blocked_rules.py<br/>file security layer"]
        TOOLS --> RC
        TOOLS --> WC
        TOOLS --> ADD
        RC --> RULES
        WC --> RULES
        RULES --> FS[("Filesystem<br/>(project root + ALLOWED_ROOTS)")]
    end

    UI -- "spawn via uv run<br/>stdio (JSON-RPC)" --> SERVER
    LLM -- "HTTP: chat.completions<br/>+ tool_calls" --> OLLAMA["Ollama<br/>(qwen2.5:1.5b)"]
    OLLAMA -- "tool_calls" --> LLM
    LLM -- "session.call_tool()" --> TOOLS
    TOOLS -- "text results" --> LLM
```

Simplified ASCII version:

```
+---------------------------+        stdio (JSON-RPC)        +--------------------------+
|  CLIENT (client.py)      |  uv run --project <root> ...   |  MCP SERVER 'albert'     |
|                           | ------------------------------>|  (server.py)            |
|  AutoMemoryManager        |                                |                          |
|   |- short_term.json      |   session.call_tool(...)        |  read_context  ──┐       |
|   |- long_term.db (SQL)   | <------------------------------>|  write_context ──┼─> blocked_rules.py
|                           |        tool results (text)      |  add, greeting  ──┘       |
|  AsyncOpenAI ─────────────|──HTTP /v1──>  Ollama (qwen2.5:1.5b)                    |
+---------------------------+                                +--------------------------+
```

## Component Overview

### 1. Client (`src/context_mcp/client.py`)

Entry point `context-mcp-chat`. Uses `AsyncOpenAI` pointed at Ollama's OpenAI-compatible
endpoint (default `http://localhost:11434/v1`, model `qwen2.5:1.5b`). One chat session flows
like this:

1. Spawn the MCP server as a subprocess via `uv run --project <root> context-mcp` and
   connect over the **stdio** transport.
2. Call `session.initialize()` then `session.list_tools()` to fetch the tool list from the
   server, then convert it into OpenAI function schemas (`openai_tools`).
3. For each user input:
   - `AutoMemoryManager.build_messages_for_llm()` assembles the message list: system prompt +
     long-term summaries + short-term history + user input.
   - The messages are sent to the model. If the model replies with `tool_calls`, the client
     executes each tool via `session.call_tool()`, appends the result as a `tool`-role
     message, and calls the model again. This loop repeats until the model stops calling
     tools and produces a final answer. Tool arguments with invalid JSON are skipped with a
     diagnostic message instead of crashing.
   - `AutoMemoryManager.save_turn()` stores the question/answer pair automatically, with no
     memory tool call required from the model.

### 2. MCP server (`src/context_mcp/server.py`)

A server named `albert`, entry point `context-mcp`. It acts purely as a tool registry:

- `read_context(file_path)` — read a text file inside the project as context.
- `write_context(file_path, content)` — write/create a file inside the project. This tool's
  docstring is deliberately injected with security rules so the model reads them as part of
  the tool description.
- `add(a, b)` and the `greeting://{name}` resource — extra tool/resource examples.

### 3. Security layer (`src/context_mcp/blocked_rules.py`)

A single policy module (see the Design System section). All file tools call the same helpers
(`resolve_target` + `is_allowed` + blocklist checks) before touching the disk.

### 4. Automatic memory (`src/context_mcp/utils/manager.py`)

`AutoMemoryManager` (used by the client, not an MCP tool) keeps state under `parent_memory/`:

- **Short-term** — `short_term.json`: raw message history (window configured through
  `max_short_term`). Injected in full into the prompt each turn.
- **Long-term** — `long_term.db` (SQLite, `summaries` table): when the history exceeds the
  limit, older messages are compacted into one summary (default: a 500-character truncation,
  or an external summarizer function when supplied via `summarizer_fn`) and stored in
  SQLite. The three most recent summaries are inserted into the system prompt as
  `[Previous Conversation Summaries]`.

The effect: the context sent to the local model (which has a small context window) stays
compact, while longer history remains available.

## Directory Structure

```
projects_1/
├── pyproject.toml            # metadata, dependencies (mcp, httpx), entry points
├── README.md
├── parent_memory/            # memory state (created automatically while chatting)
│   ├── short_term.json       # most recent message history
│   └── long_term.db          # SQLite of older conversation summaries
├── skill/                    # (empty, reserved for additional skills)
└── src/
    ├── memory.json           # legacy artifact, not used by the code
    └── context_mcp/
        ├── __init__.py
        ├── server.py         # tool registry: 'albert' server + tool module registration
        ├── client.py         # chat client: Ollama + tool-call loop + memory
        ├── blocked_rules.py  # policy module: root allowlist + file blocklists
        ├── tools/
        │   ├── read_context.py
        │   ├── write_context.py
        │   └── memory_context.py   # (placeholder, contains no tool yet)
        └── utils/
            ├── manager.py    # AutoMemoryManager (short/long term)
            └── __init__.py
```

## Running

Prerequisite: Ollama running locally with model `qwen2.5:1.5b` (or set `OLLAMA_MODEL`).

```bash
# MCP server only
uv run context-mcp

# Chat client (spawns the server as a subprocess automatically)
uv run context-mcp-chat
```

Optional environment variables:

| Variable        | Default                       | Purpose                                       |
|-----------------|-------------------------------|-----------------------------------------------|
| `OLLAMA_BASE_URL`| `http://localhost:11434/v1`  | Ollama's OpenAI-compatible endpoint           |
| `OLLAMA_MODEL`  | `qwen2.5:1.5b`                | Model used by the client                       |
| `ALLOWED_ROOTS` | (empty)                       | Extra roots outside the project, `:`-separated |

## One Chat Turn, Step by Step

1. The user types input in the terminal.
2. The client assembles messages: system prompt + long-term summaries + short-term + user input.
3. The messages are sent to Ollama.
4. If the model requests a tool (`read_context`/`write_context`), the client forwards it to
   the MCP server over stdio; the server validates the path against `blocked_rules.py`
   before reading or writing the file. The result is returned to the model as text.
5. The model produces the final answer; the client prints it and stores this turn in
   `short_term.json` (and compacts it into `long_term.db` when the limit is exceeded).
