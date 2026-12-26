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

"""Post-execution screen entity and UI state extractor."""

from typing import Any
import re
from pydantic import BaseModel, Field

from artemis.memory.conversation_memory import ScreenEntity
from artemis.utils.logger import get_logger

logger = get_logger(__name__)

PRICE_REGEX = re.compile(
    r"(?:Rs\.?|PKR|INR|₹|\$|USD|EUR|€|GBP|£)\s*[\d,]+(?:\.\d{1,2})?|[\d,]+(?:\.\d{1,2})?\s*(?:Rs\.?|PKR|INR|₹|\$|EUR|€|GBP|£)",
    re.IGNORECASE,
)


class ExtractionResult(BaseModel):
    """Result of screen entity extraction."""

    entities: list[ScreenEntity] = Field(default_factory=list)
    current_app: str | None = None
    current_screen: str | None = None
    search_query: str | None = None
    barrier_detected: str | None = None
    barrier_reason: str | None = None
    barrier_speak: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    ad_detected: bool = False
    ad_type: str | None = None
    ad_close_target: dict[str, Any] | None = None


class ScreenEntityExtractor:
    """Extracts structured entities, active app, and screen semantics from the live device state."""

    async def extract_from_screen(self, driver: Any, ctx: Any = None) -> ExtractionResult:
        """Capture live screen state and extract entities."""
        if not driver:
            return ExtractionResult()

        try:
            screen_data = await driver.get_screen_data(skip_settling=True)
            if not screen_data:
                return ExtractionResult()

            ui_elements = getattr(screen_data, "ui_elements", None) or []
            return self.extract_from_ui_elements(ui_elements)
        except Exception as e:
            logger.warning(f"ScreenEntityExtractor error: {e}")
            return ExtractionResult()

    def extract_from_ui_elements(self, ui_elements: list[dict[str, Any]]) -> ExtractionResult:
        """Extract entities and infer screen semantics from UI hierarchy elements."""
        entities: list[ScreenEntity] = []
        detected_app = None
        detected_screen = "unknown"
        search_query = None

        seen_names = set()
        pending_price = None

        if not isinstance(ui_elements, (list, tuple)):
            return ExtractionResult()

        for idx, elem in enumerate(ui_elements):
            if not isinstance(elem, dict):
                continue

            raw_text = elem.get("text")
            raw_desc = elem.get("content-desc") or elem.get("content_description")
            raw_res_id = elem.get("resource-id") or elem.get("resource_id")
            raw_package = elem.get("package")
            bounds = elem.get("bounds")

            text = str(raw_text).strip() if raw_text is not None else ""
            desc = str(raw_desc).strip() if raw_desc is not None else ""
            res_id = str(raw_res_id).strip() if raw_res_id is not None else ""
            package = str(raw_package).strip() if raw_package is not None else ""
            # Filter out Android system UI & status bar elements completely
            if package == "com.android.systemui" or "systemui" in package.lower():
                continue

            if package and not detected_app and "launcher" not in package.lower() and "systemui" not in package.lower():
                detected_app = package

            label = text or desc
            if not label or len(label) < 2:
                continue

            # [PREVIOUS STATUS BAR FILTER - KEPT AS COMMENTED REFERENCE]:
            # if any(noise in label.lower() for noise in ["battery", "wifi", "am", "pm", "screenshot", "notification"]):
            #     if len(label) < 6:
            #         continue

            # Strict system/status bar and telemetry noise filtering
            lower_lbl = label.lower()
            if any(noise in lower_lbl for noise in [
                "battery", "wifi", "signal", "four bars", "three bars", "two bars", "one bar",
                "cellular", "bluetooth", "notification", "screenshot", "status bar", "navigation bar"
            ]):
                continue

            # Check if this text is a price
            price_match = PRICE_REGEX.search(label)
            if price_match and len(label) <= 20:
                pending_price = label
                continue

            # Check for search query indicators
            if "search" in res_id.lower() or "query" in res_id.lower():
                if text and len(text) > 1 and "search" not in text.lower():
                    search_query = text

            # Detect screen type based on element signatures
            lower_label = label.lower()
            if any(c in lower_label for c in ["add to cart", "buy now", "in stock", "deliver to", "product details", "specifications"]):
                detected_screen = "product_detail"
            elif any(c in lower_label for c in [
                "checkout", "order total", "place your order", "place order", "confirm order",
                "order review", "order summary", "proceed to pay", "proceed to checkout"
            ]):
                detected_screen = "checkout"
            # [PREVIOUS CART DETECTION - KEPT AS COMMENTED REFERENCE]:
            # elif any(c in lower_label for c in [
            #     "cart", "shopping cart", "my cart", "your cart", "subtotal", "proceed to buy",
            #     "view cart", "shopping bag", "basket"
            # ]):
            #     detected_screen = "cart"
            elif any(c in lower_label for c in [
                "shopping cart", "my cart", "your cart", "cart subtotal", "items in cart",
                "view cart", "shopping bag"
            ]) or (lower_label == "cart" and not any(b in (detected_app or "").lower() for b in ["chrome", "browser", "settings"])):
                detected_screen = "cart"
            elif any(c in lower_label for c in ["results for", "filters", "filter", "sort by", "sort", "items found"]):
                detected_screen = "search_results"

            # Clean name
            clean_name = re.sub(r"\s+", " ", label).strip()
            if clean_name.lower() in seen_names:
                continue

            # Filter out UI controls, status bar, and generic texts from being product entities
            is_generic_button = (
                clean_name.lower() in [
                    "ok", "cancel", "back", "home", "search", "menu", "close",
                    "next", "skip", "continue", "submit", "apply", "clear",
                    "add to cart", "buy now", "proceed to buy", "place order",
                    "buy it now", "see all", "view all", "in stock", "out of stock",
                    "overview", "my cart", "your cart", "cart", "all", "subtotal", "tabs",
                    "chrome", "google", "share", "more options", "open in app",
                    "search or type url", "new tab", "bookmarks", "downloads", "history"
                ]
                or any(noise in clean_name.lower() for noise in ["wifi signal", "phone four bars", "battery level", "search or type url"])
                or bool(re.match(r'^\d{1,2}:\d{2}(\s*(am|pm))?$', clean_name, re.IGNORECASE))
                or bool(re.match(r'^(my\s*cart|cart)\s*\(\d+\)$', clean_name, re.IGNORECASE))
            )

            # Validate bounds format (must be list/tuple of numbers)
            safe_bounds = None
            if isinstance(bounds, (list, tuple)) and len(bounds) >= 4:
                try:
                    safe_bounds = [int(b) for b in bounds[:4]]
                except (ValueError, TypeError):
                    safe_bounds = None

            if not is_generic_button and len(clean_name) >= 3:
                seen_names.add(clean_name.lower())
                entity = ScreenEntity(
                    name=clean_name,
                    price=pending_price,
                    position_index=len(entities) + 1,
                    bounds=safe_bounds,
                    element_id=res_id or None,
                )
                entities.append(entity)
                pending_price = None  # consumed

        # Scan for user action barriers (Sign in, Captcha, OTP, Password, Payment)
        barrier_detected = None
        barrier_reason = None
        barrier_speak = None
        missing_fields: list[str] = []

        all_text_combined = " ".join([
            f"{(e.get('text') or '')} {(e.get('content-desc') or '')} {(e.get('resource-id') or '')}"
            for e in ui_elements if isinstance(e, dict)
        ]).lower()

        # Check if a "Send Code" / "Get OTP" button is visible on screen
        has_send_code_btn = any(
            any(k in f"{(e.get('text') or '')} {(e.get('content-desc') or '')}".lower() for k in ["send code", "get code", "request otp", "send otp", "get otp", "resend code"])
            for e in ui_elements if isinstance(e, dict)
        )

        phone_input_filled = False
        has_empty_otp_field = False
        for e in ui_elements:
            if not isinstance(e, dict):
                continue
            c_name = str(e.get("className") or e.get("class") or "").lower()
            e_text = str(e.get("text") or "").strip()
            e_desc = str(e.get("content-desc") or e.get("content_description") or "").lower()
            e_id = str(e.get("resource-id") or e.get("resource_id") or "").lower()
            field_hint = f"{e_text} {e_desc} {e_id}".lower()
            is_input = "edittext" in c_name or "input" in c_name or "text_input" in e_id or "field" in e_id
            if is_input:
                digits_count = sum(c.isdigit() for c in e_text)
                if any(k in field_hint for k in ["phone", "mobile", "number"]) and digits_count >= 7:
                    phone_input_filled = True
                if any(k in field_hint for k in ["otp", "pin", "verification", "code"]) and digits_count < 4:
                    has_empty_otp_field = True

        # Helper to inspect input fields and missing details
        def inspect_missing_fields() -> list[str]:
            # If phone number is filled and "Send Code" button is on screen, no fields are missing (ready to tap Send Code)
            if has_send_code_btn and phone_input_filled and not has_empty_otp_field:
                return []

            missing = []
            has_phone = any(k in all_text_combined for k in ["phone", "mobile", "number"])
            has_otp = any(k in all_text_combined for k in ["otp", "verification code", "6-digit", "4-digit", "sms code", "one-time", "enter code"])
            has_password = any(k in all_text_combined for k in ["password", "passcode", "pin"])
            has_email = any(k in all_text_combined for k in ["email", "e-mail"])
            has_payment = any(k in all_text_combined for k in ["card number", "cvv", "expiry", "easypaisa", "jazzcash"])

            # Check if any edit texts are empty or contain placeholder text
            for e in ui_elements:
                if not isinstance(e, dict):
                    continue
                c_name = str(e.get("className") or e.get("class") or "").lower()
                e_text = str(e.get("text") or "").strip()
                e_desc = str(e.get("content-desc") or e.get("content_description") or "").strip()
                e_id = str(e.get("resource-id") or e.get("resource_id") or "").lower()

                field_hint = f"{e_text} {e_desc} {e_id}".lower()

                # If it's an EditText / input
                is_input = (
                    "edittext" in c_name
                    or "input" in c_name
                    or "text_input" in e_id
                    or "field" in e_id
                    or "spinner" in c_name
                    or "combobox" in c_name
                    or "select" in c_name
                )
                is_empty = not e_text or e_text.lower() in [
                    "enter phone number", "enter mobile", "phone number", "mobile number",
                    "enter password", "password", "enter otp", "code", "enter email",
                    "email", "card number", "cvv", "mm/yy", "select delivery city",
                    "select city", "first name", "last name", "address", "apartment",
                    "delivery city", "city"
                ]

                if is_input and is_empty:
                    if ("phone" in field_hint or "mobile" in field_hint) and "Phone Number" not in missing and not phone_input_filled:
                        missing.append("Phone Number")
                    elif ("otp" in field_hint or "code" in field_hint) and "OTP Code" not in missing:
                        missing.append("OTP Code")
                    elif ("password" in field_hint or "pin" in field_hint) and "Password" not in missing:
                        missing.append("Password")
                    elif ("email" in field_hint) and "Email" not in missing:
                        missing.append("Email")
                    elif ("card" in field_hint or "cvv" in field_hint) and "Card Details" not in missing:
                        missing.append("Card Details")
                    elif ("city" in field_hint) and "Delivery City" not in missing:
                        missing.append("Delivery City")
                    elif ("first name" in field_hint) and "First Name" not in missing:
                        missing.append("First Name")
                    elif ("last name" in field_hint) and "Last Name" not in missing:
                        missing.append("Last Name")
                    elif ("address" in field_hint or "street" in field_hint) and "Shipping Address" not in missing:
                        missing.append("Shipping Address")

            # Check for non-input prompt buttons indicating missing shipping address
            has_missing_address_prompt = any(
                any(k in f"{(e.get('text') or '')} {(e.get('content-desc') or '')}".lower() for k in [
                    "add address", "add delivery address", "add shipping address", "add a delivery address",
                    "add a shipping address", "add new address", "select address", "select delivery address",
                    "select shipping address", "choose address", "choose delivery address", "no address selected",
                    "no address", "please add address", "please add a delivery address", "enter delivery address",
                    "enter shipping address", "select delivery city", "please select a valid city",
                    "deliver to: select address", "where should we deliver"
                ])
                for e in ui_elements if isinstance(e, dict)
            )
            if has_missing_address_prompt and "Shipping Address" not in missing:
                missing.append("Shipping Address")

            # Check for missing payment method prompt
            has_missing_payment_prompt = any(
                any(k in f"{(e.get('text') or '')} {(e.get('content-desc') or '')}".lower() for k in [
                    "select payment method", "add payment method", "choose payment method",
                    "please select payment method", "no payment method", "add card", "select a payment method"
                ])
                for e in ui_elements if isinstance(e, dict)
            )
            if has_missing_payment_prompt and "Payment Method" not in missing:
                missing.append("Payment Method")

            return missing

        # Check for Ad / Interstitial overlay
        ad_detected = False
        ad_type = None
        ad_close_target = None
        try:
            from artemis.utils.ad_detector import detect_ad_overlay
            ad_check = detect_ad_overlay(ui_elements)
            if ad_check.get("ad_detected"):
                ad_detected = True
                ad_type = ad_check.get("ad_type")
                ad_close_target = ad_check.get("close_target")
                logger.info(f"ScreenEntityExtractor: Ad detected ({ad_type}), close target: {ad_close_target}")
        except Exception as ad_e:
            logger.debug(f"ScreenEntityExtractor ad check skipped: {ad_e}")

        # Comprehensive detection for content, search results, shopping listings, and travel/hotel listings
        is_travel_or_hotel = any(k in all_text_combined for k in [
            "hotel", "hotels", "properties", "rooms", "adults", "children", "check in", "check out",
            "check-in", "check-out", "booking.com", "stays", "apartments", "entire homes", "pkr", "usd"
        ])
        is_search_page = any(k in all_text_combined for k in [
            "sort", "filter", "filters", "results for", "search results", "showing results", "items found"
        ])
        is_checkout_or_form = (
            detected_screen in ["checkout", "payment_entry", "sign_in", "password_entry", "otp_verification", "captcha_verification"]
            or any(k in all_text_combined for k in [
                "shipping address", "delivery address", "select delivery city",
                "please select a valid city", "contact information", "shipping details",
                "order summary", "delivery information", "first name", "last name",
                "card number", "cvv", "enter otp", "enter password",
                "place order", "place your order", "confirm order", "proceed to pay", "review order"
            ])
        )

        is_barrier_indicator = any(k in all_text_combined for k in [
            "captcha", "robot", "human", "verify you", "puzzle verification",
            "otp", "verification code", "sms code", "6-digit", "4-digit", "resend code", "verify phone number",
            "password", "passcode", "pin",
            "sign in", "login", "log in", "welcome to daraz", "welcome! please login", "continue with google",
            "continue with facebook", "select payment method", "payment method", "card details", "card number", "cvv",
            "choose an account", "sign in with google", "access this device's location", "select your location", "select country", "pk & other countries",
        ])

        # Detect item customization modal / variant options (e.g. Color Family, Happy Meal Toy vs Book, sauces, size, color)
        has_customization_signature = (
            any(k in all_text_combined for k in [
                "please select", "select 1", "choose 1", "required", "select up to",
                "choose your", "select your", "frequently bought together",
                "customize", "customise", "choice of", "add-ons", "addons",
                "select size", "select color", "select flavour", "select flavor",
                "color family", "variation", "variant", "variants", "specification",
                "happy meal toy", "pick up or delivery", "delivery or pickup",
                "deliver or pick up"
            ])
            and any(k in all_text_combined for k in [
                "add to cart", "add to bag", "add item", "update item", "done", "add to basket", "buy now"
            ])
        )
        has_checkable_elements = any(
            (e.get("checkable") is True)
            or ("radio" in str(e.get("className") or e.get("class") or "").lower())
            or ("checkbox" in str(e.get("className") or e.get("class") or "").lower())
            for e in ui_elements if isinstance(e, dict)
        )
        # Check for multi-variant swatches & colors (Amazon, Daraz, Nike, AliExpress)
        distinct_colors_found = [
            c for c in ["black", "grey", "gray", "white", "silver", "blue", "red", "pink", "green", "gold", "yellow", "purple", "orange"]
            if re.search(rf"\b{c}\b", all_text_combined)
        ]
        has_color_swatches = len(distinct_colors_found) >= 2 and any(k in all_text_combined for k in ["color", "colour", "selected color", "in stock", "stock", "price", "delivery"])
        has_variant_indicator = any(k in all_text_combined for k in [
            "color:", "colour:", "selected color", "color family", "variation", "variant", "variants", "size:", "select size", "select color"
        ])
        has_customization_modal = (
            has_customization_signature
            or (has_checkable_elements and has_add_button)
            or (has_color_swatches and has_add_button)
            or (has_variant_indicator and len(distinct_colors_found) >= 2 and has_add_button)
        )

        customization_options: list[str] = []
        if has_customization_modal:
            for e in ui_elements:
                if not isinstance(e, dict):
                    continue
                c_name = str(e.get("className") or e.get("class") or "").lower()
                e_text = str(e.get("text") or "").strip()
                e_desc = str(e.get("content-desc") or e.get("content_description") or "").strip()
                lbl = e_text or e_desc
                if not lbl or len(lbl) < 2:
                    continue
                is_chk = e.get("checkable") is True or "radio" in c_name or "checkbox" in c_name
                lower_lbl = lbl.lower()
                if lower_lbl in [
                    "add to cart", "add to bag", "add to basket", "update item", "done", "buy now",
                    "cancel", "close", "required", "optional", "free", "please select 1",
                    "select 1", "choose 1", "others around you liked this", "frequently bought together",
                    "color family", "quantity", "price"
                ]:
                    continue
                clean_opt = re.sub(r"\s*(?:\+?\s*(?:Rs\.?|PKR|\$)\s*[\d,]+(?:\.\d+)?|Free|\(\s*Free\s*\))\s*$", "", lbl, flags=re.IGNORECASE).strip()
                clean_opt = re.sub(r"^(?:please\s+select\s+\d+|choose\s+\d+|select\s+1)\s*[:\-]?\s*", "", clean_opt, flags=re.IGNORECASE).strip()
                if is_chk or any(w in lower_lbl for w in [
                    "toy", "book", "sauce", "bites", "fries", "drink", "small", "medium", "large", "flavour", "flavor", "mayonnaise", "ketchup",
                    "color", "black", "white", "blue", "red", "grey", "gray", "silver", "gold", "pink", "green", "size", "storage", "gb", "variant", "wireless", "wired"
                ]):
                    if clean_opt and len(clean_opt) >= 2 and clean_opt.lower() not in [o.lower() for o in customization_options]:
                        customization_options.append(clean_opt)

            if not customization_options and distinct_colors_found:
                customization_options = [c.capitalize() for c in distinct_colors_found[:4]]

        # Detect multiple restaurant / store branches requiring user disambiguation
        has_multiple_branches = False
        branch_options: list[str] = []
        is_food_or_store = any(k in all_text_combined for k in ["foodpanda", "restaurant", "restaurants", "mcdonald", "kfc", "domino", "subway", "pizza"]) or any(k in (detected_app or "").lower() for k in ["food", "panda"])
        if is_food_or_store:
            for e in ui_elements:
                if not isinstance(e, dict):
                    continue
                t = str(e.get("text") or e.get("content-desc") or "").strip()
                if not t or len(t) < 5:
                    continue
                lower_t = t.lower()
                if (" - " in t or " – " in t or "in restaurants" in lower_t) and any(b in lower_t for b in ["mcdonald", "kfc", "domino", "subway", "pizza", "burger", "cafe", "store"]):
                    clean_b = re.sub(r"\s+in\s+Restaurants.*$", "", t, flags=re.IGNORECASE).strip()
                    if clean_b and clean_b not in branch_options and len(branch_options) < 4:
                        branch_options.append(clean_b)
            if len(branch_options) >= 2:
                has_multiple_branches = True

        # Detect multiple cart items or checkout options requiring user clarification
        has_multiple_cart_items = (
            detected_screen == "cart" and len(entities) > 1
        )
        has_multiple_checkout_options = (
            detected_screen == "checkout"
            and not missing_fields
            and not (any(k in all_text_combined for k in ["place order", "place your order", "confirm order", "pay now"]) and any(k in all_text_combined for k in ["delivering to", "shipping to", "address", "order total"]))
            and (
                any(k in all_text_combined for k in [
                    "select delivery option", "delivery options", "shipping method",
                    "choose option", "multiple options", "select option", "select shipping",
                    "delivery speed", "choose delivery speed", "select payment method",
                    "choose payment method", "deliver or pick up", "delivery or pickup"
                ])
            )
        )

        # [PREVIOUS MULTIPLE OPTIONS / RESULTS LOGIC - KEPT AS COMMENTED REFERENCE]:
        # is_content_or_results_page = (
        #     not is_checkout_or_form and not is_barrier_indicator and not ad_detected and not has_multiple_cart_items and not has_multiple_checkout_options and not has_customization_modal and not has_multiple_branches and (
        #         (detected_screen in ["search_results", "product_detail"] and not has_customization_modal and not has_multiple_branches)
        #         or (detected_screen == "cart" and len(entities) <= 1)
        #         or (is_travel_or_hotel and is_search_page)
        #         or (is_travel_or_hotel and len(entities) >= 1)
        #         or (detected_screen == "search_results" and len(entities) >= 2)
        #     )
        # )

        # Detect multiple search catalog products on e-commerce platforms requiring user disambiguation
        # (Prevents blindly auto-selecting result[0] when generic products like bread, shampoo, mouse are searched)
        has_multiple_search_products = False
        catalog_items: list[str] = []
        is_e_commerce_search = (
            detected_screen == "search_results"
            and (
                any(k in (detected_app or "").lower() for k in ["daraz", "amazon", "aliexpress", "ebay", "walmart"])
                or any(k in all_text_combined for k in ["daraz", "amazon", "aliexpress", "add to cart", "buy now", "free delivery", "rs.", "pkr", "items found", "results for", "search results"])
            )
            and any(e.price for e in entities)
        )
        if is_e_commerce_search:
            for e in entities:
                if e.name and len(e.name) > 4 and not any(k in e.name.lower() for k in ["cart", "filter", "sort", "results", "daraz", "amazon", "overview", "subtotal"]):
                    price_suffix = f" ({e.price})" if e.price else ""
                    clean_item_label = f"{e.name[:45]}{price_suffix}"
                    if clean_item_label not in catalog_items and len(catalog_items) < 3:
                        catalog_items.append(clean_item_label)
            if len(catalog_items) >= 2:
                has_multiple_search_products = True

        # Detect travel / hotel booking missing dates calendar modal
        # When a calendar date picker is open (e.g. Booking.com, Airbnb, Agoda, Skyscanner)
        has_calendar_date_modal = (
            is_travel_or_hotel
            and any(k in all_text_combined for k in [
                "select dates", "choose dates", "check-in date", "check-out date",
                "check in date", "check out date", "when are you going", "travel dates",
                "select your dates", "dates of your stay", "check-in", "check-out"
            ])
            and any(k in all_text_combined for k in ["done", "select", "apply", "confirm", "search"])
            and any(k in all_text_combined for k in [
                "january", "february", "march", "april", "may", "june",
                "july", "august", "september", "october", "november", "december",
                "mon", "tue", "wed", "thu", "fri", "sat", "sun"
            ])
        )

        # Detect multiple hotel options on travel search results requiring user disambiguation
        has_multiple_hotel_options = False
        hotel_catalog_items: list[str] = []
        if is_travel_or_hotel and is_search_page:
            for e in entities:
                if e.name and len(e.name) > 4 and not any(k in e.name.lower() for k in ["filter", "sort", "booking", "stays", "overview", "search"]):
                    price_suffix = f" ({e.price})" if e.price else ""
                    clean_h_label = f"{e.name[:45]}{price_suffix}"
                    if clean_h_label not in hotel_catalog_items and len(hotel_catalog_items) < 3:
                        hotel_catalog_items.append(clean_h_label)
            if len(hotel_catalog_items) >= 2:
                has_multiple_hotel_options = True

        # [PREVIOUS MULTIPLE SEARCH PRODUCTS / RESULTS LOGIC - KEPT AS COMMENTED REFERENCE]:
        # is_content_or_results_page = (
        #     not is_checkout_or_form and not is_barrier_indicator and not ad_detected and not has_multiple_cart_items and not has_multiple_checkout_options and not has_customization_modal and not has_multiple_branches and not has_multiple_search_products and (
        #         (detected_screen in ["search_results", "product_detail"] and not has_customization_modal and not has_multiple_branches and not has_multiple_search_products)
        #         or (detected_screen == "cart" and len(entities) <= 1)
        #         or (is_travel_or_hotel and is_search_page)
        #         or (is_travel_or_hotel and len(entities) >= 1)
        #         or (detected_screen == "search_results" and not has_multiple_search_products and len(entities) >= 2)
        #     )
        # )

        is_content_or_results_page = (
            not is_checkout_or_form
            and not is_barrier_indicator
            and not ad_detected
            and not has_multiple_cart_items
            and not has_multiple_checkout_options
            and not has_customization_modal
            and not has_multiple_branches
            and not has_multiple_search_products
            and not has_calendar_date_modal
            and not has_multiple_hotel_options
            and (
                (detected_screen in ["search_results", "product_detail"] and not has_customization_modal and not has_multiple_branches and not has_multiple_search_products and not has_multiple_hotel_options)
                or (detected_screen == "cart" and len(entities) <= 1)
                or (is_travel_or_hotel and not has_calendar_date_modal and not has_multiple_hotel_options and is_search_page)
                or (is_travel_or_hotel and not has_calendar_date_modal and not has_multiple_hotel_options and len(entities) >= 1)
                or (detected_screen == "search_results" and not has_multiple_search_products and not has_multiple_hotel_options and len(entities) >= 2)
            )
        )

        # If this is a content, search results, or hotel listings page, dismiss all barriers
        if is_content_or_results_page:
            barrier_detected = None
            barrier_reason = None
            barrier_speak = None
            missing_fields = []
            if detected_screen == "unknown":
                detected_screen = "search_results"
        elif has_calendar_date_modal:
            barrier_detected = "CLARIFICATION"
            barrier_reason = "Booking.com requires check-in and check-out dates. Kin dates (check-in aur check-out) ke liye hotel search karna chahte hain?"
            barrier_speak = "Booking.com requires check-in and check-out dates. Please specify your travel dates."
            missing_fields = ["Check-in Date", "Check-out Date"]
            detected_screen = "calendar_date_selection"
        elif has_multiple_hotel_options:
            hotels_desc = ", ".join(hotel_catalog_items)
            barrier_detected = "CLARIFICATION"
            barrier_reason = f"Search results show multiple hotel options ({hotels_desc}). Which hotel would you like to view or book?"
            barrier_speak = f"Found several hotel options on your screen: {hotels_desc}. Which hotel would you like to select?"
            detected_screen = "hotel_disambiguation"
        elif has_multiple_branches:
            branches_desc = ", ".join(branch_options[:3])
            barrier_detected = "CLARIFICATION"
            barrier_reason = f"Multiple restaurant / store branches found on screen: {branches_desc}. Which branch would you like to select?"
            barrier_speak = f"Multiple branches are available on your screen: {branches_desc}. Which specific branch would you like to order from?"
            detected_screen = "branch_selection"
        elif has_multiple_search_products:
            prods_desc = ", ".join(catalog_items)
            barrier_detected = "CLARIFICATION"
            barrier_reason = f"Search results show multiple product options ({prods_desc}). Which specific item would you like to buy or view before adding to cart?"
            barrier_speak = f"Search results show multiple options on your screen: {prods_desc}. Which item would you like to select?"
            detected_screen = "search_disambiguation"
        elif has_customization_modal:
            options_desc = ", ".join(customization_options[:4]) if customization_options else "options / variants"
            barrier_detected = "CLARIFICATION"
            barrier_reason = f"Product options / radio boxes / variants required: {options_desc}. Which option would you like to select?"
            barrier_speak = f"Please choose your preferred option for this item: {options_desc}. Which one would you like?"
            detected_screen = "item_customization"
        elif has_multiple_cart_items:
            # Prefer longer, descriptive product names over short UI artifacts
            product_candidates = [
                e.name for e in entities 
                if e.name and len(e.name) > 4 and not any(k in e.name.lower() for k in ["cart", "overview", "am", "pm", "subtotal", "daraz", "amazon", "chrome"])
            ]
            sample_items = product_candidates[:2] if product_candidates else [e.name for e in entities[:2] if e.name]
            items_desc = ", ".join(sample_items) if sample_items else f"{len(entities)} items"
            barrier_detected = "CLARIFICATION"
            barrier_reason = f"Cart section par multiple options mojood hain ({items_desc}). Which option do you want to proceed with, or should I checkout with all?"
            barrier_speak = f"Your cart has multiple items on your screen: {items_desc}. Which option would you like to proceed with, or should I proceed to checkout with all?"
            detected_screen = "cart"
        elif has_multiple_checkout_options:
            barrier_detected = "CLARIFICATION"
            if any(k in all_text_combined for k in ["cash on delivery", "jazzcash", "easypaisa", "payment method", "select payment"]):
                barrier_reason = "Multiple payment options available on checkout (e.g. Cash on Delivery, JazzCash, Card). Which payment option would you like to select?"
                barrier_speak = "There are multiple payment options on your checkout screen. Which payment method would you like to choose?"
            elif any(k in all_text_combined for k in ["pick up", "pickup", "deliver or pick up", "delivery or pickup"]):
                barrier_reason = "Delivery and Pick up options available on checkout. Would you like delivery or pick up?"
                barrier_speak = "Would you like your order delivered or for pick up?"
            else:
                barrier_reason = "Multiple options available on checkout page. Which option would you like to choose?"
                barrier_speak = "There are multiple options on your checkout screen. Which option would you like to select?"
            detected_screen = "checkout"
        else:
            # 0a. Check for Google Account Chooser / Account Selection Barrier
            if (
                any(c in all_text_combined for c in [
                    "choose an account", "choose an account to continue", "choose account to continue",
                    "sign in with google", "use your google account", "select an account",
                    "choose an account for", "to continue to"
                ]) and any(c in all_text_combined for c in [
                    "google", "add another account", "use another account", "manage accounts",
                    "to continue, google will share", "google play services"
                ])
            ):
                barrier_detected = "ACCOUNT_SELECTION"
                barrier_reason = "User action required: Google Account selection is displayed on screen ('Choose an account to continue'). Please select your account manually on your phone, then tell me to continue."
                barrier_speak = "Please select your Google account on your phone screen, and tell me to continue when done."
                detected_screen = "account_selection"

            # 0b. Check for System Permission Prompts (Location, Notifications, Audio, Photos)
            elif (
                any(c in all_text_combined for c in [
                    "access this device's location", "access your location", "device's location",
                    "send you notifications", "record audio", "access photos and videos",
                    "find, connect to, and determine the relative position"
                ]) and any(c in all_text_combined for c in [
                    "while using the app", "only this time", "don't allow", "allow", "deny",
                    "precise", "approximate"
                ])
            ):
                barrier_detected = "PERMISSION"
                barrier_reason = "User action required: Permission dialog is displayed on screen ('Allow permission'). Please grant or select your permission choice on screen, then tell me to continue."
                barrier_speak = "Please select your permission option on your phone screen, and tell me to continue when done."
                detected_screen = "permission_dialog"

            # 0c. Check for Country / Region / Location selection walls
            elif (
                any(c in all_text_combined for c in [
                    "select your location", "select location", "choose your location",
                    "select country", "select your country", "choose your country",
                    "choose your country or region", "select region", "deliver to: select country",
                    "where should we deliver", "enter delivery location", "select delivery location"
                ]) and any(c in all_text_combined for c in [
                    "pk & other countries", "pakistan", "middle east", "united states", "africa", "asia pacific", "europe", "americas"
                ]) and not is_search_page
            ):
                barrier_detected = "LOCATION_OR_COUNTRY"
                barrier_reason = "User action required: Country/Location selection is displayed on screen. Please select your country or location on screen, then tell me to continue."
                barrier_speak = "Please select your country or delivery location on your phone screen, and tell me to continue when done."
                detected_screen = "location_selection"

            # 1. Check for Captcha / Human Verification
            elif any(c in all_text_combined for c in [
                "verify you're human", "verify you are human", "enter the characters",
                "type the characters", "captcha", "security verification", "robot check",
                "are you a robot", "slide to verify", "puzzle verification"
            ]):
                barrier_detected = "CAPTCHA"
                missing_fields = ["Security puzzle / CAPTCHA"]
                barrier_reason = "User action required: Please solve the CAPTCHA / verification puzzle on your screen, then tell me to continue."
                barrier_speak = "User action required: Please complete the security verification on screen, and tell me to continue when done."
                detected_screen = "captcha_verification"

            # 2. Check for OTP / 2FA / Verification Code (requires actual OTP boxes or empty OTP field)
            elif (
                any(c in all_text_combined for c in [
                    "enter otp", "enter the 6-digit", "enter the code", "sent an otp", "sms verification",
                    "enter 4-digit", "enter 6-digit", "verify code", "code sent to", "enter verification code",
                    "verification code", "sms code", "verify phone number"
                ]) or has_empty_otp_field
            ) and not (has_send_code_btn and phone_input_filled and not has_empty_otp_field):
                barrier_detected = "OTP"
                missing_fields = inspect_missing_fields() or ["OTP verification code"]
                missing_str = ", ".join(missing_fields)
                barrier_reason = f"User action required: Please enter the {missing_str} on your screen, then tell me to continue."
                barrier_speak = f"User action required: Please enter the {missing_str} on your screen, and tell me to continue."
                detected_screen = "otp_verification"

            # 3. Check for Password
            elif any(c in all_text_combined for c in [
                "enter your password", "enter password", "forgot password", "password field",
                "input password", "type password", "enter passcode", "enter pin"
            ]):
                barrier_detected = "PASSWORD"
                missing_fields = inspect_missing_fields() or ["Password"]
                missing_str = ", ".join(missing_fields)
                barrier_reason = f"User action required: Please enter your {missing_str} on your screen, then tell me to continue."
                barrier_speak = f"User action required: Please enter your {missing_str} on your screen, and tell me to continue."
                detected_screen = "password_entry"

            # 4. Check for Checkout / Shipping Address / Delivery Form Details (Prioritized before generic Sign In)
            elif (
                detected_screen == "checkout"
                or any(c in all_text_combined for c in [
                    "shipping address", "delivery address", "select delivery city",
                    "select a valid city", "contact information", "shipping details",
                    "order summary", "delivery information", "delivery city", "place order",
                    "place your order", "confirm order", "order review", "proceed to pay"
                ])
            ) and any(k in all_text_combined for k in ["delivery", "shipping", "city", "first name", "last name", "address", "checkout", "order", "place order", "pay"]):
                missing_fields = inspect_missing_fields()
                if missing_fields:
                    barrier_detected = "CHECKOUT_DETAILS"
                    detected_screen = "checkout"
                    missing_str = f": {', '.join(missing_fields)}"
                    barrier_reason = f"User action required: Please add your delivery/shipping details{missing_str} on your screen, then tell me to continue or place order."
                    barrier_speak = f"Please add your delivery address and details on your screen, then tell me to continue or place the order."
                elif any(btn in all_text_combined for btn in ["place order", "place your order", "confirm order", "pay now"]):
                    # If all details are filled and "Place Order" button is visible, this is a Payment / Order Confirmation Barrier!
                    barrier_detected = "PAYMENT"
                    detected_screen = "checkout"
                    barrier_reason = "Order is ready on screen. Please review order details and tap Place Order or tell me to place order."
                    barrier_speak = "Your order is ready on screen. Please review your details and tell me to place order, or tap place order on your screen."
                else:
                    barrier_detected = None
                    barrier_reason = None
                    barrier_speak = None
                    if any(p in all_text_combined for p in ["pay now", "payfast", "payment method", "jazzcash", "easypaisa", "billing address"]):
                        detected_screen = "payment_entry"

            # 5. Check for Sign in / Login / Account Creation (ONLY if NOT a content/search results page)
            elif (
                any(c in all_text_combined for c in [
                    "sign in to your account", "sign in to continue", "log in to your account",
                    "enter email or mobile", "sign-in required", "please sign in to continue", "enter mobile phone number", "enter email address",
                    "welcome to daraz! please login", "welcome to daraz", "please login",
                    "welcome! please login", "welcome back, please sign in", "welcome back! please login", "login / sign up", "login / signup",
                    "login or signup", "login / register", "sign in / register", "login with google",
                    "continue with google", "continue with facebook", "continue with apple",
                    "continue with phone", "choose an account to continue",
                    "please login to continue", "login to continue", "sign in to proceed",
                    "login to proceed", "enter phone number", "enter mobile number"
                ]) or (
                    ("sign in" in all_text_combined or "log in" in all_text_combined or "login" in all_text_combined) and
                    any(k in all_text_combined for k in ["email", "password", "continue with", "google", "facebook"]) and
                    "search" not in all_text_combined
                )
            ):
                missing_fields = inspect_missing_fields()
                has_dedicated_login_wall = any(w in all_text_combined for w in [
                    "sign-in required", "please sign in to continue", "login to proceed", "welcome! please login",
                    "welcome to daraz", "please login", "sign in to your account", "log in to your account",
                    "continue with google",
                ])
                if missing_fields or has_dedicated_login_wall or "continue with google" in all_text_combined:
                    barrier_detected = "SIGN_IN"
                    missing_desc = f": {', '.join(missing_fields)}" if missing_fields else ""
                    barrier_reason = f"User action required: Please sign in or enter credentials{missing_desc} manually on your screen, then tell me to continue."
                    if missing_fields:
                        barrier_speak = f"User action required: Please enter your {', '.join(missing_fields)} manually on your screen, then tell me to continue."
                    else:
                        barrier_speak = "User action required: Please sign in or complete login manually on your phone, then tell me to continue."
                    detected_screen = "sign_in"

            # 6. Check for Payment / Card entry / Checkout Credentials
            elif any(c in all_text_combined for c in [
                "select payment method", "payment method", "card number", "enter card details",
                "card details", "expiry date (mm/yy)", "security code (cvv)", "enter cvv", "cvv",
                "easypaisa pin", "jazzcash pin", "enter credit card", "enter debit card"
            ]):
                missing_fields = inspect_missing_fields()
                barrier_detected = "PAYMENT"
                missing_str = ", ".join(missing_fields) if missing_fields else "Payment Details"
                barrier_reason = f"User action required: Please enter your {missing_str} on your screen, then tell me to continue."
                barrier_speak = f"User action required: Please enter your {missing_str} on your screen, and tell me to continue."
                detected_screen = "payment_entry"

            # 7. Check for Mandatory Clarification Prompts (e.g. Booking.com child age, shoe size)
            elif any(c in all_text_combined for c in [
                "age of child", "child age", "age of child 1", "child 1 age", "select age of child", "age needed"
            ]):
                barrier_detected = "CLARIFICATION"
                missing_fields = ["Age of Child"]
                barrier_reason = "Booking.com requires the age of the child. Please specify the child's age to proceed."
                barrier_speak = "Booking.com requires the age of the child. Please specify the age to continue."
                detected_screen = "booking_guest_selection"

        if detected_screen == "unknown" and len(entities) >= 2:
            detected_screen = "search_results"

        logger.info(
            f"ScreenEntityExtractor: Extracted {len(entities)} entities, "
            f"app='{detected_app}', screen='{detected_screen}', barrier='{barrier_detected}', missing_fields={missing_fields}"
        )

        return ExtractionResult(
            entities=entities,
            current_app=detected_app,
            current_screen=detected_screen,
            search_query=search_query,
            barrier_detected=barrier_detected,
            barrier_reason=barrier_reason,
            barrier_speak=barrier_speak,
            missing_fields=missing_fields,
            ad_detected=ad_detected,
            ad_type=ad_type,
            ad_close_target=ad_close_target,
        )
