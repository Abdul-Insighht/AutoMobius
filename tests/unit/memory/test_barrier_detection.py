# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for Human-in-the-loop barrier detection and seamless multi-turn resume."""

import pytest
from artemis.memory.conversation_memory import ConversationMemory
from artemis.memory.entity_extractor import ScreenEntityExtractor
from artemis.memory.intent_classifier import IntentClassifier, TaskIntent
from artemis.memory.goal_enricher import GoalEnricher


class TestBarrierDetectionAndResume:
    """Test suite for sign-in, captcha, otp, and password barrier handling."""

    def test_detect_sign_in_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.amazon.mShop", "text": "Sign in to your account", "resource-id": "header"},
            {"package": "com.amazon.mShop", "text": "Enter mobile phone number or email", "resource-id": "email_field"},
            {"package": "com.amazon.mShop", "text": "Continue", "resource-id": "continue_btn"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "SIGN_IN"
        assert "sign in" in result.barrier_reason.lower()
        assert "sign in" in result.barrier_speak.lower()

    def test_detect_captcha_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.android.chrome", "text": "Verify you are human", "resource-id": "captcha_header"},
            {"package": "com.android.chrome", "text": "Type the characters you see above", "resource-id": "captcha_input"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "CAPTCHA"
        assert "captcha" in result.barrier_reason.lower()

    def test_detect_otp_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.daraz.android", "text": "Enter 6-digit verification code", "resource-id": "otp_title"},
            {"package": "com.daraz.android", "text": "Resend code in 45s", "resource-id": "resend_btn"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "OTP"
        assert "otp" in result.barrier_reason.lower()

    def test_detect_daraz_google_login_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.daraz.android", "text": "Welcome to Daraz! Please login", "resource-id": "login_header"},
            {"package": "com.daraz.android", "text": "Continue with Google", "resource-id": "google_login_btn"},
            {"package": "com.daraz.android", "text": "Enter Mobile Number / Email", "resource-id": "phone_field"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "SIGN_IN"
        assert "sign in" in result.barrier_reason.lower() or "login" in result.barrier_reason.lower()

    def test_detect_payment_barrier(self):
        extractor = ScreenEntityExtractor()
        ui_elements = [
            {"package": "com.daraz.android", "text": "Select Payment Method", "resource-id": "payment_title"},
            {"package": "com.daraz.android", "text": "Enter Card Details (CVV)", "resource-id": "card_input"},
        ]
        result = extractor.extract_from_ui_elements(ui_elements)
        assert result.barrier_detected == "PAYMENT"
        assert "payment" in result.barrier_reason.lower()

    @pytest.mark.asyncio
    async def test_seamless_resume_after_barrier(self):
        """When a barrier was previously hit and user says 'done' or 'logged in', resume flow cleanly."""
        memory = ConversationMemory(session_id="resume-test")
        # Simulate prior turn stopping on Sign-in barrier
        memory.add_user_turn("Open Amazon and buy bread")
        memory.update_screen_entities(
            entities=[],
            app_name="com.amazon.mShop",
            screen_type="sign_in",
            barrier_type="SIGN_IN",
            barrier_reason="User action required: Please sign in.",
        )
        memory.add_assistant_turn("Paused for user action: Please sign in.")

        # User now manual signs in on phone and speaks "Logged in"
        classifier = IntentClassifier(ctx=None)
        enricher = GoalEnricher()

        user_resume_prompt = "logged in"
        memory.add_user_turn(user_resume_prompt)

        intent = await classifier.classify(user_resume_prompt, memory)
        assert intent == TaskIntent.NAVIGATE_DEEPER

        enriched_goal = enricher.enrich(user_resume_prompt, intent, memory)
        assert "User resolved SIGN_IN barrier" in enriched_goal
        assert "com.amazon.mShop" in enriched_goal
