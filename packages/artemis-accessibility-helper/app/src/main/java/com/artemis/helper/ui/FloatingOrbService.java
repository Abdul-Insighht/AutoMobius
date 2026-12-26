package com.artemis.helper.ui;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.PixelFormat;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;

import com.artemis.helper.network.CloudWebSocketClient;
import com.artemis.helper.voice.SpeechRecognizerHelper;
import com.artemis.helper.voice.TtsHelper;

/**
 * Floating Orb overlay service that sits on top of all apps.
 *
 * <p>The Orb serves as the primary user interaction point:
 * <ul>
 *   <li><b>Single tap</b> → Starts voice recognition</li>
 *   <li><b>Double tap</b> → Immediately stops/cancels current task</li>
 *   <li><b>Drag</b> → Move the orb around the screen</li>
 * </ul>
 *
 * <p>States represented by color:
 * <ul>
 *   <li>🟢 IDLE — Connected, waiting for command</li>
 *   <li>🔵 LISTENING — Mic active, recording voice</li>
 *   <li>🟡 THINKING — Cloud is processing the command</li>
 *   <li>🟣 ACTING — Phone is executing actions</li>
 *   <li>🔴 DISCONNECTED — No WebSocket connection</li>
 * </ul>
 */
public class FloatingOrbService extends Service {

    private static final String TAG = "ArtemisFloatingOrb";
    private static final String CHANNEL_ID = "artemis_orb_channel";
    private static final int NOTIFICATION_ID = 18889;
    private static final int DOUBLE_TAP_TIMEOUT_MS = 300;

    private static volatile FloatingOrbService instance;

    private WindowManager windowManager;
    private OrbView orbView;
    private WindowManager.LayoutParams layoutParams;

    // Drag tracking
    private int initialX, initialY;
    private float initialTouchX, initialTouchY;
    private boolean isDragging = false;

    // Tap tracking & Debounce
    private final Handler tapHandler = new Handler(Looper.getMainLooper());
    private int tapCount = 0;
    private long lastStopTimestamp = 0;
    private final Runnable singleTapRunnable = () -> {
        tapCount = 0;
        onSingleTap();
    };

    public static FloatingOrbService getInstance() {
        return instance;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        Log.i(TAG, "FloatingOrbService created");

        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);

        // Create the overlay params
        int size = dpToPx(56);
        layoutParams = new WindowManager.LayoutParams(
                size, size,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT
        );
        layoutParams.gravity = Gravity.TOP | Gravity.START;
        layoutParams.x = dpToPx(16);
        layoutParams.y = dpToPx(200);

        // Create the orb view
        orbView = new OrbView(this);
        orbView.setOnTouchListener(this::onOrbTouch);

        // Start foreground notification
        startForegroundNotification();

        // Add to window
        windowManager.addView(orbView, layoutParams);

        // Set initial state based on actual connection status
        if (CloudWebSocketClient.getInstance().isConnected()) {
            updateState(OrbView.OrbState.IDLE);
        } else {
            updateState(OrbView.OrbState.DISCONNECTED);
        }

        // Attach direct ConnectionListener to receive status and speak requests even when SetupActivity is closed
        CloudWebSocketClient.getInstance().addConnectionListener(orbListener);
    }

    private final CloudWebSocketClient.ConnectionListener orbListener = new CloudWebSocketClient.ConnectionListener() {
        @Override
        public void onConnected(String sessionId) {
            updateState(OrbView.OrbState.IDLE);
        }

        @Override
        public void onDisconnected() {
            updateState(OrbView.OrbState.DISCONNECTED);
        }

        @Override
        public void onError(String error) {
            // Disconnected or error
        }

        @Override
        public void onStatusUpdate(String status, String message) {
            updateStatus(status);
        }

        @Override
        public void onSpeakRequest(String text) {
            TtsHelper.getInstance().speak(text);
        }
    };

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        CloudWebSocketClient.getInstance().removeConnectionListener(orbListener);
        tapHandler.removeCallbacksAndMessages(null);
        if (orbView != null && windowManager != null) {
            try {
                windowManager.removeView(orbView);
            } catch (Exception ignored) {}
        }
        if (instance == this) {
            instance = null;
        }
        Log.i(TAG, "FloatingOrbService destroyed");
    }

    // ── Touch handling (drag + tap) ──────────────────────────────────────

    private boolean onOrbTouch(View v, MotionEvent event) {
        switch (event.getAction()) {
            case MotionEvent.ACTION_DOWN:
                initialX = layoutParams.x;
                initialY = layoutParams.y;
                initialTouchX = event.getRawX();
                initialTouchY = event.getRawY();
                isDragging = false;
                return true;

            case MotionEvent.ACTION_MOVE:
                int dx = (int) (event.getRawX() - initialTouchX);
                int dy = (int) (event.getRawY() - initialTouchY);
                if (Math.abs(dx) > 10 || Math.abs(dy) > 10) {
                    isDragging = true;
                    tapHandler.removeCallbacks(singleTapRunnable);
                    tapCount = 0;
                }
                if (isDragging) {
                    layoutParams.x = initialX + dx;
                    layoutParams.y = initialY + dy;
                    windowManager.updateViewLayout(orbView, layoutParams);
                }
                return true;

            case MotionEvent.ACTION_UP:
                if (!isDragging) {
                    OrbView.OrbState currentState = orbView != null ? orbView.getState() : OrbView.OrbState.IDLE;

                    // Ignore accidental double/triple tap bounce within 500ms of a stop
                    if (System.currentTimeMillis() - lastStopTimestamp < 500) {
                        return true;
                    }

                    tapCount++;
                    if (tapCount == 1) {
                        if (currentState == OrbView.OrbState.THINKING
                                || currentState == OrbView.OrbState.ACTING) {
                            // Single tap while running does NOT stop the task!
                            // Prevents accidental touches and automated gestures from aborting tasks.
                            Log.d(TAG, "Single tap while thinking/acting - double tap required to stop task");
                        } else {
                            tapHandler.postDelayed(singleTapRunnable, DOUBLE_TAP_TIMEOUT_MS);
                        }
                    } else if (tapCount >= 2) {
                        tapHandler.removeCallbacks(singleTapRunnable);
                        tapCount = 0;
                        lastStopTimestamp = System.currentTimeMillis();
                        onDoubleTap();
                    }
                } else {
                    tapCount = 0;
                }
                return true;

            case MotionEvent.ACTION_CANCEL:
                tapCount = 0;
                tapHandler.removeCallbacks(singleTapRunnable);
                return true;
        }
        return false;
    }

    /**
     * Temporarily set or clear WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE.
     * When passThrough is true, touch events pass directly through to the underlying application,
     * ensuring automated AccessibilityService gesture clicks are never intercepted by the Orb.
     */
    public void setTouchPassThrough(boolean passThrough) {
        if (windowManager != null && orbView != null && layoutParams != null) {
            orbView.post(() -> {
                if (passThrough) {
                    layoutParams.flags |= WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
                } else {
                    layoutParams.flags &= ~WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
                }
                try {
                    windowManager.updateViewLayout(orbView, layoutParams);
                } catch (Exception ignored) {}
            });
        }
    }

    // ── Tap actions ──────────────────────────────────────────────────────

    private void onSingleTap() {
        Log.i(TAG, "Orb single tapped -> starting voice recognition");
        CloudWebSocketClient ws = CloudWebSocketClient.getInstance();
        if (!ws.isConnected()) {
            updateState(OrbView.OrbState.DISCONNECTED);
            TtsHelper.getInstance().speak("Not connected to server");
            return;
        }

        // Cancel any previous running task on the backend immediately
        ws.sendStop();

        updateState(OrbView.OrbState.LISTENING);

        SpeechRecognizerHelper.getInstance().startListening(new SpeechRecognizerHelper.SpeechCallback() {
            @Override
            public void onResult(String text) {
                Log.i(TAG, "Voice recognized: " + text);
                updateState(OrbView.OrbState.THINKING);
                ws.sendUserPrompt(text);
            }

            @Override
            public void onError(String error) {
                Log.w(TAG, "Voice recognition error: " + error);
                updateState(OrbView.OrbState.IDLE);
                TtsHelper.getInstance().speak("Could not hear you. Please try again.");
            }
        });
    }

    private void onDoubleTap() {
        Log.i(TAG, "Orb tapped to stop -> stopping current task and backend");

        // 1. Stop speech recognizer if it was listening
        SpeechRecognizerHelper.getInstance().stopListening();

        // 2. Send stop command to backend
        CloudWebSocketClient ws = CloudWebSocketClient.getInstance();
        if (ws.isConnected()) {
            ws.sendStop();
        }

        // 3. Reset orb state to IDLE immediately
        updateState(OrbView.OrbState.IDLE);

        // 4. Voice feedback to inform user that task has been stopped
        TtsHelper.getInstance().speak("Task stopped");
    }

    // ── State management ─────────────────────────────────────────────────

    public void updateState(OrbView.OrbState state) {
        if (orbView != null) {
            orbView.post(() -> orbView.setState(state));
        }
    }

    public void updateStatus(String status) {
        // Discard stale server status updates if user recently requested a stop (within 1.2s)
        if (System.currentTimeMillis() - lastStopTimestamp < 1200) {
            Log.d(TAG, "Ignoring stale status update: " + status);
            return;
        }

        // Protect user's voice listening state from stale server updates
        if (orbView != null && orbView.getState() == OrbView.OrbState.LISTENING) {
            return;
        }
        switch (status) {
            case "thinking":
                updateState(OrbView.OrbState.THINKING);
                break;
            case "acting":
                updateState(OrbView.OrbState.ACTING);
                break;
            case "user_action_required":
                updateState(OrbView.OrbState.USER_ACTION);
                break;
            case "idle":
            case "complete":
            case "error":
            case "blocked":
                updateState(OrbView.OrbState.IDLE);
                break;
            default:
                break;
        }
    }

    // ── Foreground notification ──────────────────────────────────────────

    @SuppressWarnings("deprecation")
    private void startForegroundNotification() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID,
                    "Artemis AI Assistant",
                    NotificationManager.IMPORTANCE_MIN
            );
            channel.setDescription("Artemis floating assistant overlay");
            channel.setShowBadge(false);
            nm.createNotificationChannel(channel);
        }

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(this, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(this);
        }

        builder.setContentTitle("Artemis AI Assistant")
                .setContentText("Tap the floating orb to give a command")
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setOngoing(true);

        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            builder.setPriority(Notification.PRIORITY_MIN);
        }

        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION_ID, builder.build(),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, builder.build(), 0);
        } else {
            startForeground(NOTIFICATION_ID, builder.build());
        }
    }

    // ── Utility ──────────────────────────────────────────────────────────

    private int dpToPx(int dp) {
        DisplayMetrics dm = getResources().getDisplayMetrics();
        return Math.round(dp * dm.density);
    }
}
