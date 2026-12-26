"""HTML & JavaScript live controller dashboard for Artemis Mobile Mode.

Serves a rich, modern, dark-themed live execution mirror and web controller.
"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AutoMobius Live Mobile Controller</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Outfit:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-base: #080c14;
            --bg-card: rgba(16, 24, 40, 0.75);
            --bg-card-solid: #0f172a;
            --bg-hover: rgba(30, 41, 59, 0.8);
            --border-color: rgba(51, 65, 85, 0.5);
            --border-glow: rgba(99, 102, 241, 0.3);
            --primary: #6366f1;
            --primary-glow: #818cf8;
            --primary-gradient: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
            --accent-cyan: #06b6d4;
            --accent-emerald: #10b981;
            --accent-amber: #f59e0b;
            --accent-rose: #f43f5e;
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --text-dim: #64748b;
            --font-main: 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif;
            --font-mono: 'JetBrains Mono', monospace;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            background-color: var(--bg-base);
            background-image: 
                radial-gradient(circle at 15% 15%, rgba(99, 102, 241, 0.08) 0%, transparent 40%),
                radial-gradient(circle at 85% 85%, rgba(168, 85, 247, 0.08) 0%, transparent 40%);
            color: var(--text-main);
            font-family: var(--font-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            overflow-x: hidden;
        }

        /* ── Top Header ────────────────────────────────────────── */
        header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 16px 32px;
            background: rgba(11, 15, 25, 0.85);
            backdrop-filter: blur(16px);
            border-bottom: 1px solid var(--border-color);
            position: sticky;
            top: 0;
            z-index: 100;
        }

        .brand {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .brand-icon {
            width: 36px;
            height: 36px;
            background: var(--primary-gradient);
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: 0 0 20px rgba(99, 102, 241, 0.4);
        }

        .brand-title {
            font-size: 1.25rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            background: linear-gradient(135deg, #ffffff 0%, #cbd5e1 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .brand-subtitle {
            font-size: 0.75rem;
            color: var(--text-muted);
            font-weight: 400;
        }

        .header-status-pill {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 6px 14px;
            border-radius: 9999px;
            background: rgba(15, 23, 42, 0.9);
            border: 1px solid var(--border-color);
            font-size: 0.8rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            transition: all 0.3s ease;
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--accent-rose);
            box-shadow: 0 0 10px var(--accent-rose);
            animation: pulse-dot 2s infinite ease-in-out;
        }

        @keyframes pulse-dot {
            0%, 100% { transform: scale(1); opacity: 1; }
            50% { transform: scale(1.3); opacity: 0.7; }
        }

        /* ── Main Layout ────────────────────────────────────────── */
        .dashboard-container {
            display: grid;
            grid-template-columns: 1.15fr 0.85fr;
            gap: 24px;
            padding: 24px 32px;
            flex: 1;
            max-width: 1720px;
            margin: 0 auto;
            width: 100%;
        }

        @media (max-width: 1100px) {
            .dashboard-container {
                grid-template-columns: 1fr;
            }
        }

        .column {
            display: flex;
            flex-direction: column;
            gap: 24px;
        }

        /* ── Card Component ────────────────────────────────────── */
        .card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 20px;
            backdrop-filter: blur(12px);
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
            display: flex;
            flex-direction: column;
            gap: 16px;
            position: relative;
            overflow: hidden;
        }

        .card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.1), transparent);
        }

        .card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .card-title {
            font-size: 0.8rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--text-muted);
            font-weight: 700;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .card-badge {
            font-size: 0.7rem;
            padding: 2px 8px;
            border-radius: 6px;
            background: rgba(30, 41, 59, 0.6);
            color: var(--text-dim);
            font-family: var(--font-mono);
        }

        /* ── Target Device Metrics ─────────────────────────────── */
        .device-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 12px;
        }

        @media (max-width: 680px) {
            .device-grid {
                grid-template-columns: repeat(2, 1fr);
            }
        }

        .metric-box {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 12px 14px;
            display: flex;
            flex-direction: column;
            gap: 4px;
        }

        .metric-label {
            font-size: 0.7rem;
            color: var(--text-dim);
            font-weight: 500;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }

        .metric-value {
            font-size: 0.95rem;
            font-weight: 600;
            color: var(--text-main);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* ── Prompt Query Box ──────────────────────────────────── */
        .query-box {
            display: flex;
            gap: 10px;
        }

        .query-input {
            flex: 1;
            background: rgba(15, 23, 42, 0.8);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 14px 18px;
            font-size: 0.95rem;
            font-family: var(--font-main);
            color: var(--text-main);
            outline: none;
            transition: all 0.2s ease;
        }

        .query-input:focus {
            border-color: var(--primary-glow);
            box-shadow: 0 0 16px rgba(99, 102, 241, 0.25);
        }

        .query-input::placeholder {
            color: var(--text-dim);
        }

        .btn-run {
            background: var(--primary-gradient);
            border: none;
            border-radius: 12px;
            padding: 0 24px;
            font-size: 0.95rem;
            font-weight: 600;
            font-family: var(--font-main);
            color: #ffffff;
            cursor: pointer;
            display: flex;
            align-items: center;
            gap: 8px;
            transition: all 0.2s ease;
            box-shadow: 0 4px 14px rgba(99, 102, 241, 0.4);
            white-space: nowrap;
        }

        .btn-run:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(99, 102, 241, 0.6);
        }

        .btn-run:active {
            transform: translateY(0);
        }

        .btn-stop {
            background: #ef4444;
            border: none;
            border-radius: 12px;
            padding: 0 16px;
            color: white;
            font-weight: 600;
            cursor: pointer;
            display: none;
            align-items: center;
            gap: 6px;
        }

        /* ── Chips / Shortcuts ─────────────────────────────────── */
        .chips-list {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
        }

        .chip {
            background: rgba(30, 41, 59, 0.5);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 6px 12px;
            font-size: 0.75rem;
            color: var(--text-muted);
            cursor: pointer;
            transition: all 0.2s ease;
            user-select: none;
        }

        .chip:hover {
            background: rgba(99, 102, 241, 0.15);
            border-color: rgba(99, 102, 241, 0.4);
            color: var(--text-main);
            transform: translateY(-1px);
        }

        /* ── Step-by-Step Action Feed ──────────────────────────── */
        .feed-container {
            display: flex;
            flex-direction: column;
            gap: 10px;
            max-height: 480px;
            overflow-y: auto;
            padding-right: 4px;
        }

        .feed-container::-webkit-scrollbar {
            width: 6px;
        }

        .feed-container::-webkit-scrollbar-thumb {
            background: rgba(51, 65, 85, 0.5);
            border-radius: 3px;
        }

        .step-item {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid var(--border-color);
            border-left: 3px solid var(--primary);
            border-radius: 10px;
            padding: 12px 14px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            animation: slide-in 0.3s ease-out;
        }

        @keyframes slide-in {
            from { opacity: 0; transform: translateY(-8px); }
            to { opacity: 1; transform: translateY(0); }
        }

        .step-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .step-badge {
            font-size: 0.7rem;
            font-weight: 700;
            padding: 2px 8px;
            border-radius: 4px;
            text-transform: uppercase;
            font-family: var(--font-mono);
        }

        .step-badge.ready { background: rgba(16, 185, 129, 0.15); color: var(--accent-emerald); }
        .step-badge.thinking { background: rgba(245, 158, 11, 0.15); color: var(--accent-amber); }
        .step-badge.acting { background: rgba(168, 85, 247, 0.15); color: #c084fc; }
        .step-badge.error { background: rgba(244, 63, 94, 0.15); color: var(--accent-rose); }

        .step-time {
            font-size: 0.7rem;
            color: var(--text-dim);
            font-family: var(--font-mono);
        }

        .step-desc {
            font-size: 0.85rem;
            color: var(--text-muted);
            line-height: 1.4;
        }

        /* ── Live Screen Mirror ────────────────────────────────── */
        .mirror-wrapper {
            position: relative;
            background: #000000;
            border: 2px solid #1e293b;
            border-radius: 20px;
            overflow: hidden;
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 480px;
            max-height: 560px;
            box-shadow: 0 12px 40px rgba(0, 0, 0, 0.6);
        }

        .mirror-img {
            max-width: 100%;
            max-height: 560px;
            object-fit: contain;
            display: block;
        }

        .mirror-placeholder {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            gap: 12px;
            color: var(--text-dim);
            font-size: 0.85rem;
            padding: 32px;
            text-align: center;
        }

        .touch-indicator {
            position: absolute;
            width: 24px;
            height: 24px;
            border-radius: 50%;
            background: rgba(244, 63, 94, 0.7);
            border: 2px solid #ffffff;
            box-shadow: 0 0 12px rgba(244, 63, 94, 0.9);
            transform: translate(-50%, -50%);
            pointer-events: none;
            display: none;
            animation: ripple 1.2s infinite;
        }

        @keyframes ripple {
            0% { transform: translate(-50%, -50%) scale(0.8); opacity: 1; }
            100% { transform: translate(-50%, -50%) scale(2.2); opacity: 0; }
        }

        /* ── Plan Ledger ───────────────────────────────────────── */
        .plan-content {
            font-size: 0.85rem;
            color: var(--text-muted);
            font-family: var(--font-mono);
            line-height: 1.5;
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 14px;
            min-height: 60px;
            white-space: pre-wrap;
        }

        /* ── Server Gateway Log ────────────────────────────────── */
        .log-terminal {
            background: #050811;
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 12px 14px;
            font-family: var(--font-mono);
            font-size: 0.75rem;
            color: #38bdf8;
            height: 140px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 4px;
        }

        .log-terminal::-webkit-scrollbar {
            width: 5px;
        }

        .log-terminal::-webkit-scrollbar-thumb {
            background: #1e293b;
        }

        .log-entry {
            line-height: 1.4;
            word-break: break-all;
        }

        .log-time {
            color: var(--text-dim);
            margin-right: 6px;
        }
    </style>
</head>
<body>

    <!-- Header -->
    <header>
        <div class="brand">
            <div class="brand-icon">⚡</div>
            <div>
                <div class="brand-title">AutoMobius Live Mobile Controller</div>
                <div class="brand-subtitle">Real-Time Autonomous Agent Live Execution Gateway</div>
            </div>
        </div>
        <div class="header-status-pill" id="globalStatusPill">
            <span class="status-dot" id="globalStatusDot"></span>
            <span id="globalStatusText">Searching Device...</span>
        </div>
    </header>

    <!-- Main Container -->
    <main class="dashboard-container">
        
        <!-- Left Column -->
        <div class="column">
            
            <!-- Connected Mobile Target -->
            <section class="card">
                <div class="card-header">
                    <span class="card-title">📱 Connected Mobile Target</span>
                    <span class="card-badge" id="sessionBadge">No Session</span>
                </div>
                <div class="device-grid">
                    <div class="metric-box">
                        <span class="metric-label">Device Model</span>
                        <span class="metric-value" id="deviceModel">Offline</span>
                    </div>
                    <div class="metric-box">
                        <span class="metric-label">Android Version</span>
                        <span class="metric-value" id="deviceOs">--</span>
                    </div>
                    <div class="metric-box">
                        <span class="metric-label">Resolution</span>
                        <span class="metric-value" id="deviceRes">--</span>
                    </div>
                    <div class="metric-box">
                        <span class="metric-label">Link Mode</span>
                        <span class="metric-value" id="deviceLink">WebSocket / A11y</span>
                    </div>
                </div>
            </section>

            <!-- Execute Query -->
            <section class="card">
                <div class="card-header">
                    <span class="card-title">🎯 Execute Natural Language Query</span>
                </div>
                <div class="query-box">
                    <input type="text" id="queryInput" class="query-input" placeholder="Open WhatsApp and send message Hi to Hussain" />
                    <button id="btnRun" class="btn-run" onclick="submitQuery()">
                        <span>🚀 Run On Phone</span>
                    </button>
                    <button id="btnStop" class="btn-stop" onclick="stopCurrentTask()">
                        <span>🛑 Stop</span>
                    </button>
                </div>
                <div class="chips-list">
                    <div class="chip" onclick="setQuery('Open WhatsApp and send message Hi to Hussain')">💬 WhatsApp: Hi to Hussain</div>
                    <div class="chip" onclick="setQuery('Open 13 line Quran and select Juz 7')">📖 Quran: Select Juz 7</div>
                    <div class="chip" onclick="setQuery('Open YouTube and search AI news')">▶️ YouTube: AI Search</div>
                    <div class="chip" onclick="setQuery('Open Chrome and check today weather')">🌐 Chrome: Weather Search</div>
                    <div class="chip" onclick="setQuery('Open Settings and check Battery percentage')">⚙️ Settings: Battery</div>
                </div>
            </section>

            <!-- Step-by-Step Live Actions -->
            <section class="card" style="flex: 1;">
                <div class="card-header">
                    <span class="card-title">⚡ Step-by-Step Live AI Actions</span>
                    <span class="card-badge" id="actionStateBadge">Idle</span>
                </div>
                <div class="feed-container" id="actionFeed">
                    <div class="step-item">
                        <div class="step-header">
                            <span class="step-badge ready">SYSTEM READY</span>
                            <span class="step-time">00:00:00</span>
                        </div>
                        <div class="step-desc">Awaiting user voice prompt from mobile floating orb or web controller...</div>
                    </div>
                </div>
            </section>

        </div>

        <!-- Right Column -->
        <div class="column">
            
            <!-- Live Screen Mirror -->
            <section class="card">
                <div class="card-header">
                    <span class="card-title">🖼️ Live Phone Screen Mirror</span>
                    <span class="card-badge" id="screenBadge">Waiting screen...</span>
                </div>
                <div class="mirror-wrapper" id="mirrorWrapper">
                    <img id="mirrorImg" class="mirror-img" style="display:none;" alt="Phone Screen" />
                    <div id="mirrorPlaceholder" class="mirror-placeholder">
                        <div style="font-size: 2rem;">📱</div>
                        <div>Screenshot will update automatically as agent interacts with phone</div>
                    </div>
                    <div id="touchIndicator" class="touch-indicator"></div>
                </div>
            </section>

            <!-- Plan Ledger -->
            <section class="card">
                <div class="card-header">
                    <span class="card-title">📑 Active AI Plan Ledger</span>
                </div>
                <div class="plan-content" id="planLedger">No active plan generated yet.</div>
            </section>

            <!-- Server Gateway Log -->
            <section class="card">
                <div class="card-header">
                    <span class="card-title">💻 Live Server Gateway Log</span>
                </div>
                <div class="log-terminal" id="logTerminal">
                    <div class="log-entry"><span class="log-time">[Gateway]</span> AutoMobius Web Gateway initialized. Listening on :8000</div>
                </div>
            </section>

        </div>

    </main>

    <!-- JavaScript Client -->
    <script>
        let ws = null;
        let isConnected = false;
        let reconnectTimer = null;

        const queryInput = document.getElementById('queryInput');
        const btnRun = document.getElementById('btnRun');
        const btnStop = document.getElementById('btnStop');
        const actionFeed = document.getElementById('actionFeed');
        const logTerminal = document.getElementById('logTerminal');
        const mirrorImg = document.getElementById('mirrorImg');
        const mirrorPlaceholder = document.getElementById('mirrorPlaceholder');
        const touchIndicator = document.getElementById('touchIndicator');
        const planLedger = document.getElementById('planLedger');

        function appendLog(msg) {
            const now = new Date().toLocaleTimeString();
            const div = document.createElement('div');
            div.className = 'log-entry';
            div.innerHTML = `<span class="log-time">[${now}]</span> ${escapeHtml(msg)}`;
            logTerminal.appendChild(div);
            logTerminal.scrollTop = logTerminal.scrollHeight;
        }

        function escapeHtml(text) {
            if (!text) return '';
            return text.toString()
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;');
        }

        let heartbeatTimer = null;
        let reconnectAttempts = 0;

        function connectWs() {
            if (reconnectTimer) {
                clearTimeout(reconnectTimer);
                reconnectTimer = null;
            }
            if (ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN)) {
                return;
            }

            const loc = window.location;
            const wsProtocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
            const wsUrl = `${wsProtocol}//${loc.host}/ws/dashboard`;

            try {
                ws = new WebSocket(wsUrl);
            } catch (err) {
                scheduleReconnect();
                return;
            }

            ws.onopen = () => {
                isConnected = true;
                reconnectAttempts = 0;
                appendLog("Dashboard WebSocket connected.");
                if (heartbeatTimer) clearInterval(heartbeatTimer);
                heartbeatTimer = setInterval(() => {
                    if (ws && ws.readyState === WebSocket.OPEN) {
                        try {
                            ws.send(JSON.stringify({ type: "ping" }));
                        } catch (e) {}
                    }
                }, 15000);
            };

            ws.onmessage = (evt) => {
                try {
                    const data = JSON.parse(evt.data);
                    handleGatewayMessage(data);
                } catch (e) {
                    console.error("Failed to parse ws message", e);
                }
            };

            ws.onclose = () => {
                if (heartbeatTimer) {
                    clearInterval(heartbeatTimer);
                    heartbeatTimer = null;
                }
                const wasConnected = isConnected;
                isConnected = false;
                scheduleReconnect(wasConnected);
            };

            ws.onerror = (err) => {
                console.error("Dashboard WS error", err);
            };
        }

        function scheduleReconnect(showDisconnectLog = false) {
            if (reconnectTimer) return;
            reconnectAttempts++;
            if (showDisconnectLog || reconnectAttempts === 1) {
                appendLog("Dashboard WebSocket disconnected. Reconnecting in 3s...");
            }
            reconnectTimer = setTimeout(() => {
                reconnectTimer = null;
                connectWs();
            }, 3000);
        }

        function handleGatewayMessage(msg) {
            const type = msg.type;

            if (type === 'init' || type === 'device_update') {
                updateDeviceInfo(msg.device);
                if (msg.status) updateTaskStatus(msg.status, msg.status_message);
                if (msg.screenshot) updateScreen(msg.screenshot);
                if (msg.plan) planLedger.innerText = msg.plan;
            } else if (type === 'task_status') {
                updateTaskStatus(msg.status, msg.message);
            } else if (type === 'step_update') {
                addStep(msg.step_type || 'STEP', msg.message, msg.status);
            } else if (type === 'screen_update') {
                updateScreen(msg.screenshot, msg.touch);
            } else if (type === 'plan_update') {
                planLedger.innerText = msg.plan || 'No active plan';
            } else if (type === 'log') {
                appendLog(msg.message);
            }
        }

        function updateDeviceInfo(device) {
            const dot = document.getElementById('globalStatusDot');
            const text = document.getElementById('globalStatusText');
            const pill = document.getElementById('globalStatusPill');

            if (device && device.device_id) {
                document.getElementById('deviceModel').innerText = device.model || 'Android Device';
                document.getElementById('deviceOs').innerText = device.os_version ? `Android ${device.os_version}` : 'Android';
                document.getElementById('deviceRes').innerText = `${device.width} x ${device.height}`;
                document.getElementById('sessionBadge').innerText = `ID: ${device.session_id ? device.session_id.slice(0,8) : 'active'}`;
                
                dot.style.background = 'var(--accent-emerald)';
                dot.style.boxShadow = '0 0 10px var(--accent-emerald)';
                text.innerText = `Connected: ${device.model || 'Device'}`;
                pill.style.borderColor = 'rgba(16, 185, 129, 0.4)';
            } else {
                document.getElementById('deviceModel').innerText = 'Offline';
                document.getElementById('deviceOs').innerText = '--';
                document.getElementById('deviceRes').innerText = '--';
                document.getElementById('sessionBadge').innerText = 'No Session';

                dot.style.background = 'var(--accent-rose)';
                dot.style.boxShadow = '0 0 10px var(--accent-rose)';
                text.innerText = 'Searching Device...';
                pill.style.borderColor = 'var(--border-color)';
            }
        }

        function updateTaskStatus(status, message) {
            const badge = document.getElementById('actionStateBadge');
            badge.innerText = (status || 'IDLE').toUpperCase();

            if (status === 'thinking' || status === 'acting') {
                btnRun.style.display = 'none';
                btnStop.style.display = 'flex';
            } else {
                btnRun.style.display = 'flex';
                btnStop.style.display = 'none';
            }

            if (message) {
                addStep(status.toUpperCase(), message, status);
                appendLog(`[${status.toUpperCase()}] ${message}`);
            }
        }

        function addStep(badgeText, desc, status) {
            const now = new Date().toLocaleTimeString();
            const div = document.createElement('div');
            div.className = 'step-item';

            let badgeClass = 'ready';
            if (status === 'thinking') badgeClass = 'thinking';
            else if (status === 'acting') badgeClass = 'acting';
            else if (status === 'error') badgeClass = 'error';

            div.innerHTML = `
                <div class="step-header">
                    <span class="step-badge ${badgeClass}">${escapeHtml(badgeText)}</span>
                    <span class="step-time">${now}</span>
                </div>
                <div class="step-desc">${escapeHtml(desc)}</div>
            `;

            actionFeed.insertBefore(div, actionFeed.firstChild);
        }

        function updateScreen(screenshotBase64, touch) {
            if (!screenshotBase64) return;
            mirrorImg.src = `data:image/png;base64,${screenshotBase64}`;
            mirrorImg.style.display = 'block';
            mirrorPlaceholder.style.display = 'none';
            document.getElementById('screenBadge').innerText = 'Live Feed';

            if (touch && touch.x !== undefined && touch.y !== undefined) {
                // Show touch ripple
                const rect = mirrorImg.getBoundingClientRect();
                const scaleX = rect.width / (touch.screen_width || 1080);
                const scaleY = rect.height / (touch.screen_height || 2400);

                touchIndicator.style.left = `${touch.x * scaleX}px`;
                touchIndicator.style.top = `${touch.y * scaleY}px`;
                touchIndicator.style.display = 'block';

                setTimeout(() => {
                    touchIndicator.style.display = 'none';
                }, 1500);
            }
        }

        function setQuery(text) {
            queryInput.value = text;
            queryInput.focus();
        }

        function submitQuery() {
            const prompt = queryInput.value.trim();
            if (!prompt) return;

            if (!isConnected || !ws) {
                alert("Dashboard is not connected to gateway server!");
                return;
            }

            appendLog(`[User] Prompt submitted: "${prompt}"`);
            ws.send(JSON.stringify({
                type: "user_prompt",
                prompt: prompt
            }));
        }

        function stopCurrentTask() {
            if (!isConnected || !ws) return;
            appendLog("[User] Stop command triggered.");
            ws.send(JSON.stringify({
                type: "stop_task"
            }));
        }

        // Enter key to run query
        queryInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                submitQuery();
            }
        });

        // Initialize on load
        window.addEventListener('DOMContentLoaded', () => {
            connectWs();
        });
    </script>
</body>
</html>
"""
