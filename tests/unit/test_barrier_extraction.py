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

import pytest
from artemis.memory.entity_extractor import ScreenEntityExtractor


def test_barrier_detection_login_with_missing_fields():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.daraz.android", "className": "android.widget.TextView", "text": "Welcome to Daraz! Please login."},
        {"className": "android.widget.EditText", "resource-id": "com.daraz.android:id/phone_input", "text": "Enter Phone Number"},
        {"className": "android.widget.Button", "text": "Send code via SMS"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "SIGN_IN"
    assert "Phone Number" in result.missing_fields
    assert "User action required" in (result.barrier_reason or "")
    assert "Phone Number" in (result.barrier_speak or "")


def test_barrier_detection_otp_screen():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.daraz.android", "className": "android.widget.TextView", "text": "Verify Phone Number"},
        {"className": "android.widget.TextView", "text": "Enter the 6-digit code sent to your phone"},
        {"className": "android.widget.EditText", "resource-id": "com.daraz.android:id/otp_input", "text": ""},
        {"className": "android.widget.Button", "text": "Verify"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "OTP"
    assert "OTP Code" in result.missing_fields or "OTP verification code" in result.missing_fields
    assert "User action required" in (result.barrier_reason or "")


def test_barrier_detection_cleared_on_product_or_cart():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.daraz.android", "className": "android.widget.TextView", "text": "Wireless Bluetooth Earbuds"},
        {"className": "android.widget.TextView", "text": "Rs. 2,500"},
        {"className": "android.widget.Button", "text": "Add to Cart"},
        {"className": "android.widget.Button", "text": "Buy Now"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected is None
    assert len(result.missing_fields) == 0
    assert len(result.entities) >= 1


def test_barrier_detection_multiple_restaurant_branches():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.android.chrome", "className": "android.widget.TextView", "text": "Foodpanda"},
        {"className": "android.widget.TextView", "text": "McDonald's - Gujranwala in Restaurants"},
        {"className": "android.widget.TextView", "text": "McDonald's - GT Road in Restaurants"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "CLARIFICATION"
    assert "branches" in result.barrier_reason.lower() or "restaurant" in result.barrier_reason.lower()
    assert "Gujranwala" in result.barrier_speak or "GT Road" in result.barrier_speak


def test_barrier_detection_color_family_variant_modal():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.android.chrome", "className": "android.widget.TextView", "text": "Rs. 747"},
        {"className": "android.widget.TextView", "text": "Color Family"},
        {"className": "android.widget.RadioButton", "text": "Black"},
        {"className": "android.widget.RadioButton", "text": "Silver"},
        {"className": "android.widget.Button", "text": "Add to Cart"},
        {"className": "android.widget.Button", "text": "Buy Now"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "CLARIFICATION"
    assert "radio boxes" in result.barrier_reason.lower() or "options" in result.barrier_reason.lower() or "variants" in result.barrier_reason.lower()
    assert "Black" in result.barrier_reason or "Black" in result.barrier_speak or "Silver" in result.barrier_speak


def test_barrier_detection_multiple_search_products():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.android.chrome", "className": "android.widget.TextView", "text": "Daraz search results"},
        {"className": "android.widget.TextView", "text": "filters"},
        {"className": "android.widget.TextView", "text": "Original Kashmiri Baqarkhani Bread"},
        {"className": "android.widget.TextView", "text": "Rs. 700"},
        {"className": "android.widget.TextView", "text": "Dawn Sandwich Bread Fresh"},
        {"className": "android.widget.TextView", "text": "Rs. 150"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "CLARIFICATION"
    assert "search results show multiple" in result.barrier_reason.lower() or "multiple products" in result.barrier_reason.lower()
    assert "Baqarkhani" in result.barrier_reason or "Dawn" in result.barrier_reason


def test_barrier_detection_booking_missing_dates_calendar():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.android.chrome", "className": "android.widget.TextView", "text": "Booking.com - Select dates"},
        {"className": "android.widget.TextView", "text": "October 2026"},
        {"className": "android.widget.TextView", "text": "Mon, 12 Oct"},
        {"className": "android.widget.Button", "text": "Done"},
        {"className": "android.widget.TextView", "text": "Check-in date"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.barrier_detected == "CLARIFICATION"
    assert "Check-in Date" in result.missing_fields
    assert "Check-out Date" in result.missing_fields
    assert "check-in and check-out dates" in (result.barrier_speak or "").lower() or "dates" in (result.barrier_speak or "").lower()


def test_contextual_speech_booking_domain_never_says_cart():
    from artemis.interfaces.ws_gateway import generate_contextual_speech
    
    # Booking task must never mention cart or add to cart
    speak, status = generate_contextual_speech(
        goal="I wish to book a hotel room in standard room for two adults on Booking.com",
        screen_type="search_results",
    )
    assert "cart" not in speak.lower()
    assert "buy now" not in speak.lower()
    assert "hotel" in speak.lower() or "options" in speak.lower()


def test_contextual_speech_messaging_and_media():
    from artemis.interfaces.ws_gateway import generate_contextual_speech

    # WhatsApp messaging
    speak_msg, _ = generate_contextual_speech(goal="open WhatsApp and send message to Hussain")
    assert "cart" not in speak_msg.lower()
    assert "buy now" not in speak_msg.lower()
    assert "hussain" in speak_msg.lower()

    # YouTube video
    speak_media, _ = generate_contextual_speech(goal="open YouTube and play AI news")
    assert "cart" not in speak_media.lower()
    assert "playing" in speak_media.lower() or "options" in speak_media.lower()


