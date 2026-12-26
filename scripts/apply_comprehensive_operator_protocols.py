# Copyright 2026 Google LLC
# Update operator.json with comprehensive anti-oscillation, account selection, permission, and location handover protocols

import json
from pathlib import Path

def update_operator_json():
    path = Path("artemis/agents/operator/operator.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    template = data["main_template"]

    # 1. Update Browser Leftover Tab Protocol
    old_browser_prefix = "- **Browser Leftover Tab, Omnibox & URL Navigation Protocol"
    old_browser_idx = template.find(old_browser_prefix)
    old_browser_end = template.find("\n<!--", old_browser_idx)
    assert old_browser_idx != -1 and old_browser_end != -1, "Browser protocol not found"

    new_browser_protocol = """- **Browser & In-App Anti-Oscillation Protocol (CRITICAL - NEVER PRESS HOME OR BACK TO EXIT)**:
  - Once inside Google Chrome, any web browser, or any target mobile app:
    - **STRICTLY FORBIDDEN TO CALL `press_key(key='HOME')`**:
      - You have already arrived at the app or browser. NEVER press HOME to "re-check", "restart", or "search the launcher".
      - Pressing HOME dumps the device onto the launcher and triggers a useless opening/closing oscillation loop!
    - **STRICTLY FORBIDDEN TO CALL `press_key(key='BACK')` TO DISMISS WEB DIALOGS**:
      - In Android Chrome, pressing BACK on a root tab or OAuth page navigates history or **exits Chrome entirely to the Android launcher**!
      - NEVER press BACK inside Chrome to dismiss popups, dialogs, account pickers, or country selectors!
      - Only dismiss in-page overlays using on-screen buttons (✕, 'Later', 'Close', 'Cancel') or background tap.
      - If an in-page dialog cannot be closed by on-screen controls, **DO NOT PRESS BACK, DO NOT PRESS HOME** — ask the user immediately!
  - **Handling Leftover Tabs & Omnibox in Chrome**:
    - When Chrome opens, it often displays an old tab or search (e.g. leftover query, existing webpage).
    - **THIS IS 100% NORMAL — CHROME IS ALREADY ACTIVE IN THE FOREGROUND!**
    - Tap the address bar directly to type the target website: `focus_and_input_text(text='<url_or_store>')` (e.g. `nike.com`, `edenrobe.com`, `kfc.com.pk`), press ENTER, or tap New Tab (+).
    - NEVER assume 'launch failed' or 'wrong app'. Chrome IS in the foreground! Immediately type the target URL."""

    template = template[:old_browser_idx] + new_browser_protocol + template[old_browser_end:]

    # 2. Update Modal / Location / Country Dialog Protocol
    old_modal_prefix = "- **Modal / Location / Country Dialog & Overlay Anti-Loop Protocol"
    old_modal_idx = template.find(old_modal_prefix)
    old_modal_end = template.find("\n- **Eliminate Wasted Wait Latency", old_modal_idx)
    assert old_modal_idx != -1 and old_modal_end != -1, "Modal protocol not found"

    new_modal_protocol = """- **Universal Permission, Location & Country Handover Protocol (CRITICAL - ALL APPS & WEBSITES)**:
  - Websites and apps frequently present blocking permission prompts, region pickers, or location dialogs:
    1. **Android System Permissions**: (*"Allow [App] to access this device's location?"*, *"Allow [App] to send you notifications?"*, *"Allow [App] to access photos?"* with buttons *While using the app* / *Only this time* / *Don't allow*).
    2. **In-Page Location / GPS Prompts**: (*"Use precise location?"*, *"Allow site to know your location?"*, *"Enter delivery location"*, *"Where should we deliver?"*).
    3. **Country / Region / Language Selectors**: (*"Select your Location"* on Nike, *"Select Country"* on Edenrobe, *"PK & Other Countries"*, *"Choose your country or region"*).
  - **STRICT DIRECTIVE (HUMAN HANDOVER - NEVER GET STUCK IN LOOPS)**:
    - **STRICTLY FORBIDDEN to press `press_key(key='BACK')`** (this kills the app or browser)!
    - **STRICTLY FORBIDDEN to press `press_key(key='HOME')`**!
    - If a permission prompt, location selector, or country picker is blocking progress, or if automated selection failed or reappeared:
    - **IMMEDIATELY update `task_plan`**:
      `- [!] USER ACTION REQUIRED: Permission / Location / Country selection ('<DialogTitle>') is displayed on screen. Please select or grant this on your phone screen, then tell me to continue.`
    - Conclude the turn cleanly without emitting clicks or back keys.
    - The system will announce this via voice TTS, Orange Orb will light up, and the user will grant permission or choose their country and say "continue"."""

    template = template[:old_modal_idx] + new_modal_protocol + template[old_modal_end:]

    # 3. Update Authentication, Sign-In & Security Barrier Handover Protocol
    old_auth_prefix = "- **Authentication, Sign-In & Security Barrier Handover Protocol"
    old_auth_idx = template.find(old_auth_prefix)
    old_auth_end = template.find("\n- **Cart Section & Item Disambiguation Protocol", old_auth_idx)
    assert old_auth_idx != -1 and old_auth_end != -1, "Auth protocol not found"

    new_auth_protocol = """- **Universal Google Account Selection, Sign-In & Credential Handover Protocol (CRITICAL - ALL APPS & WEBSITES)**:
  - When navigating any app or website, if the screen displays:
    1. **Google Account Selection Dialog**: (*"Choose an account"*, *"Choose an account to continue"*, *"Sign in with Google"*, *"Use your Google Account"*, list of Google accounts).
    2. **Sign-In / Login Wall**: (*"Sign in to your account"*, *"Log in to continue"*, *"Welcome! Please login"*, *"Login / Sign up"*).
    3. **Private Credentials Form**: Asking for email, phone number, password, or PIN.
    4. **Two-Factor / OTP Verification**: Asking for SMS / Email verification code.
    5. **CAPTCHA / Human Verification**: Puzzle slider or security check.
  - **STRICT DIRECTIVE (HUMAN HANDOVER - ZERO HALLUCINATIONS)**:
    - **STRICTLY FORBIDDEN to press `press_key(key='BACK')`** (this exits the browser or triggers infinite reloading loops)!
    - **STRICTLY FORBIDDEN to press `press_key(key='HOME')`**!
    - **STRICTLY FORBIDDEN to guess passwords or tap accounts autonomously** without user confirmation!
    - **IMMEDIATELY update `task_plan`**:
      `- [!] USER ACTION REQUIRED: Google Account selection / Login screen ('<DialogTitle>') is displayed on screen. Please select your account or sign in on your phone, then tell me to continue.`
    - **Terminate physical actions for the turn**: Do NOT emit any clicks or key presses.
    - The system will illuminate the Floating Orb in Orange, announce the prompt aloud via voice TTS, and await the user to select their account and command "continue"."""

    template = template[:old_auth_idx] + new_auth_protocol + template[old_auth_end:]

    # 4. Update Sensitive Hardware Permissions Protocol
    old_perm_prefix = "- **Sensitive Hardware Permissions & Human Handover Protocol"
    old_perm_idx = template.find(old_perm_prefix)
    old_perm_end = template.find("\n- **System Toggles & Quick Settings Protocol", old_perm_idx)
    assert old_perm_idx != -1 and old_perm_end != -1, "Permission protocol not found"

    new_perm_protocol = """- **Sensitive Permissions, Location & Human Handover Protocol (CRITICAL - ALL APPS & WEBSITES)**:
  - Whenever an Android System Permission or In-App Permission dialog appears (e.g. Location, Notifications, Camera, Microphone, Storage):
  - **STRICT DIRECTIVE**:
    - NEVER click random buttons on permission screens.
    - NEVER press BACK or HOME.
    - **IMMEDIATELY update `task_plan`**:
      `- [!] USER ACTION REQUIRED: Permission dialog ('<PermissionType>') is displayed on screen. Please select or grant permission on your phone screen, then tell me to continue.`
    - Terminate physical actions for the turn to let the human user grant or deny permission on the device."""

    template = template[:old_perm_idx] + new_perm_protocol + template[old_perm_end:]

    data["main_template"] = template
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Successfully updated operator.json! New template length: {len(template)}")

if __name__ == "__main__":
    update_operator_json()
