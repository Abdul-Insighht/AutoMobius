# Copyright 2026 Google LLC
# Update operator.json Fast 1-Turn App Presence Check cases

import json
from pathlib import Path

def run():
    path = Path("artemis/agents/operator/operator.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    template = data["main_template"]

    old_target = """       - **CASE A: App-Exclusive Services (Ride-Hailing [InDrive, Careem, Bykea], FoodPanda)**:
         - Update task_plan: mark milestone 1 as `[x]` (app confirmed not installed on phone).
         - **Immediately open Google Play Store in the very next turn**: `manage_app(action='launch', app_name='Play Store')`!
         - In Play Store, search for '<AppName>' and tap "Install"!
       - **CASE B: Hybrid Web-Capable Services (KFC, McDonald's, Dominos, Daraz, Amazon)**:
         - Update task_plan: mark milestone 1 as `[x]`.
         - **Immediately open Chrome**: `manage_app(action='launch', app_name='Chrome')` to order on the official web store!"""

    new_target = """       - **CASE A: CATEGORY 1: Strictly Mobile-Only Services (Krave Mart, InDrive, Careem, Bykea, Uber, Yango, Zepto, Blinkit, Premise, SadaPay, NayaPay, Markaz)**:
         - Update task_plan: mark milestone 1 as `[x]` (app confirmed not installed on phone).
         - **STRICTLY FORBIDDEN TO OPEN CHROME OR ANY WEBSITE! DO NOT ATTEMPT WEBSITE FALLBACK!**
         - Opening a website for Krave Mart, InDrive, etc. causes severe errors and hallucinations because these require mobile app hardware.
         - Immediately update task_plan:
           `- [!] APP REQUIRED: <AppName> (e.g. Krave Mart) strictly requires the native mobile app. Please install it from Google Play Store.`
           OR open Google Play Store: `manage_app(action='launch', app_name='Play Store')` to search and install.
       - **CASE B: CATEGORY 2: Hybrid Cases (Foodpanda, Uber Eats, DoorDash, KFC, McDonald's, Dominos, Daraz, Amazon, Nike, Edenrobe, Booking.com)**:
         - Update task_plan: mark milestone 1 as `[x]`.
         - **DO NOT waste device storage downloading from Play Store!**
         - Immediately open Chrome: `manage_app(action='launch', app_name='Chrome')` to fulfill the order on the official website (e.g. foodpanda.pk, daraz.pk, nike.com)!
       - **CASE C: CATEGORY 3: Desktop-Preferred / Website-Only (Canva, Figma, GitHub, Jira, WordPress, FBR, Nadra)**:
         - Directly route to the official URL via Chrome / web browser. Ignore mobile apps completely."""

    if old_target not in template:
        print("old_target not found!")
        return False

    template = template.replace(old_target, new_target, 1)
    data["main_template"] = template
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Successfully updated operator.json with updated presence cases!")
    return True

if __name__ == "__main__":
    run()
