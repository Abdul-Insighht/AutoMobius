# AutoMobius / Artemis: End-to-End System Architecture & Execution Blueprint

---

## 1. Executive Summary & Core Concept

**AutoMobius / Artemis** is an autonomous mobile agentic execution framework designed to operate Android devices through multi-modal AI perception, natural language planning, and native accessibility gesture control. 

The system bridges natural language voice commands spoken into an Android floating UI overlay with cloud-hosted Large Language Models (LLMs) and Vision Models. It operates in a continuous, closed-loop **Observe-Think-Act-Verify** cycle, capable of navigating complex application UI hierarchies, recovering from dynamic layout shifts, and intelligently handing over security barriers (Login, OTP, CAPTCHA, Payment) to human users.

---

## 2. Complete End-to-End Narrative & Sequential Execution Flow

### Stage 1: Mobile Voice Capture & Client Dispatch
1. **User Activation**: The user taps the on-screen **Floating Orb** (managed by `FloatingOrbService`). The Orb transitions visually to `LISTENING` (Blue glow).
2. **On-Device Speech-to-Text (STT)**: The native Android `SpeechRecognizer` converts raw acoustic speech into plain text (e.g., *"Open Amazon, search wireless mouse, and add the first one to cart"*).
3. **WebSocket Dispatch**: The Android OkHttp client (`CloudWebSocketClient`) serializes the prompt into a lightweight JSON payload and dispatches it over a persistent WebSocket connection:
   ```json
   {
     "type": "user_prompt",
     "prompt": "Open Amazon, search wireless mouse, and add the first one to cart"
   }
   ```

---

### Stage 2: Gateway Ingestion, Cancellation Reset & Pre-Flight Analysis
1. **Driver Synchronization**: The FastAPI server (`ws_gateway.py`) intercepts the message. It immediately invokes `driver.reset_cancellation()` on `WebSocketDeviceDriver` to ensure no stale cancel flags block downstream commands.
2. **Pre-Flight Live Screen Check**:
   - The server queries the device for a live screen capture and accessibility hierarchy via `ScreenEntityExtractor`.
   - It checks whether an unresolved security barrier (e.g., Google Login, 2FA OTP, SMS verification, CAPTCHA) is currently visible on the screen.
   - **If Barrier Detected**: It identifies which specific fields are missing (e.g., Phone Number, Password, OTP Code) and directly emits a `user_action_required` voice prompt without initiating expensive LLM reasoning loops.
   - **If Barrier Cleared / Normal Screen**: It marks the working memory barrier as resolved and proceeds to the execution engine.
3. **Conversational Memory Ingestion**: The turn is recorded into `ConversationMemory`, preserving history across multi-turn interactions.

---

### Stage 3: Intent Classification & Goal Contextualization
1. **Intent Analysis**: `IntentClassifier` categorizes the user's intent:
   - `NEW_TASK`: Launching an app or starting a new action.
   - `CONTINUE_ON_SCREEN`: Operating on an item already visible on screen.
   - `NAVIGATE_DEEPER`: Progressing the current flow (e.g., Buy Now, Checkout).
   - `REFINE_SEARCH`: Applying filters or sorting existing search results.
2. **Execution Routing**: Fast-path deterministic keyword regexes run in < 5ms. If intent is ambiguous, a lightweight LLM call classifies the turn.
3. **Goal Enrichment**: `GoalEnricher` merges the active working memory (active package, last search query, visible items) with the user prompt into an enriched goal.

---

### Stage 4: LangGraph Multi-Agent Closed-Loop Engine
The enriched goal is passed into a compiled **LangGraph State Graph** running asynchronously:

1. **Planner Agent Node**:
   - Invokes the primary reasoning model (`Qwen/Qwen3.8-27B` via W&B Inference API).
   - Inspects the initial screen state and deconstructs the high-level goal into a living Markdown checklist (`task_plan` note), defining verified milestones and checkpoints.
2. **Perception Node**:
   - Queries the mobile device over WebSocket (`request_screen`).
   - Retrieves the full JSON accessibility hierarchy tree alongside a Base64-encoded JPEG screenshot.
   - Normalizes element coordinates relative to screen resolution (e.g., 720x1452 or 1080x2400).
3. **Operator Agent Node**:
   - Consumes the living task plan, the latest visual element list, and prior execution steps.
   - Performs visual reasoning and generates one or more concrete action tool calls (`tap`, `type_text`, `swipe`, `launch_app`, `press_key`).
4. **Device Execution via WebSocket Driver**:
   - The backend `WebSocketDeviceDriver` formats the tool call into an `execute_action` JSON payload.
   - The phone's `ArtemisAccessibilityService` receives the command and dispatches physical touch gestures via Android's `GestureDescription` API or injects keycodes.
5. **Validator Agent Node & Safety Net**:
   - Waits for dynamic screen settling (allowing animations/page transitions to complete).
   - Captures a post-action screenshot to confirm that the UI state updated as intended.
   - Opens an execution incident if an action fails or gets intercepted.
6. **Convergence Gate**:
   - Evaluates whether all subgoals in the task plan have been marked `[x]` complete.
   - **If Incomplete**: Loops back to the Perception Node for the next turn.
   - **If Complete**: Exits the LangGraph state machine.

---

### Stage 5: Multi-Modal Perception Engine (OCR, XML & Vision Grounding)
When standard accessibility nodes lack descriptive text (e.g., custom WebViews, Flutter canvas elements, games, or graphic buttons):
1. **OCR Extraction (`ocr_tool.py`)**: The perception engine processes the Base64 JPEG screenshot to extract bounding boxes for all visible text.
2. **OCR-XML Fusion (`ocr_xml_fusion.py`)**: Matches OCR bounding boxes with accessibility hierarchy bounds to generate clickable bounding boxes for custom UI elements.
3. **Vision Grounding Sub-Agent (`ask_explorer.py`)**: For graphical icons without text (e.g., unlabelled shopping carts, search icons), a specialized vision sub-agent zooms into the region of interest, determines precise center pixel `(X, Y)` coordinates, and returns them to the Operator.

---

### Stage 6: Barrier Extraction & Client Feedback
1. **Post-Execution Screen Analysis**: `ScreenEntityExtractor` scans the terminal screen.
2. **State & Voice Feedback**:
   - **User Barrier Encountered**: Emits `task_status: user_action_required`. The Floating Orb shifts to **Vibrant Orange / Amber Pulse**, and native TTS instructs the user to fill the missing fields and say *"continue"*.
   - **Task Successful**: Emits `task_status: complete`. The Floating Orb shifts to **Green / Idle**, and TTS speaks *"Task is done."*

---

## 3. Request Volume, Model Endpoints & API Specifications

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       TOTAL REQUESTS PER USER TASK                                    │
├────────────────────────────────┬───────────────────────────┬──────────────────────────────────────────┤
│ Request Category               │ Average Volume per Query  │ Protocols & Endpoints                    │
├────────────────────────────────┼───────────────────────────┼──────────────────────────────────────────┤
│ LLM Reasoning & Planning Calls │ **3 to 7 API Calls**      │ `POST https://api.inference.wandb.ai/v1` │
│ Vision / OCR / Grounding Calls │ **1 to 3 API Calls**      │ W&B / Google GenAI / Gemini Vision / OCR │
│ Mobile WebSocket Roundtrips    │ **8 to 16 WS Messages**   │ `ws://<host>:8000/ws` (OkHttp 4.12.0)    │
│ Web Dashboard WS Broadcasts    │ **12 to 25 WS Messages**  │ `ws://<host>:8000/ws/dashboard`          │
└────────────────────────────────┴───────────────────────────┴──────────────────────────────────────────┘
```

### Granular API & Model Matrix

| Sub-System / Agent | Active Model | HTTP / API Endpoint | Protocol & Auth | Payload Size (In / Out) | Purpose & Execution Logic |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Intent Classifier** | `Qwen/Qwen3.8-27B` | `https://api.inference.wandb.ai/v1/chat/completions` | HTTPS POST<br>`Bearer WANDB_API_KEY` | **Input**: ~1.2 KB<br>**Output**: ~50 B | Classifies prompt into `NEW_TASK`, `CONTINUE_ON_SCREEN`, `NAVIGATE_DEEPER` |
| **Planner Agent** | `Qwen/Qwen3.8-27B` | `https://api.inference.wandb.ai/v1/chat/completions` | HTTPS POST<br>`Bearer WANDB_API_KEY` | **Input**: ~45 KB<br>**Output**: ~300 B | Deconstructs goal into living Markdown checklist (`task_plan`) |
| **Operator Agent** *(Per Step)* | `Qwen/Qwen3.8-27B` | `https://api.inference.wandb.ai/v1/chat/completions` | HTTPS POST<br>`Bearer WANDB_API_KEY` | **Input**: ~50–70 KB<br>**Output**: ~150–400 B | Visual reasoning, selects device actions (`tap`, `type`, `swipe`) |
| **OCR & Vision Grounding** | Vision LLM / Native OCR Engine | `/v1/chat/completions` or Cloud Vision | HTTPS POST<br>`Bearer API_KEY` | **Input**: ~80–150 KB<br>**Output**: ~500 B | Extracts bounding boxes from unlabelled canvas/image views |
| **Validator / Safety Net** | Rule Engine + Fast LLM | `/v1/chat/completions` (Optional) | HTTPS POST<br>`Bearer WANDB_API_KEY` | **Input**: ~30 KB<br>**Output**: ~80 B | Verifies post-action screenshot matches expected UI state |
| **Log Diagnoser** *(On Error)* | `Qwen/Qwen3.8-27B` | `https://api.inference.wandb.ai/v1/chat/completions` | HTTPS POST<br>`Bearer WANDB_API_KEY` | **Input**: ~60 KB<br>**Output**: ~600 B | Deep diagnostic analysis on logcat crashes / locate failures |

---

## 4. End-to-End Trace Table: Real-World E-Commerce Task

### Scenario: *"Open Amazon, search wireless gaming mouse, select 1st result, and tap Buy Now"*

| Step # | Executing Component | Action / Tool Executed | Network Request / Protocol | Model & Service | Tokens (Prompt / Cached / Output) | Step Latency | Cumulative Time |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | Mobile Client | User taps orb & speaks | Local Android API | Native Android STT | 0 / 0 / 0 | 520ms | **0.52s** |
| **2** | WebSocket | Sends `user_prompt` | WebSocket Message | OkHttp 4.12.0 | 0 / 0 / 0 | 18ms | **0.54s** |
| **3** | Gateway | Driver Reset + Barrier Check | `extract_from_screen` | Python Rule Engine | 0 / 0 / 0 | 25ms | **0.56s** |
| **4** | Gateway | Intent Classification | `classify()` | Fast Rule Match | 0 / 0 / 0 | 5ms | **0.57s** |
| **5** | Mobile Client | Initial Screen Capture (Home) | `request_screen` | `HierarchyDumper` | 0 / 0 / 0 | 240ms | **0.81s** |
| **6** | LangGraph | **Planner Agent** (Creates Plan) | `save_note("task_plan")` | `Qwen/Qwen3.8-27B` | 14,020 / 0 / 145 | 1,820ms | **2.63s** |
| **7** | LangGraph | **Perception Node** | Data Engine Sync | Local Python | 0 / 0 / 0 | 10ms | **2.64s** |
| **8** | LangGraph | **Operator (Turn 1)** | `launch_app("Amazon")` | `Qwen/Qwen3.8-27B` | 14,210 / 13,328 / 85 | 1,380ms | **4.02s** |
| **9** | Mobile Client | Dispatches package intent | `execute_action` | Android ActivityManager | 0 / 0 / 0 | 160ms | **4.18s** |
| **10** | Mobile Device | Amazon App Launch & Rendering | Dynamic Settling | Device Hardware | 0 / 0 / 0 | 600ms | **4.78s** |
| **11** | Mobile Client | Captures Amazon Home screen | `request_screen` | `HierarchyDumper` | 0 / 0 / 0 | 250ms | **5.03s** |
| **12** | LangGraph | **Operator (Turn 2)** | `tap(search)` + `type("mouse")` | `Qwen/Qwen3.8-27B` | 15,180 / 14,112 / 195 | 1,920ms | **6.95s** |
| **13** | Mobile Client | Types text & presses enter | `execute_action` | `GestureController` | 0 / 0 / 0 | 310ms | **7.26s** |
| **14** | Mobile Device | Search Results Page Load | Dynamic Settling | Device Hardware | 0 / 0 / 0 | 600ms | **7.86s** |
| **15** | Mobile Client | Captures Search Results UI | `request_screen` | `HierarchyDumper` | 0 / 0 / 0 | 260ms | **8.12s** |
| **16** | LangGraph | **Operator (Turn 3)** | `tap(first_product_card)` | `Qwen/Qwen3.8-27B` | 16,420 / 14,896 / 110 | 1,480ms | **9.60s** |
| **17** | Mobile Client | Taps product item | `execute_action` | `GestureController` | 0 / 0 / 0 | 140ms | **9.74s** |
| **18** | Mobile Device | Product Page Loading | Dynamic Settling | Device Hardware | 0 / 0 / 0 | 600ms | **10.34s** |
| **19** | Mobile Client | Captures Product Page UI | `request_screen` | `HierarchyDumper` | 0 / 0 / 0 | 250ms | **10.59s** |
| **20** | LangGraph | **Operator (Turn 4)** | `tap("Buy Now")` | `Qwen/Qwen3.8-27B` | 17,310 / 15,680 / 130 | 1,650ms | **12.24s** |
| **21** | Mobile Client | Taps Buy Now button | `execute_action` | `GestureController` | 0 / 0 / 0 | 150ms | **12.39s** |
| **22** | Mobile Device | Redirects to Sign-in Screen | Barrier Encountered | Device Hardware | 0 / 0 / 0 | 600ms | **12.99s** |
| **23** | Mobile Client | Captures Sign-in Page UI | `request_screen` | `HierarchyDumper` | 0 / 0 / 0 | 250ms | **13.24s** |
| **24** | LangGraph | **Operator (Turn 5)** | Updates Plan: Barrier Hit | `Qwen/Qwen3.8-27B` | 18,100 / 16,464 / 90 | 1,410ms | **14.65s** |
| **25** | Gateway | `ScreenEntityExtractor` | Barrier Scanner | Python Logic | 0 / 0 / 0 | 25ms | **14.67s** |
| **26** | Gateway | Handover Detection | Status Emit | `user_action_required` | 0 / 0 / 0 | 15ms | **14.68s** |
| **27** | Mobile Client | Orb Alert & Voice Prompt | `USER_ACTION` + TTS | Native Android TTS | 0 / 0 / 0 | 120ms | **14.80s** |

---

## 5. Total Execution Time by Task Complexity (Minutes & Seconds)

```
┌──────────────────────────────────────────────┬──────────────┬───────────────┬──────────────────────────┐
│ Task Complexity Type                         │ Steps Count  │ Time (Seconds)│ Total Time (in Minutes)  │
├──────────────────────────────────────────────┼──────────────┼───────────────┼──────────────────────────┤
│ **1. Simple / Quick Action**                 │ 1 – 2 steps  │ 4s – 8s       │ **0.07 – 0.13 Minutes**  │
│ *(e.g. Open YouTube, check weather)*         │              │               │                          │
├──────────────────────────────────────────────┼──────────────┼───────────────┼──────────────────────────┤
│ **2. Medium E-Commerce Task**                │ 3 – 5 steps  │ 12s – 20s     │ **0.20 – 0.33 Minutes**  │
│ *(e.g. Search item, filter, open product)*   │              │               │                          │
├──────────────────────────────────────────────┼──────────────┼───────────────┼──────────────────────────┤
│ **3. Complex End-to-End Flow**               │ 6 – 9 steps  │ 30s – 50s     │ **0.50 – 0.85 Minutes**  │
│ *(e.g. Select variant, add to cart, checkout)│              │               │ *(Half a Minute)*        │
├──────────────────────────────────────────────┼──────────────┼───────────────┼──────────────────────────┤
│ **4. Deep Multi-Page / Cross-App Task**      │ 12 – 18 steps│ 70s – 120s    │ **1.16 – 2.00 Minutes**  │
│ *(e.g. Price comparison across 2 apps)*      │              │               │                          │
└──────────────────────────────────────────────┴──────────────┴───────────────┴──────────────────────────┘
```

---

## 6. Internal Tools, APIs & Frameworks Directory

| Category | Component / Tool | Function & Technical Implementation |
| :--- | :--- | :--- |
| **Device Execution** | `tap`, `click_sequence` | Injects accessibility taps via `GestureDescription.StrokeDescription` |
| | `type_text`, `press_key` | Dispatches text strings or Android Keycodes (e.g. `KEYCODE_ENTER`, `KEYCODE_BACK`) |
| | `swipe`, `scroll_page` | Injects continuous touch paths for vertical/horizontal page scrolling |
| | `launch_app`, `stop_app` | Launches applications via explicit intents or `am force-stop` shell commands |
| **Perception & Vision** | `read_hierarchy`, `get_ui_hierarchy`| Serializes accessibility tree into filtered JSON hierarchy |
| | `ocr_tool`, `ocr_xml_fusion` | Performs optical character recognition and merges image bounding boxes with XML nodes |
| | `ask_explorer` | Vision-language grounding tool for sub-region coordinate extraction |
| | `get_step_screenshot` | Retrieves historic visual snapshots from the DataEngine store |
| **State & Memory** | `save_note`, `update_note` | Persists task plans, execution checkpoints, and scratchpad memory |
| | `ConversationMemory` | Manages multi-turn conversation transcripts, user turns, and assistant states |
| | `ScreenEntityExtractor` | Semantic extractor detecting products, prices, screens, and user action barriers |
| **Diagnostics** | `ask_diagnoser`, `analyze_logs` | Sub-agent that inspects Android logcat for crashes, ANRs, or SurfaceFlinger errors |
| | `search_logs`, `read_logs` | Regex searches on system log buffers |

---

## 7. Prioritized Optimization Roadmap (Reducing Latency by 60–70%)

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 LATENCY REDUCTION IMPACT WATERFALL                                    │
│                                                                                                       │
│ Current Baseline End-to-End Time: ~14.8s                                                              │
│  ├── [1] Fast-Action Bursting              ───► Saves 4.5s  (New Time: ~10.3s)                        │
│  ├── [2] Reactive Flash Mode (No Planner)  ───► Saves 1.8s  (New Time: ~8.5s)                         │
│  ├── [3] Dynamic Settling Optimization     ───► Saves 1.8s  (New Time: ~6.7s)                         │
│  └── [4] Deep-Link Direct App Navigation   ───► Saves 3.5s  (Final Optimized Time: ~3.2s)            │
└───────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 1. Fast-Action Bursting (Priority 1 ⭐️ — Saves ~4.5s)
* **Mechanism**: Allow the Operator Agent to emit an array of sequential micro-actions in a single turn (e.g., `tap(search) -> type("mouse") -> enter`).
* **Benefit**: Eliminates 2 intermediate LLM API roundtrips and 2 perception screen captures.

### 2. Dual Execution Model: Flash vs Pro (Priority 2 ⭐️ — Saves ~1.8s)
* **Mechanism**: For simple deterministic queries (e.g. *"Open Chrome"*, *"Check weather"*), route execution directly to a single-node reactive `FlashRunner` without spinning up the multi-node LangGraph Planner or Validator.
* **Benefit**: Drops the initial 1.8-second planning latency completely.

### 3. Dynamic Screen Settling & Adaptive Delays (Priority 3 ⭐️ — Saves ~1.8s)
* **Mechanism**: Set `skip_settling=True` on non-navigational actions (keyboard inputs, checkboxes, toggles). Use settling sleeps only when network loading or full activity transitions are detected.
* **Benefit**: Reduces 600ms per turn down to 0–50ms.

### 4. Deep-Link Intent Dispatching (Priority 4 ⭐️ — Saves ~3.5s)
* **Mechanism**: When searching known apps (e.g. Amazon, Daraz, YouTube), dispatch native deep-link intents:
  ```bash
  am start -a android.intent.action.VIEW -d "daraz://search?q=wireless+earbuds"
  ```
* **Benefit**: Skips home screen navigation and search bar tapping entirely.
