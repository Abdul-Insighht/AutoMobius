<p align="center">
  <img src="./docs/assets/AutoMobius.png" alt="AutoMobius Banner" width="100%" />
</p>

<h1 align="center">AutoMobius (Powered by ARTEMIS)</h1>

<p align="center">
  <strong>Autonomous Voice-Controlled Android Agent &amp; Live Mobile Controller — Operate Any App on Your Phone Like a Human.</strong>
</p>

<p align="center">
  <a href="#uniqueness--why-automobius">Uniqueness</a> •
  <a href="#core-functionalities">Functionalities</a> •
  <a href="#system-architecture">Architecture</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#benchmarks--documentation">Benchmarks &amp; Docs</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB.svg?logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Android-Accessibility%20%2B%20Voice%20Orb-3DDC84.svg?logo=android&logoColor=white" alt="Android Helper">
  <img src="https://img.shields.io/badge/Orchestration-LangGraph%20Multi--Agent-FF6F00.svg" alt="LangGraph">
  <img src="https://img.shields.io/badge/Transport-FastAPI%20WebSocket-009688.svg" alt="FastAPI WebSocket">
  <img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License: Apache-2.0">
</p>

---

## Overview

**AutoMobius** is an end-to-end autonomous Android execution system built on top of **ARTEMIS** (`google/artemis`). It bridges natural voice commands spoken into an on-device **Android Floating Orb** with cloud/local **Multimodal LLMs** and **LangGraph** multi-agent orchestration, allowing an AI agent to perceive, plan, tap, type, scroll, and verify tasks across **any Android application** in real time.

Unlike brittle UI-test scripts tied to fixed coordinates or single apps, AutoMobius combines **Accessibility Hierarchy trees**, **OCR-XML Fusion**, **Vision Grounding**, **Conversational Memory**, and **Human-in-the-Loop Security Barrier Handover** so it can operate e-commerce, social, messaging, browser, and system apps reliably.

---

## Uniqueness & Why AutoMobius?

1. **Cable-Free On-Device Voice Control (`AutoMobiusHelper.apk`)**:
   - Runs a native **Floating Orb** (`FloatingOrbService`) on top of any app with Android `SpeechRecognizer` (STT) and `TextToSpeech` (TTS) feedback.
   - Communicates over a persistent OkHttp WebSocket (`ws://<host>:8000/ws`) and executes physical gestures via `ArtemisAccessibilityService` + `GestureController` — **no USB/ADB cable required** during mobile operation.
2. **Universal App Operation (Works Across Any UI Technology)**:
   - **Dynamic-First + Vision Fallback**: Uses Android accessibility node trees when available, and falls back to **OCR (`ocr_api.py`)**, **OCR-XML fusion**, and **Vision Grounding (`ask_explorer`)** for custom WebViews, Flutter canvases, or unlabelled graphic icons.
3. **Intelligent Security Barrier Handover (`ScreenEntityExtractor`)**:
   - Automatically detects **Login**, **2FA / OTP**, **CAPTCHA**, **Payment / Checkout gates**, **Google Account Selection**, and **System Location Permissions**.
   - Pauses execution immediately without wasting LLM loops, turns the Floating Orb **Amber/Orange**, speaks the exact missing fields (e.g., *OTP Code*, *Password*) via TTS, and resumes seamlessly when the user says *"continue"*.
4. **Multi-Turn Conversational Memory & Intent Routing**:
   - `IntentClassifier` routes prompts into `NEW_TASK`, `CONTINUE_ON_SCREEN`, `NAVIGATE_DEEPER`, or `REFINE_SEARCH`.
   - `ConversationMemory` and `GoalEnricher` retain active app context, search queries, and extracted screen entities across turns.
5. **Ad & Popup Detection (`ad_detector.py`)**:
   - Identifies intrusive full-screen ads/overlays and locates close targets so automation does not get stuck.
6. **Live Web Controller & Real-Time Dashboard**:
   - Built-in FastAPI dashboard at `http://localhost:8000/dashboard` (`web_dashboard.py`) streams live phone screenshots, active task plans, and step-by-step execution status over `/ws/dashboard`.

---

## Core Functionalities

| Capability | Module / Component | Description |
| :--- | :--- | :--- |
| **Voice Orb & Gesture Client** | `AutoMobiusHelper.apk` (`packages/artemis-accessibility-helper/`) | Floating Orb UI, Speech-to-Text, Text-to-Speech, WebSocket client, and `GestureController` for `tap`, `type_text`, `swipe`, `press_key`, `launch_app`. |
| **WebSocket Mobile Gateway** | `artemis/interfaces/ws_gateway.py` | FastAPI server managing `MobileSession` instances, `WebSocketDeviceDriver`, barrier pre-flight checks, and dashboard broadcasts. |
| **Live Web Dashboard** | `artemis/interfaces/web_dashboard.py` | Browser UI (`http://localhost:8000/dashboard`) for monitoring live screenshots, agent plans, and dispatching prompts. |
| **Dual Execution Engines** | `artemis/agents/flash/`, `artemis/graph/graph.py` | **Flash Mode** (fast reactive observe-think-act loop) & **Pro Mode** (LangGraph closed-loop: Planner → Perception → Operator → Validator → Summarizer). |
| **Conversational Memory & Intent** | `artemis/memory/conversation_memory.py`, `intent_classifier.py`, `goal_enricher.py` | Multi-turn context retention, fast deterministic + LLM intent classification, and goal enrichment. |
| **Barrier & Entity Extraction** | `artemis/memory/entity_extractor.py` | Extracts structured screen entities (products, prices, options) and detects Login/OTP/CAPTCHA/Payment/Permission barriers. |
| **Ad & Overlay Detection** | `artemis/utils/ad_detector.py` | Detects in-app ads and identifies dismiss/close controls. |
| **ADB & MCP Server Support** | `artemis/drivers/android/adb_driver.py`, `mcp_server/` | Full USB/Wi-Fi ADB driver, multi-device `DeviceExecutionLock`, and Model Context Protocol (MCP) server for IDEs. |

---

## System Architecture

```
┌──────────────────────────────────┐       WebSocket (/ws)       ┌──────────────────────────────────────┐
│      Android Mobile Device       │ ◄─────────────────────────► │     AutoMobius FastAPI Gateway       │
│  • FloatingOrbService (UI)       │   user_prompt / screen /    │  • ws_gateway.py (Port 8000)         │
│  • SpeechRecognizer (STT) & TTS  │   execute_action            │  • IntentClassifier & GoalEnricher   │
│  • ArtemisAccessibilityService   │                             │  • ScreenEntityExtractor (Barriers)  │
└──────────────────────────────────┘                             └──────────────────┬───────────────────┘
                                                                                    │
                                                                                    ▼
┌──────────────────────────────────┐       WebSocket             ┌──────────────────────────────────────┐
│   Live Web Dashboard             │   (/ws/dashboard)           │   LangGraph Multi-Agent Engine       │
│   http://localhost:8000/dashboard│ ◄───────────────────────────│  • Planner  → Perception             │
└──────────────────────────────────┘                             │  • Operator → Validator / Safety Net │
                                                                 │  • OCR / Vision Grounding            │
                                                                 └──────────────────────────────────────┘
```

For full end-to-end execution traces and protocol details, see [docs/SYSTEM_ARCHITECTURE_AND_FLOW.md](./docs/SYSTEM_ARCHITECTURE_AND_FLOW.md).

---

## Quick Start

### 1. Prerequisites
- **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
- An **Android device** (Android 8+) with **AutoMobiusHelper.apk** installed (or **USB Debugging** enabled for ADB mode)
- At least one LLM API key (`GEMINI_API_KEY`, `GOOGLE_API_KEY`, or `OPENAI_API_KEY` / OpenAI-compatible endpoint in `.env`)

### 2. Install & Configure
```powershell
# Clone repository
git clone https://github.com/Abdul-Insighht/AutoMobius.git
cd AutoMobius

# Sync Python environment & workspace packages
uv sync

# Create .env from template and add your API keys
copy .env.example .env
```

Model presets and per-agent overrides (`planner`, `operator`, `object_detector`, `hopper`) are configured in [`config/artemis.jsonc`](./config/artemis.jsonc).

### 3. Start the AutoMobius Gateway & Live Dashboard
**Windows (One-Click):**
```powershell
.\start_automobius.bat
```
**Or via `uv`:**
```powershell
uv run python scripts/run_gateway.py
```
- **Live Dashboard**: `http://localhost:8000/dashboard`
- **Mobile WebSocket Endpoint**: `ws://<YOUR_PC_LAN_IP>:8000/ws`

### 4. Connect Your Android Phone
1. Install [`AutoMobiusHelper.apk`](./AutoMobiusHelper.apk) on your Android phone (or rebuild from `packages/artemis-accessibility-helper/` using `build_apk.py`).
2. Enable **Accessibility Service** (*Artemis Accessibility Service*) and **Draw over other apps** permission.
3. Point the app's WebSocket URL to `ws://<YOUR_PC_LAN_IP>:8000/ws`.
4. Tap the **Floating Orb** and speak any command (e.g., *"Open Amazon, search wireless mouse, and tap the first result"*).

### 5. Run Unit Tests
```powershell
uv run pytest tests/unit/graph/ tests/unit/memory/ tests/unit/test_ad_detector.py -q
```

---

## Benchmarks & Documentation

- **System Architecture & Flow**: [`docs/SYSTEM_ARCHITECTURE_AND_FLOW.md`](./docs/SYSTEM_ARCHITECTURE_AND_FLOW.md)
- **Live Benchmark Execution Report**: [`docs/LIVE_BENCHMARK_EXECUTION_REPORT.md`](./docs/LIVE_BENCHMARK_EXECUTION_REPORT.md) (7 real-device multi-tier tasks evaluated across Chrome, Amazon, Daraz, LinkedIn, and WhatsApp with 100% task completion)
- **Architecture & Benchmark PDFs**:
  - [`docs/AutoMobius_Architecture_and_Benchmark_Report.pdf`](./docs/AutoMobius_Architecture_and_Benchmark_Report.pdf)
  - [`docs/AutoMobius_Execution_Blueprint_and_Benchmark_Report.pdf`](./docs/AutoMobius_Execution_Blueprint_and_Benchmark_Report.pdf)

---

## License & Attribution

Licensed under the **Apache License 2.0** ([`LICENSE`](./LICENSE)).
Built on top of [ARTEMIS (`google/artemis`)](https://github.com/google/artemis).
