import pytest
from artemis.memory.entity_extractor import ScreenEntityExtractor
from artemis.interfaces.ws_gateway import generate_contextual_speech


def test_checkout_missing_address_button_detected():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"text": "Checkout", "className": "android.widget.TextView"},
        {"text": "Add delivery address", "className": "android.widget.Button"},
        {"text": "Order Total: Rs. 1,450", "className": "android.widget.TextView"},
        {"text": "Place Order", "className": "android.widget.Button"},
    ]
    res = extractor.extract_from_ui_elements(ui_elements)
    assert res.current_screen == "checkout"
    assert res.barrier_detected == "CHECKOUT_DETAILS"
    assert "Shipping Address" in res.missing_fields
    assert "delivery address" in res.barrier_speak.lower()


def test_checkout_ready_to_place_order_detected_as_payment_gate():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"text": "Checkout", "className": "android.widget.TextView"},
        {"text": "Delivering to: House 12, Street 4, Lahore", "className": "android.widget.TextView"},
        {"text": "Payment: Cash on Delivery", "className": "android.widget.TextView"},
        {"text": "Order Total: Rs. 1,450", "className": "android.widget.TextView"},
        {"text": "Place Order", "className": "android.widget.Button"},
    ]
    res = extractor.extract_from_ui_elements(ui_elements)
    assert res.current_screen == "checkout"
    assert res.barrier_detected == "PAYMENT"
    assert "place order" in res.barrier_speak.lower()


def test_cart_contextual_speech():
    speak, status = generate_contextual_speech(
        goal="buy shampoo",
        entities=["Meclay London Thick & Dense", "Dove Intense Repair"],
        screen_type="cart",
    )
    assert "cart with multiple items" in speak.lower()
    assert "which one do you want" in speak.lower()


def test_checkout_contextual_speech():
    speak, status = generate_contextual_speech(
        goal="I want to buy a Meclay London Shampoo from Daraz",
        screen_type="checkout",
    )
    assert "checkout screen" in speak.lower()
    assert "place order" in speak.lower()
