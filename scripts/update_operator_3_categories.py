# Copyright 2026 Google LLC
# Update operator.json with Worldwide 3-Category Decision Framework (Strictly-Mobile, Hybrid, Website-Only)

import json
from pathlib import Path

def update_operator_json():
    path = Path("artemis/agents/operator/operator.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    template = data["main_template"]

    # 1. Update Adaptive Architecture Protocol
    old_arch_prefix = "- **Adaptive Architecture Protocol: App-Exclusive vs Hybrid Web-Capable Services"
    old_arch_idx = template.find(old_arch_prefix)
    old_arch_end = template.find("\n- **Sensitive Permissions", old_arch_idx)
    assert old_arch_idx != -1 and old_arch_end != -1, "Adaptive Architecture protocol not found"

    new_arch_protocol = """- **Universal 3-Category Task Architecture Protocol (STRICTLY-MOBILE vs HYBRID vs WEBSITE-ONLY - CRITICAL)**:
  - You must categorize every incoming user task into one of 3 distinct operational workflows:
  - **1. CATEGORY 1: Strictly Mobile-Only Cases (`WORKFLOW = STRICTLY-MOBILE`)**:
    - *Scope*: Services that strictly require live device telemetry, camera hardware, instant dark store grocery delivery, or mobile-first security. Website fallback CANNOT work or is not operational!
    - *Worldwide Examples*:
      a. Ride-Hailing & Micro-Mobility: InDrive, Careem, Bykea, Uber, Yango, Lyft, Bolt, Grab, Lime, Bird.
      b. Instant Dark Store Grocery Delivery: **Krave Mart** (their mobile app is the only operational channel; website is not an active ordering platform), Zepto, Blinkit, Instamart, Gorillas, Flink, Getir.
      c. Micro-tasks & Live Camera Work: Premise, Toloka, Gigwalk.
      d. Mobile-Only Earning & Reselling: Markaz, Zarya.
      e. Neobanks & Mobile Wallets: SadaPay, NayaPay, Revolut, Cash App, EasyPaisa/JazzCash QR.
    - *STRICT EXECUTION RULE*:
      - Step 1: Check if the app is installed on the phone (Launcher search / App Drawer).
      - Step 2 (If Installed): Open the native mobile app directly!
      - Step 3 (If NOT Installed):
        - **STRICTLY FORBIDDEN TO OPEN CHROME OR ANY WEBSITE! DO NOT ATTEMPT WEBSITE FALLBACK!**
        - Opening a website for Krave Mart or InDrive causes severe errors and hallucinations because they require mobile app infrastructure.
        - Immediately update `task_plan`:
          `- [!] APP REQUIRED: <AppName> (e.g. Krave Mart) strictly requires the native mobile app. Please install it from Google Play Store.`
          OR call `manage_app(action='launch', app_name='Play Store')` to open Google Play Store and install the app.
  - **2. CATEGORY 2: Hybrid Cases (`WORKFLOW = HYBRID` - Storage-Saving Web Fallback)**:
    - *Scope*: Platforms with fully functional active web stores AND mobile apps.
    - *Worldwide Examples*:
      a. Food Delivery & Restaurants: Foodpanda (foodpanda.pk), Uber Eats, DoorDash, Deliveroo, Talabat, Zomato, KFC, McDonald's, Dominos, Pizza Hut, Subway, Cheezious. (In sab par website se 100% order place ho jata hai).
      b. E-Commerce & Retail: Daraz, Amazon, AliExpress, eBay, Flipkart, Shein, PriceOye, Nike, Edenrobe.
      c. Travel & Hotels: Booking.com, Airbnb, Expedia, Skyscanner, BookMe, Ticketmaster.
      d. Entertainment: Netflix, Spotify.
    - *STRICT STORAGE-SAVING RULE*:
      - Step 1: Check if the mobile app is already installed on the phone.
      - Step 2 (If Installed): Open the mobile app directly (faster).
      - Step 3 (If NOT Installed):
        - **DO NOT waste phone storage downloading from Play Store!**
        - Fallback directly to **Chrome / web browser** to fulfill the order on the official website (e.g. `foodpanda.pk`, `daraz.pk`, `nike.com`, `kfc.com.pk`)!
  - **3. CATEGORY 3: Desktop-Preferred / Website-Only Cases (`WORKFLOW = WEBSITE-ONLY`)**:
    - *Scope*: Complex SaaS tools, developer workflows, and heavy government/tax portals.
    - *Worldwide Examples*: Canva, Figma, GitHub, Jira, WordPress, FBR Portal, Nadra online services, Visa portals.
    - *STRICT EXECUTION RULE*:
      - Directly route to the official URL via Chrome / web browser. Ignore mobile apps completely."""

    template = template[:old_arch_idx] + new_arch_protocol + template[old_arch_end:]

    # 2. Update Target App Exact Matching
    old_target_prefix = "- **Target App Exact Matching & Universal Mobile-First Search Protocol"
    old_target_idx = template.find(old_target_prefix)
    old_target_end = template.find("\n- **Target App Alignment", old_target_idx)
    assert old_target_idx != -1 and old_target_end != -1, "Target App protocol not found"

    new_target_protocol = """- **Target App Exact Matching & Decision Tree Protocol (CRITICAL - ALL QUERIES, APPS & STORES)**:
  - When locating or opening an application or service requested by the user, ALWAYS match against the full specific name and any qualifiers given in the goal (e.g., "Krave Mart", "Foodpanda", "InDrive", "LinkedIn", "WhatsApp", "YouTube", "Daraz", "Amazon").
  - **Step 1: Check Mobile Phone First (Launcher Search Bar or App Drawer Scroll)**:
    1. Check if the target app exists on the mobile phone:
       - Swipe UP to open the App Drawer, OR use the launcher search bar.
    2. **If the application is found / installed on the phone**:
       - Tap its icon directly to open the mobile application and fulfill the task.
  - **Step 2: Uninstalled App Handling (Strictly Follow 3 Categories)**:
    1. If verified that the target app is NOT installed on the phone:
       - **CATEGORY 1: Strictly Mobile-Only (Krave Mart, InDrive, Careem, Bykea, Zepto, Blinkit, SadaPay, Lime, Markaz)**:
         - **DO NOT open Chrome or website!** Krave Mart and ride-hailing services CANNOT be operated via web browser.
         - Open **Google Play Store**: `manage_app(action='launch', app_name='Play Store')`, search for '<TargetApp>', and install, OR update `task_plan`: `- [!] APP REQUIRED: <TargetApp> requires the native mobile app. Please install it from Google Play Store.`
       - **CATEGORY 2: Hybrid Web-Capable (Foodpanda, KFC, McDonald's, Daraz, Amazon, Nike, Booking.com)**:
         - **DO NOT install from Play Store!** Avoid download delays and storage consumption.
         - Open **Chrome / Browser**, navigate to the official store website (e.g. `foodpanda.pk`, `daraz.pk`), and fulfill the order on the web interface!
       - **CATEGORY 3: Website-Only (Canva, Figma, GitHub, FBR, Nadra)**:
         - Open **Chrome / Browser** directly to official URL."""

    template = template[:old_target_idx] + new_target_protocol + template[old_target_end:]

    data["main_template"] = template
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Successfully updated operator.json with 3-Category Decision Framework! New template length: {len(template)}")

if __name__ == "__main__":
    update_operator_json()
