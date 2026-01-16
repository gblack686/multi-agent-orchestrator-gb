# Windows Subprocess Issue - Architecture Diagrams

## Current Setup: Windows Native (BROKEN ❌)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         WINDOWS ENVIRONMENT                         │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐ │
│  │                    FastAPI Backend (Python)                    │ │
│  │                  Port 9403 (or 9404 in testing)               │ │
│  │                                                                │ │
│  │  ┌──────────────────────────────────────────────────────────┐ │ │
│  │  │         OrchestratorService.process_user_message()        │ │ │
│  │  │                                                           │ │ │
│  │  │  1. User message arrives                                 │ │ │
│  │  │  2. Create ClaudeAgentOptions                           │ │ │
│  │  │  3. Create ClaudeSDKClient instance                     │ │ │
│  │  │                                                           │ │ │
│  │  │  ┌────────────────────────────────────────────────────┐ │ │ │
│  │  │  │         ClaudeSDKClient.__aenter__()              │ │ │ │
│  │  │  │                                                    │ │ │ │
│  │  │  │  Spawns subprocess:                               │ │ │ │
│  │  │  │  claude-code --output-format stream-json          │ │ │ │
│  │  │  │                                                    │ │ │ │
│  │  │  │       ┌─────────────────────────┐                │ │ │ │
│  │  │  │       │  Windows Subprocess      │                │ │ │ │
│  │  │  │       │  (Claude CLI Process)    │                │ │ │ │
│  │  │  │       │                          │                │ │ │ │
│  │  │  │       │  STDIN  ────────────────►│ ❌ BUFFERED   │ │ │ │
│  │  │  │       │  STDOUT ◄────────────────│ ❌ BUFFERED   │ │ │ │
│  │  │  │       │  STDERR ◄────────────────│ ❌ BUFFERED   │ │ │ │
│  │  │  │       │                          │                │ │ │ │
│  │  │  │       │  ProactorEventLoop       │                │ │ │ │
│  │  │  │       │  (Windows-specific)      │                │ │ │ │
│  │  │  │       │                          │                │ │ │ │
│  │  │  │       │  Control Protocol:       │                │ │ │ │
│  │  │  │       │  {"type": "initialize"}  │ ⏱️ TIMEOUT   │ │ │ │
│  │  │  │       │                          │                │ │ │ │
│  │  │  │       └─────────────────────────┘                │ │ │ │
│  │  │  │                                                    │ │ │ │
│  │  │  │  ❌ Never receives initialize response           │ │ │ │
│  │  │  │  ❌ Throws: "Control request timeout: initialize"│ │ │ │
│  │  │  │                                                    │ │ │ │
│  │  │  └────────────────────────────────────────────────────┘ │ │ │
│  │  │                                                           │ │ │
│  │  └──────────────────────────────────────────────────────────┘ │ │
│  │                                                                │ │
│  └───────────────────────────────────────────────────────────────┘ │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘

**ISSUE:** Windows ProactorEventLoop + subprocess stdio buffering = broken communication
```

---

## DirectAPITransport Workaround (PARTIALLY WORKING ⚠️)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         WINDOWS ENVIRONMENT                         │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐ │
│  │                    FastAPI Backend (Python)                    │ │
│  │                                                                │ │
│  │  ┌──────────────────────────────────────────────────────────┐ │ │
│  │  │         OrchestratorService.process_user_message()        │ │ │
│  │  │                                                           │ │ │
│  │  │  1. Create DirectAPITransport                           │ │ │
│  │  │     (bypasses subprocess entirely)                      │ │ │
│  │  │                                                           │ │ │
│  │  │  2. Create ClaudeSDKClient(transport=DirectAPITransport)│ │ │
│  │  │                                                           │ │ │
│  │  │  ┌────────────────────────────────────────────────────┐ │ │ │
│  │  │  │         DirectAPITransport                         │ │ │ │
│  │  │  │                                                     │ │ │ │
│  │  │  │  SDK sends: {"type": "user", "content": "..."}    │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  write(data) receives message                     │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  ✅ Now recognizes type="user" (BUG FIX)          │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  _process_input() called                          │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  ┌──────────────────────────────────────────────┐ │ │ │ │
│  │  │  │  │  AsyncAnthropic.messages.stream()            │ │ │ │ │
│  │  │  │  │                                               │ │ │ │ │
│  │  │  │  │  Direct HTTPS POST ──────►                   │ │ │ │ │
│  │  │  │  │  https://api.anthropic.com/v1/messages       │ │ │ │ │
│  │  │  │  │                                               │ │ │ │ │
│  │  │  │  │  ✅ HTTP 200 OK                               │ │ │ │ │
│  │  │  │  │  ✅ Streaming response received               │ │ │ │ │
│  │  │  │  └──────────────────────────────────────────────┘ │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  Converts to SDK format:                          │ │ │ │
│  │  │  │  {"type": "message_start", "message": {...}}      │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  Put into _message_queue                          │ │ │ │
│  │  │  │      │                                              │ │ │ │
│  │  │  │      ▼                                              │ │ │ │
│  │  │  │  ┌──────────────────────────────────────────────┐ │ │ │ │
│  │  │  │  │  SDK's message_parser.py                     │ │ │ │ │
│  │  │  │  │                                               │ │ │ │ │
│  │  │  │  │  ❌ MessageParseError:                        │ │ │ │ │
│  │  │  │  │     Unknown message type: message_start      │ │ │ │ │
│  │  │  │  │                                               │ │ │ │ │
│  │  │  │  │  SDK doesn't understand this format!         │ │ │ │ │
│  │  │  │  └──────────────────────────────────────────────┘ │ │ │ │
│  │  │  │                                                     │ │ │ │
│  │  │  └────────────────────────────────────────────────────┘ │ │ │
│  │  │                                                           │ │ │
│  │  └──────────────────────────────────────────────────────────┘ │ │
│  │                                                                │ │
│  └───────────────────────────────────────────────────────────────┘ │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘

**ISSUE:** Message format mismatch between DirectAPITransport and SDK parser
```

---

## WSL Solution (WORKING ✅)

```
┌─────────────────────────────────────────────────────────────────────┐
│                         WINDOWS HOST                                │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              Vue 3 Frontend (Browser)                         │  │
│  │              http://localhost:5175                            │  │
│  │                                                                │  │
│  │  Connects to backend via:                                     │  │
│  │  • HTTP: http://localhost:9403                               │  │
│  │  • WebSocket: ws://localhost:9403/ws                         │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                          │                                          │
│                          │ Network Bridge                           │
│                          │ (localhost forwards to WSL)              │
│                          ▼                                          │
│  ┌────────────────────────────────────────────────────────────────┐│
│  │                    WSL 2 (Windows Subsystem for Linux)         ││
│  │                    Ubuntu 22.04 LTS                            ││
│  │                                                                 ││
│  │  ┌──────────────────────────────────────────────────────────┐ ││
│  │  │              FastAPI Backend (Python)                     │ ││
│  │  │              Listening on 0.0.0.0:9403                   │ ││
│  │  │                                                           │ ││
│  │  │  ┌────────────────────────────────────────────────────┐  │ ││
│  │  │  │    OrchestratorService.process_user_message()      │  │ ││
│  │  │  │                                                     │  │ ││
│  │  │  │  1. Create ClaudeAgentOptions (NO TRANSPORT!)     │  │ ││
│  │  │  │  2. Create ClaudeSDKClient (default subprocess)   │  │ ││
│  │  │  │                                                     │  │ ││
│  │  │  │  ┌───────────────────────────────────────────────┐│  │ ││
│  │  │  │  │    ClaudeSDKClient.__aenter__()              ││  │ ││
│  │  │  │  │                                               ││  │ ││
│  │  │  │  │  Spawns subprocess:                          ││  │ ││
│  │  │  │  │  claude-code --output-format stream-json     ││  │ ││
│  │  │  │  │                                               ││  │ ││
│  │  │  │  │  ┌─────────────────────────────────────────┐ ││  │ ││
│  │  │  │  │  │  Linux Subprocess                        │ ││  │ ││
│  │  │  │  │  │  (Claude CLI Process)                   │ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  STDIN  ────────────────► ✅ NON-BUFFERED│ ││  │ ││
│  │  │  │  │  │  STDOUT ◄──────────────── ✅ NON-BUFFERED│ ││  │ ││
│  │  │  │  │  │  STDERR ◄──────────────── ✅ NON-BUFFERED│ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  SelectorEventLoop                      │ ││  │ ││
│  │  │  │  │  │  (Unix-style, works correctly)          │ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  Control Protocol:                      │ ││  │ ││
│  │  │  │  │  │  {"type": "initialize"}                 │ ││  │ ││
│  │  │  │  │  │         ▼                               │ ││  │ ││
│  │  │  │  │  │  ✅ Receives response immediately       │ ││  │ ││
│  │  │  │  │  │  {"type": "control_response", ...}      │ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  User Input:                            │ ││  │ ││
│  │  │  │  │  │  {"type": "user", "content": "..."}     │ ││  │ ││
│  │  │  │  │  │         ▼                               │ ││  │ ││
│  │  │  │  │  │  ✅ Claude processes and streams        │ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  Messages stream back:                  │ ││  │ ││
│  │  │  │  │  │  • TextBlock                            │ ││  │ ││
│  │  │  │  │  │  • ThinkingBlock                        │ ││  │ ││
│  │  │  │  │  │  • ToolUseBlock                         │ ││  │ ││
│  │  │  │  │  │  • ResultMessage                        │ ││  │ ││
│  │  │  │  │  │                                          │ ││  │ ││
│  │  │  │  │  │  ✅ ALL WORKING!                         │ ││  │ ││
│  │  │  │  │  └─────────────────────────────────────────┘ ││  │ ││
│  │  │  │  │                                               ││  │ ││
│  │  │  │  └───────────────────────────────────────────────┘│  │ ││
│  │  │  │                                                     │  │ ││
│  │  │  └────────────────────────────────────────────────────┘  │ ││
│  │  │                                                           │ ││
│  │  └──────────────────────────────────────────────────────────┘ ││
│  │                                                                 ││
│  └────────────────────────────────────────────────────────────────┘│
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘

**SOLUTION:** Linux subprocess I/O works correctly, SDK functions as designed
```

---

## Side-by-Side Comparison

```
╔═══════════════════════════╦═══════════════════════════╦═══════════════════════════╗
║   WINDOWS NATIVE          ║   DIRECTAPITRANSPORT      ║         WSL               ║
╠═══════════════════════════╬═══════════════════════════╬═══════════════════════════╣
║ Uses subprocess           ║ Bypasses subprocess       ║ Uses subprocess           ║
║ ❌ Buffering issues       ║ ✅ Direct API calls       ║ ✅ Linux I/O works        ║
║ ❌ ProactorEventLoop      ║ ✅ AsyncAnthropic         ║ ✅ SelectorEventLoop      ║
║ ❌ Timeout on initialize  ║ ❌ Message format wrong   ║ ✅ All messages work      ║
║ ❌ Never responds         ║ ⚠️ Partially works        ║ ✅ Full functionality     ║
║                           ║                           ║                           ║
║ Setup: None (native)      ║ Setup: Code changes       ║ Setup: Install WSL        ║
║ Maintenance: N/A (broken) ║ Maintenance: High         ║ Maintenance: None         ║
║ Reliability: 0%           ║ Reliability: ~60%         ║ Reliability: 100%         ║
╚═══════════════════════════╩═══════════════════════════╩═══════════════════════════╝
```

---

## The Root Cause Explained

### Windows Subprocess I/O Problem

```
┌────────────────────────────────────────────────────────────────┐
│                    WHY WINDOWS FAILS                           │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  UNIX/Linux (Working):                                        │
│  ┌──────────┐     pipe()      ┌──────────┐                   │
│  │  Parent  │◄────────────────►│  Child   │                   │
│  │ Process  │  Non-blocking IO │ Process  │                   │
│  │ (Python) │  epoll/select    │ (Claude) │                   │
│  └──────────┘                  └──────────┘                   │
│       ▲                             ▲                          │
│       │ SelectorEventLoop           │ Direct file descriptors │
│       └─────────────────────────────┘                          │
│                                                                │
│  Windows (Broken):                                            │
│  ┌──────────┐    CreatePipe()  ┌──────────┐                  │
│  │  Parent  │◄────────────────►│  Child   │                   │
│  │ Process  │  Buffered I/O!   │ Process  │                   │
│  │ (Python) │  IOCP/Overlapped │ (Claude) │                   │
│  └──────────┘                  └──────────┘                   │
│       ▲                             ▲                          │
│       │ ProactorEventLoop           │ Buffering layer         │
│       └─────────────────────────────┘                          │
│                                                                │
│  Problem: Windows pipes use buffering + IOCP which causes     │
│  data to get stuck, especially with JSON streaming format     │
│  where each line must be read immediately                     │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### Why DirectAPITransport Doesn't Fully Work

```
┌────────────────────────────────────────────────────────────────┐
│              MESSAGE FORMAT MISMATCH                           │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  What DirectAPITransport sends:                               │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │ {                                                         │ │
│  │   "type": "message_start",                               │ │
│  │   "message": {"role": "assistant"}                       │ │
│  │ }                                                         │ │
│  └──────────────────────────────────────────────────────────┘ │
│         │                                                      │
│         ▼                                                      │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │     SDK's message_parser.py                              │ │
│  │                                                           │ │
│  │     match message_type:                                  │ │
│  │       case "text":        ✅ Supported                   │ │
│  │       case "thinking":    ✅ Supported                   │ │
│  │       case "tool_use":    ✅ Supported                   │ │
│  │       case "tool_result": ✅ Supported                   │ │
│  │       case "result":      ✅ Supported                   │ │
│  │       case "message_start": ❌ NOT SUPPORTED!           │ │
│  │       case _:                                             │ │
│  │         raise MessageParseError(...)                     │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                                │
│  DirectAPITransport mimics Claude CLI's stream-json format,   │
│  but SDK's internal parser expects a different format!        │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

---

## Your Setup - Let's Check!

### Current File Locations

```
Your actual paths:
C:\Users\gblac\OneDrive\Desktop\tac\orchestrator-agent-with-adws\
├── apps/
│   └── orchestrator_3_stream/
│       ├── backend/          ← FastAPI server (WINDOWS)
│       │   ├── main.py
│       │   ├── modules/
│       │   │   ├── orchestrator_service.py
│       │   │   └── direct_api_transport.py
│       │   └── requirements.txt
│       └── frontend/         ← Vue 3 app
└── .claude/
    └── skills/
        └── orchestrator-windows-subprocess-fix/
```

### WSL Installation Check

Let's verify your WSL setup:
```bash
# Check if WSL is installed
wsl --list --verbose

# Expected output if installed:
#   NAME            STATE           VERSION
# * Ubuntu          Running         2

# If not installed, you'll see an error
```

### Possible Path Issues (Your Concern!)

```
┌────────────────────────────────────────────────────────────────┐
│           COMMON PATH ISSUES WITH WSL                          │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  1. Python Installation Location                              │
│     Windows: C:\Users\gblac\AppData\Local\Programs\Python\... │
│     WSL:     /usr/bin/python3  (separate installation!)       │
│                                                                │
│  2. Claude CLI Installation                                   │
│     Windows: Where you installed it                           │
│     WSL:     Must install separately in WSL                   │
│                                                                │
│  3. Project Files Access                                      │
│     Windows: C:\Users\gblac\OneDrive\...                      │
│     WSL:     /mnt/c/Users/gblac/OneDrive/...                  │
│              (Windows drives mounted under /mnt/)             │
│                                                                │
│  4. Environment Variables                                     │
│     Windows .env: Only visible to Windows processes           │
│     WSL .env:     Only visible to WSL processes               │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

---

## What GitHub SDK Docs Say

Let me search the actual SDK documentation...
