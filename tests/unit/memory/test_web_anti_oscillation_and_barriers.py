# Copyright 2026 Google LLC
# Unit tests for Web Anti-Oscillation, Account Selection, Permission, and Location Barrier Detection

import pytest
from artemis.memory.conversation_memory import ConversationMemory
from artemis.memory.entity_extractor import ScreenEntityExtractor
from artemis.memory.intent_classifier import TaskIntent
from artemis.memory.goal_enricher import GoalEnricher


class TestWebAntiOscillationAndBarriers:
    """Test suite ensuring zero launcher oscillation and reliable human handover on barriers."""

    def test_goal_enricher_explicit_web_domain(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        
        goal = "I want to buy a Nike Shoes from Nike.com"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        
        # Must select Direct Web Store Protocol and forbid HOME / launcher search
        assert "Direct Web Store Protocol" in enriched
        assert "DO NOT search the launcher for mobile apps" in enriched
        assert "STRICTLY FORBIDDEN to press HOME" in enriched
        assert "Hybrid Mobile-First Protocol" not in enriched

    def test_goal_enricher_active_chrome_no_home_press(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        memory.working_memory.current_app = "com.android.chrome"
        
        goal = "I want to buy shoes from Nike.com"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        
        # When explicit website is requested and Chrome is open, stay in Chrome
        assert "Direct Web Store Protocol" in enriched
        assert "Chrome is already open in foreground" in enriched
        assert "do NOT press HOME" in enriched

    def test_goal_enricher_krave_mart_with_chrome_active_exits_chrome(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        memory.working_memory.current_app = "com.android.chrome"
        
        goal = "Order milk from Krave Mart"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        
        # Strictly-Mobile must exit Chrome even if Chrome was open!
        assert "Category 1: Strictly Mobile-Only Protocol" in enriched
        assert "DO NOT open Chrome or any website" in enriched
        assert "Press HOME to exit Chrome" in enriched

    def test_goal_enricher_local_utility_stays_on_device(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        
        goal = "Calculate 4500 multiplied by 18"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        assert "Device-Local Utility Protocol" in enriched
        assert "NEVER open Chrome" in enriched

    def test_detect_google_account_selection_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.google.android.gms", "text": "Choose an account", "resource-id": "header"},
            {"package": "com.google.android.gms", "text": "to continue to Nike", "resource-id": "sub_header"},
            {"package": "com.google.android.gms", "text": "Arslan Ali\narslan@example.com", "resource-id": "account_name"},
            {"package": "com.google.android.gms", "text": "Add another account", "resource-id": "add_account"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "ACCOUNT_SELECTION"
        assert "Google Account selection" in result.barrier_reason
        assert "Google account" in result.barrier_speak
        assert result.current_screen == "account_selection"

    def test_detect_system_location_permission_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.google.android.permissioncontroller", "text": "Allow Chrome to access this device's location?", "resource-id": "permission_message"},
            {"package": "com.google.android.permissioncontroller", "text": "While using the app", "resource-id": "permission_allow_foreground_only_button"},
            {"package": "com.google.android.permissioncontroller", "text": "Only this time", "resource-id": "permission_allow_one_time_button"},
            {"package": "com.google.android.permissioncontroller", "text": "Don't allow", "resource-id": "permission_deny_button"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "PERMISSION"
        assert "Permission dialog" in result.barrier_reason
        assert "permission" in result.barrier_speak.lower()
        assert result.current_screen == "permission_dialog"

    def test_detect_country_location_selection_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.android.chrome", "text": "Select your Location", "resource-id": "title"},
            {"package": "com.android.chrome", "text": "Middle East", "resource-id": "region_me"},
            {"package": "com.android.chrome", "text": "Asia Pacific", "resource-id": "region_ap"},
            {"package": "com.android.chrome", "text": "Europe", "resource-id": "region_eu"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "LOCATION_OR_COUNTRY"
        assert "Country/Location selection" in result.barrier_reason
        assert "location" in result.barrier_speak.lower() or "country" in result.barrier_speak.lower()

    def test_goal_enricher_krave_mart_strictly_mobile(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        
        goal = "Order milk from Krave Mart"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        assert "Category 1: Strictly Mobile-Only Protocol" in enriched
        assert "DO NOT open Chrome or any website" in enriched
        assert "Krave Mart" in enriched

    def test_goal_enricher_foodpanda_hybrid(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        
        goal = "Order pizza from Foodpanda"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        assert "Category 2: Hybrid Web-Capable Protocol" in enriched
        assert "fallback directly to Chrome/browser" in enriched

    def test_goal_enricher_canva_website_only(self):
        enricher = GoalEnricher()
        memory = ConversationMemory(session_id="test_session")
        
        goal = "Create a poster in Canva"
        enriched = enricher.enrich(goal, TaskIntent.NEW_TASK, memory)
        assert "Category 3: Website-Only Protocol" in enriched
        assert "Directly route to the official URL via Chrome" in enriched
