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

"""Universal Ad, Interstitial & Popup overlay detector and auto-dismiss utility."""

from __future__ import annotations

import re
from typing import Any

from artemis.utils.logger import get_logger

logger = get_logger(__name__)

# [PREVIOUS AD_TEXT_INDICATORS - KEPT AS COMMENTED REFERENCE]:
# AD_TEXT_INDICATORS = [
#     "skip ad",
#     "skip ads",
#     "video will play after ad",
#     "ad starts in",
#     "ad closes in",
#     "reward in",
#     "sponsored",
#     "advertisement",
#     "install now",
#     "download now",
#     "install to play",
#     "play to earn",
#     "ad duration",
#     "ad •",
#     "sponsored •",
# ]

# Distinct ad phrases
AD_TEXT_INDICATORS = [
    "skip ad",
    "skip ads",
    "video will play after ad",
    "ad starts in",
    "ad closes in",
    "reward in",
    "sponsored",
    "advertisement",
    "install now",
    "download now",
    "install to play",
    "play to earn",
    "ad duration",
    "ad •",
    "sponsored •",
    # Web store app install promo overlays (e.g. Daraz, AliExpress, Reddit web banners)
    "open in app",
    "use app",
    "get the app",
    "download our app",
    "view in app",
    "open the app",
    "switch to app",
]

# Known mobile ad SDK packages
AD_SDK_PACKAGES = [
    "com.google.android.gms.ads",
    "unityads",
    "applovin",
    "ironsource",
    "mintegral",
    "vungle",
    "mbridge",
    "adcolony",
    "admob",
    "bytedance.pangle",
]

# [PREVIOUS SKIP_BUTTON_KEYWORDS - KEPT AS COMMENTED REFERENCE]:
# SKIP_BUTTON_KEYWORDS = [
#     "skip ad",
#     "skip ads",
#     "skip video",
#     "skip",
#     "close ad",
#     "close",
#     "dismiss ad",
#     "dismiss",
#     "no thanks",
#     "not now",
#     "maybe later",
#     "remind me later",
#     "later",
#     "✕",
#     "✖",
#     "x",
# ]

# Explicit skip/dismiss button keywords
SKIP_BUTTON_KEYWORDS = [
    "skip ad",
    "skip ads",
    "skip video",
    "skip",
    "close ad",
    "close",
    "dismiss ad",
    "dismiss",
    "no thanks",
    "not now",
    "maybe later",
    "remind me later",
    "later",
    "continue to web",
    "continue in browser",
    "stay on web",
    "stay in browser",
    "continue browsing",
    "✕",
    "✖",
    "x",
]

SKIP_RESOURCE_IDS = [
    "skip_ad",
    "skip_button",
    "skip_btn",
    "btn_skip",
    "close_btn",
    "btn_close",
    "close_button",
    "dismiss_button",
    "btn_dismiss",
    "ad_close",
    "tt_splash_skip_btn",
    "interstitial_close",
    "iv_close",
    "img_close",
    "btn_cancel",
]


def detect_ad_overlay(
    ui_elements: list[dict[str, Any]],
    width: int = 1080,
    height: int = 2400,
) -> dict[str, Any]:
    """Inspects the current UI tree to detect ads, interstitials, and popups.

    Returns a dict with:
        ad_detected (bool): True if an ad or popup overlay is visible.
        ad_type (str | None): 'video_ad', 'interstitial_ad', 'app_open_ad', 'popup_dialog'
        close_target (dict | None): Target element with coordinates [x, y] to dismiss the ad.
        raw_indicators (list[str]): Detected indicator matches.
    """
    if not isinstance(ui_elements, (list, tuple)) or not ui_elements:
        return {
            "ad_detected": False,
            "ad_type": None,
            "close_target": None,
            "raw_indicators": [],
        }

    raw_indicators: list[str] = []
    ad_type: str | None = None
    candidate_close_targets: list[dict[str, Any]] = []

    all_text_combined = " ".join([
        f"{(e.get('text') or '')} {(e.get('content-desc') or '')} {(e.get('resource-id') or '')} {(e.get('package') or '')}"
        for e in ui_elements if isinstance(e, dict)
    ]).lower()

    # 1. Check for ad SDK packages or text indicators
    for pkg in AD_SDK_PACKAGES:
        if pkg in all_text_combined:
            raw_indicators.append(f"package:{pkg}")
            if not ad_type:
                ad_type = "interstitial_ad"

    for ind in AD_TEXT_INDICATORS:
        if ind in all_text_combined:
            raw_indicators.append(f"text:{ind}")
            if "video" in ind or "skip ad" in ind:
                ad_type = "video_ad"
            elif not ad_type:
                ad_type = "interstitial_ad"

    # Also detect general popups (Rate us, Daily Reward, Promotional Offer)
    is_promo_popup = any(k in all_text_combined for k in [
        "rate our app", "rate us", "give us 5 stars", "special offer",
        "update available", "what's new", "daily reward", "welcome offer",
        "subscribe to premium", "remove ads", "upgrade to pro"
    ])
    if is_promo_popup and not ad_type:
        ad_type = "popup_dialog"
        raw_indicators.append("type:promo_popup")

    is_ad_or_popup = bool(raw_indicators)

    # 2. Find the best skip / close button
    for idx, elem in enumerate(ui_elements):
        if not isinstance(elem, dict):
            continue

        raw_text = str(elem.get("text") or "").strip()
        raw_desc = str(elem.get("content-desc") or elem.get("content_description") or "").strip()
        raw_id = str(elem.get("resource-id") or elem.get("resource_id") or "").strip().lower()
        bounds = elem.get("bounds")
        c_name = str(elem.get("className") or elem.get("class") or "").lower()

        label = (raw_text or raw_desc).lower()
        center_x, center_y = None, None

        if isinstance(bounds, (list, tuple)) and len(bounds) >= 4:
            try:
                b = [int(v) for v in bounds[:4]]
                center_x = (b[0] + b[2]) // 2
                center_y = (b[1] + b[3]) // 2
            except (ValueError, TypeError):
                pass

        if center_x is None or center_y is None:
            continue

        # Case A: Exact text/desc skip matches (e.g. "Skip Ad", "Skip", "Close")
        priority = 0
        target_name = raw_text or raw_desc or raw_id

        if any(label == kw for kw in ["skip ad", "skip ads", "skip video"]):
            priority = 100
        elif "skip ad" in label or "skip ads" in label:
            priority = 90
        elif any(k in raw_id for k in ["skip_ad", "skip_button", "tt_splash_skip_btn"]):
            priority = 85
        elif any(label == kw for kw in ["skip", "close ad", "dismiss ad"]):
            priority = 80
        elif any(label == kw for kw in ["close", "dismiss", "no thanks", "not now", "later", "maybe later", "cancel", "✕", "✖", "x"]):
            priority = 70
        elif any(k in raw_id for k in SKIP_RESOURCE_IDS):
            priority = 65
        elif is_ad_or_popup:
            # Case B: Top-corner close button heuristic on an ad overlay
            # If the screen is known to have an ad, top-left or top-right buttons are often ✕
            is_top_corner = center_y < int(height * 0.20) and (
                center_x > int(width * 0.70) or center_x < int(width * 0.30)
            )
            is_clickable = elem.get("clickable") in [True, "true"] or "image" in c_name or "button" in c_name
            if is_top_corner and (is_clickable or len(label) <= 2):
                priority = 50
                if not target_name:
                    target_name = "Close [X]"

        if priority > 0:
            candidate_close_targets.append({
                "x": center_x,
                "y": center_y,
                "label": target_name or "Close",
                "priority": priority,
                "bounds": bounds,
                "element_index": idx,
            })

    # Sort candidates by priority descending
    candidate_close_targets.sort(key=lambda t: t["priority"], reverse=True)
    best_target = candidate_close_targets[0] if candidate_close_targets else None

    # If a high-priority skip button is found, an ad is definitely detected
    if best_target and best_target["priority"] >= 70:
        is_ad_or_popup = True
        if not ad_type:
            ad_type = "video_ad" if "skip" in best_target["label"].lower() else "interstitial_ad"

    return {
        "ad_detected": is_ad_or_popup,
        "ad_type": ad_type,
        "close_target": best_target,
        "raw_indicators": raw_indicators,
    }


async def auto_dismiss_ad_if_present(
    controller: Any,
    ui_elements: list[dict[str, Any]],
    width: int = 1080,
    height: int = 2400,
) -> bool:
    """Detects if an ad overlay is present and immediately taps the dismiss/skip button.

    Returns True if an ad was detected and a dismissal tap was dispatched.
    """
    if not controller:
        return False

    ad_info = detect_ad_overlay(ui_elements, width, height)
    if not ad_info["ad_detected"] or not ad_info["close_target"]:
        return False

    target = ad_info["close_target"]
    target_x, target_y = target["x"], target["y"]
    label = target["label"]
    ad_type = ad_info["ad_type"] or "ad"

    logger.info(
        f"🛡️ Auto-Ad Buster: Detected {ad_type} with dismiss button '{label}' "
        f"at ({target_x}, {target_y}). Dispatched auto-dismiss tap!"
    )

    try:
        if hasattr(controller, "tap_at"):
            await controller.tap_at(target_x, target_y)
        elif hasattr(controller, "tap"):
            await controller.tap(target_x, target_y)
        return True
    except Exception as e:
        logger.warning(f"🛡️ Auto-Ad Buster failed to tap dismiss target: {e}")
        return False
