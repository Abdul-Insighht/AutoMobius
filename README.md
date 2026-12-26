<p align="center">
  <img src="./docs/assets/AutoMobius.png" alt="AutoMobius Banner" width="100%" />
</p>

# AutoMobius — Autonomous Voice-Controlled Android Agent & Live Mobile Controller

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket%20Gateway-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-FF6F00)](https://github.com/langchain-ai/langgraph)
[![Android](https://img.shields.io/badge/Android-Accessibility%20%2B%20Voice%20Orb-3DDC84?logo=android&logoColor=white)](./packages/artemis-accessibility-helper)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](./LICENSE)

End-to-end **autonomous Android execution system** (powered by **ARTEMIS**) that bridges natural voice commands from an on-device **Floating Orb** with **LangGraph** multi-agent orchestration, **OCR-XML visual grounding**, and **human-in-the-loop security barrier handover** to operate any mobile app like a human.

## Table of Contents
- [Overview](#overview)
- [Key Features & Uniqueness](#key-features--uniqueness)
- [System Architecture](#system-architecture)
- [Benchmarks & Results](#benchmarks--results)
- [Project Structure](#project-structure)
- [Tech Stack](#tech-stack)
- [Installation & Configuration](#installation--configuration)
- [Usage & Testing](#usage--testing)
- [Security & Limitations](#security--limitations)
- [Author & License](#author--license)

## Overview
Conventional mobile automation relies on brittle UI coordinates or USB-tethered test scripts that break whenever layouts shift or authentication gates appear. **AutoMobius** converts natural spoken commands into closed-loop **Observe → Think → Act → Verify** execution over persistent WebSockets—navigating e-commerce, social, messaging, browser, and system apps without a USB cable and pausing cleanly for human input on sensitive screens.

## Key Features & Uniqueness
- **Cable-Free On-Device Voice Control**: Runs a persistent **Floating Orb** overlay on Android with native Speech-to-Text (STT), Text-to-Speech (TTS) feedback, and Accessibility gesture execution over WebSockets—requiring zero USB/ADB tethering during live operation.
- **Universal UI Grounding (Any App, Any Framework)**: Combines Android accessibility node trees with **OCR extraction**, **OCR-XML fusion**, and **vision-based coordinate grounding** to interact reliably with standard apps, WebViews, Flutter canvases, and unlabelled icons.
- **Intelligent Security Barrier Handover**: Automatically detects **Login, 2FA/OTP, CAPTCHA, Payment/Checkout gates, Google Account Selection, and Location Permissions**, pauses automation before wasting LLM turns, turns the orb amber, speaks the exact missing fields via TTS, and resumes when the user says *"continue"*.
- **Multi-Turn Conversational Memory & Intent Routing**: Classifies user prompts into new tasks, on-screen continuations, deeper navigation, or search refinements while preserving active app context, queries, and extracted entities across turns.
- **Ad & Overlay Dismissal**: Detects intrusive in-app ads and locates close targets so long-horizon workflows do not get stuck.
- **Live Web Controller & Dashboard**: Streams real-time device screenshots, active agent task plans, and step-by-step execution status in the browser.

## System Architecture
```mermaid
flowchart LR
  A["Android Floating Orb (Voice STT + TTS)"] --> B["FastAPI WebSocket Gateway"]
  B --> C["Intent Classifier & Barrier Pre-Flight"]
  C --> D["LangGraph Multi-Agent Loop (Planner -> Operator -> Validator)"]
  D --> E["Accessibility Tree + OCR-XML + Vision Grounding"]
  E --> F["Android Accessibility Gesture Execution"]
  B --> G["Live Browser Dashboard"]
```

For detailed sequence traces and WebSocket message schemas, see [`docs/SYSTEM_ARCHITECTURE_AND_FLOW.md`](./docs/SYSTEM_ARCHITECTURE_AND_FLOW.md).

## Benchmarks & Results
Evaluated across **7 real-world multi-tier mobile tasks** on Android 13 (`TECNO BG7`, `720x1612`) using `Qwen/Qwen3.8-27B` as documented in [`docs/LIVE_BENCHMARK_EXECUTION_REPORT.md`](./docs/LIVE_BENCHMARK_EXECUTION_REPORT.md):

| Tier & Task | Wall-Clock Time | Steps | LLM Calls | Completion |
|---|---|---|---|---|
| **Tier 1:** Chrome Weather Check | `101.0s` | 7 | 10 | Completed |
| **Tier 2:** Amazon Mouse Search & View | `154.0s` | 10 | 12 | Completed |
| **Tier 3:** Daraz In-App Deep Search | `205.0s` | 17 | 19 | Completed |
| **Tier 3:** LinkedIn Feed & Profile Search | `88.0s` | 8 | 11 | Completed |
| **Tier 4:** WhatsApp Chat & Message Dispatch | `70.0s` | 5 | 7 | Completed |
| **Tier 5:** Cross-App WhatsApp → Chrome | `171.0s` | 15 | 17 | Completed |
| **Tier 5+:** Amazon Laptop Filter, Variant & Buy Now | `307.0s` | 20 | 22 | Completed |
| **Average / Total (7 Tasks)** | **`156.6s`** | **11.7** | **14.0** | **100%** |

## Project Structure
```
AutoMobius/
├── artemis/
│   ├── interfaces/
│   │   ├── ws_gateway.py             # FastAPI WebSocket gateway (port 8000)
│   │   ├── web_dashboard.py          # Live browser controller & screenshot dashboard
│   │   └── ws_protocol.py            # Mobile <-> cloud WebSocket message schemas
│   ├── memory/
│   │   ├── conversation_memory.py    # Multi-turn session context
│   │   ├── intent_classifier.py      # Prompt intent routing
│   │   ├── goal_enricher.py          # Context-aware goal enrichment
│   │   └── entity_extractor.py       # Screen entity & security barrier detector
│   ├── agents/                       # Flash reactive runner & Pro Planner/Operator/Validator
│   ├── graph/                        # LangGraph state machine & perception pipeline
│   ├── drivers/                      # WebSocket driver & USB/Wi-Fi ADB driver
│   └── utils/ad_detector.py          # In-app ad & overlay detection
├── packages/
│   ├── artemis-accessibility-helper/ # Android Floating Orb, STT/TTS & Accessibility APK source
│   └── artemis-client/               # Python client SDK
├── config/artemis.jsonc              # Model presets & per-agent overrides
├── docs/                             # Architecture docs, benchmark reports & PDFs
├── scripts/run_gateway.py            # Gateway server launcher
├── start_automobius.bat              # One-click Windows gateway startup
└── AutoMobiusHelper.apk              # Prebuilt Android companion APK
```

## Tech Stack
Python 3.12+ · FastAPI · WebSockets · LangGraph · OpenAI / Gemini / Qwen-VL · Android Accessibility Service · OkHttp · `uv` · Pytest

## Installation & Configuration
```powershell
# 1. Clone and sync environment
git clone https://github.com/Abdul-Insighht/AutoMobius.git
cd AutoMobius
uv sync

# 2. Configure environment variables from template
copy .env.example .env
```
Required environment variables in `.env` (never commit `.env`):
- `GEMINI_API_KEY` / `GOOGLE_API_KEY` / `OPENAI_API_KEY` (at least one LLM provider)
- `OPENAI_BASE_URL` (optional, for OpenAI-compatible inference endpoints)
- `OCR_API_KEY` (optional, for cloud OCR fallback)

Model presets and per-agent overrides are configured in [`config/artemis.jsonc`](./config/artemis.jsonc).

## Usage & Testing
```powershell
# Start the AutoMobius Gateway & Live Dashboard (port 8000)
.\start_automobius.bat
# Or: uv run python scripts/run_gateway.py

# Run unit test suite
uv run pytest tests/unit/graph/ tests/unit/memory/ tests/unit/test_ad_detector.py -q
```
- **Live Dashboard**: `http://localhost:8000/dashboard`
- **Mobile WebSocket**: `ws://<YOUR_PC_LAN_IP>:8000/ws` (install `AutoMobiusHelper.apk` on Android and enable Accessibility + Overlay permissions)

## Security & Limitations
- **Secret Hygiene**: `.env`, `.venv/`, `notes/`, and `traces/` are excluded via `.gitignore`; never commit live API keys.
- **Human-in-the-Loop Gates**: Login, OTP, CAPTCHA, and final payment confirmations are intentionally paused for user intervention rather than bypassed.
- **Latency Profile**: LLM reasoning accounts for ~71.5% of end-to-end wall-clock latency in Pro mode; Flash mode reduces per-step turn overhead.

## Author & License
**Hafiz Abdul Rehman** — [GitHub](https://github.com/Abdul-Insighht) · [LinkedIn](https://www.linkedin.com/in/hafiz-abdul-rehman-9990ab329/)

Licensed under the **Apache License 2.0** ([`LICENSE`](./LICENSE)). Built on top of [ARTEMIS (`google/artemis`)](https://github.com/google/artemis).
