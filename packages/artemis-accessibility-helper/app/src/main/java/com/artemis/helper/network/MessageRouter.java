package com.artemis.helper.network;

import android.util.Log;

import com.artemis.helper.ArtemisAccessibilityService;
import com.artemis.helper.GestureController;
import com.artemis.helper.HierarchyDumper;

import org.json.JSONObject;

import java.util.Locale;

/**
 * Routes cloud commands to local device handlers.
 *
 * <p>When the cloud sends {@code request_screen} or {@code execute_action},
 * this router dispatches to the existing {@link HierarchyDumper} and
 * {@link GestureController} — the same code that already works without ADB
 * via the AccessibilityService APIs.
 */
public class MessageRouter {

    private static final String TAG = "ArtemisMessageRouter";

    private static volatile MessageRouter instance;

    private ArtemisAccessibilityService a11yService;

    private MessageRouter() {}

    public static MessageRouter getInstance() {
        return instance;
    }

    public static MessageRouter init(ArtemisAccessibilityService service) {
        synchronized (MessageRouter.class) {
            instance = new MessageRouter();
            instance.a11yService = service;
        }
        return instance;
    }

    /**
     * Route an incoming cloud message to the appropriate local handler.
     * Runs on a background thread to avoid blocking the WebSocket read loop.
     */
    public void route(final JSONObject message) {
        new Thread(() -> {
            try {
                routeInternal(message);
            } catch (Exception e) {
                Log.e(TAG, "Error routing message: " + e.getMessage(), e);
            }
        }).start();
    }

    private void routeInternal(JSONObject message) {
        String type = message.optString("type", "");
        String requestId = message.optString("request_id", "");

        CloudWebSocketClient ws = CloudWebSocketClient.getInstance();

        switch (type) {
            case "request_screen":
                handleScreenRequest(requestId, message, ws);
                break;

            case "execute_action":
                handleActionRequest(requestId, message, ws);
                break;

            default:
                Log.w(TAG, "Unknown message type to route: " + type);
                break;
        }
    }

    // ── Screen capture ───────────────────────────────────────────────────

    private void handleScreenRequest(String requestId, JSONObject message,
                                     CloudWebSocketClient ws) {
        try {
            if (a11yService == null) {
                ws.sendScreenResponse(requestId, errorResponse("AccessibilityService not available"));
                return;
            }

            // Use existing HierarchyDumper to capture screen + hierarchy atomically
            HierarchyDumper.DumpOptions options = HierarchyDumper.DumpOptions.forSnapshot();
            JSONObject snapshot = HierarchyDumper.dumpAtomicSnapshot(a11yService, options);

            // The snapshot already has: xml, elements, screenshot (base64), width, height
            // Rename "screenshot" to "screenshot_base64" for the protocol
            if (snapshot.has("screenshot")) {
                snapshot.put("screenshot_base64", snapshot.optString("screenshot", ""));
            }

            ws.sendScreenResponse(requestId, snapshot);
            Log.d(TAG, "Screen response sent for request: " + requestId);

        } catch (Exception e) {
            Log.e(TAG, "Screen capture failed", e);
            try {
                ws.sendScreenResponse(requestId, errorResponse("Screen capture failed: " + e.getMessage()));
            } catch (Exception ignored) {}
        }
    }

    // ── Action execution ─────────────────────────────────────────────────

    private void handleActionRequest(String requestId, JSONObject message,
                                     CloudWebSocketClient ws) {
        String cmd = message.optString("cmd", "");
        JSONObject params = message.optJSONObject("params");
        if (params == null) {
            params = message; // Fallback: params might be flat in the message
        }

        boolean success = false;
        String error = null;

        try {
            if (a11yService == null) {
                ws.sendActionResult(requestId, false, "AccessibilityService not available");
                return;
            }

            switch (cmd.toLowerCase(Locale.ROOT)) {
                case "ping":
                    success = true;
                    break;

                case "tap": {
                    float x = (float) params.optDouble("x", -1.0);
                    float y = (float) params.optDouble("y", -1.0);
                    long timeout = params.optLong("timeout", 1500L);
                    if (x < 0 || y < 0) {
                        error = "Invalid tap coordinates";
                    } else {
                        success = GestureController.tap(a11yService, x, y, timeout);
                    }
                    break;
                }

                case "double_tap": {
                    float x = (float) params.optDouble("x", -1.0);
                    float y = (float) params.optDouble("y", -1.0);
                    long timeout = params.optLong("timeout", 2000L);
                    if (x < 0 || y < 0) {
                        error = "Invalid coordinates";
                    } else {
                        success = GestureController.doubleTap(a11yService, x, y, timeout);
                    }
                    break;
                }

                case "long_press": {
                    float x = (float) params.optDouble("x", -1.0);
                    float y = (float) params.optDouble("y", -1.0);
                    long duration = params.optLong("duration", 1000L);
                    if (x < 0 || y < 0) {
                        error = "Invalid coordinates";
                    } else {
                        success = GestureController.longPress(a11yService, x, y, duration, 2500L);
                    }
                    break;
                }

                case "swipe": {
                    float x1 = (float) params.optDouble("x1", -1.0);
                    float y1 = (float) params.optDouble("y1", -1.0);
                    float x2 = (float) params.optDouble("x2", -1.0);
                    float y2 = (float) params.optDouble("y2", -1.0);
                    long duration = params.optLong("duration", 300L);
                    success = GestureController.swipe(a11yService, x1, y1, x2, y2, duration, 3000L);
                    break;
                }

                case "type": {
                    String text = params.optString("text", "");
                    boolean append = params.optBoolean("append", false);
                    success = GestureController.setText(a11yService, text, append);
                    break;
                }

                case "clear":
                    success = GestureController.clearText(a11yService);
                    break;

                case "clipboard":
                    success = GestureController.setClipboard(
                            a11yService, params.optString("text", ""));
                    break;

                case "global": {
                    String action = params.optString("action", "");
                    success = GestureController.performGlobalAction(a11yService, action);
                    break;
                }

                case "launch_app": {
                    String packageName = params.optString("package", "");
                    if (packageName.isEmpty()) {
                        error = "No package name provided";
                    } else {
                        try {
                            android.content.pm.PackageManager pm = a11yService.getPackageManager();
                            android.content.Intent launchIntent = pm.getLaunchIntentForPackage(packageName);
                            if (launchIntent == null) {
                                launchIntent = pm.getLaunchIntentForPackage(packageName.toLowerCase(Locale.ROOT));
                            }
                            if (launchIntent == null) {
                                launchIntent = new android.content.Intent(android.content.Intent.ACTION_MAIN);
                                launchIntent.addCategory(android.content.Intent.CATEGORY_LAUNCHER);
                                launchIntent.setPackage(packageName);
                            }
                            if (launchIntent != null) {
                                launchIntent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK | android.content.Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                                a11yService.startActivity(launchIntent);
                                success = true;
                            } else {
                                error = "Launch intent not found for: " + packageName;
                            }
                        } catch (Exception e) {
                            error = "Failed to launch: " + e.getMessage();
                        }
                    }
                    break;
                }

                case "stop_app": {
                    // ActivityManager.forceStopPackage requires system permission;
                    // use a global action to go home instead as a graceful fallback
                    String pkg = params.optString("package", "");
                    Log.w(TAG, "stop_app not available without root; going home instead. pkg=" + pkg);
                    success = GestureController.performGlobalAction(a11yService, "home");
                    break;
                }

                case "press_key": {
                    String key = params.optString("key", "");
                    success = GestureController.performGlobalAction(a11yService, key);
                    break;
                }

                default:
                    error = "Unknown command: " + cmd;
                    break;
            }

        } catch (Exception e) {
            error = "Action execution error: " + e.getMessage();
            Log.e(TAG, "Action error", e);
        }

        ws.sendActionResult(requestId, success, error);
        Log.d(TAG, "Action result sent: cmd=" + cmd + " success=" + success
                + " requestId=" + requestId);
    }

    // ── Helpers ──────────────────────────────────────────────────────────

    private JSONObject errorResponse(String message) {
        JSONObject resp = new JSONObject();
        try {
            resp.put("success", false);
            resp.put("error", message);
        } catch (Exception ignored) {}
        return resp;
    }
}
