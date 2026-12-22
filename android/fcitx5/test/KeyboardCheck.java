package net.rimeflow.check;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.WindowInsets;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeoutException;

/** A separate consumer of the installed IME. No test hooks or signing key in the keyboard. */
public final class KeyboardCheck extends Instrumentation {
    public static final class Editor extends Activity {
        EditText field;

        @Override public void onCreate(Bundle state) {
            super.onCreate(state);
            field = new EditText(this);
            field.setInputType(InputType.TYPE_CLASS_TEXT);
            field.setImeOptions(EditorInfo.IME_FLAG_NO_EXTRACT_UI);
            setContentView(field);
            field.requestFocus();
        }

        @Override public void onWindowFocusChanged(boolean focused) {
            super.onWindowFocusChanged(focused);
            if (focused) field.getWindowInsetsController().show(WindowInsets.Type.ime());
        }
    }

    private UiAutomation ui;
    private Editor editor;
    private String actual;
    private String mode;
    private final List<String> passed = new ArrayList<>();

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        mode = args.getString("mode");
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            ui = getUiAutomation();
            AccessibilityServiceInfo info = ui.getServiceInfo();
            info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
                    | AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            ui.setServiceInfo(info);
            if (mode.equals("border-off")) disableBorder();
            editor = (Editor) startActivitySync(new Intent(getTargetContext(), Editor.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            exercise();
            result.putString("checks", String.join(", ", passed));
            result.putString("result", "FLOW_OK");
            finish(Activity.RESULT_OK, result);
        } catch (Exception | AssertionError failure) {
            if (editor != null) {
                runOnMainSync(() -> actual = editor.field.getText().toString());
                result.putString("editor", actual);
            }
            result.putString("failure", failure + "; passed=" + passed);
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    // Drive the actual preference screen on the clean, English-language AVD.
    private void disableBorder() {
        for (String label : new String[]{"OK", "I don't need it", "Theme", "Configure", "Enable key border"}) {
            long deadline = SystemClock.uptimeMillis() + 10000;
            boolean tapped = false;
            while (!tapped && SystemClock.uptimeMillis() < deadline) {
                AccessibilityNodeInfo root = ui.getRootInActiveWindow();
                if (root != null && "io.github.yongzhaooo.rimeflow".equals(String.valueOf(root.getPackageName()))) {
                    for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(label)) {
                        if (!node.isVisibleToUser() || !label.equalsIgnoreCase(String.valueOf(node.getText()))) continue;
                        while (node != null && !node.isClickable()) node = node.getParent();
                        if (node != null && node.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                            tapped = true;
                            break;
                        }
                    }
                }
                if (!tapped) SystemClock.sleep(80);
            }
            if (!tapped) throw new AssertionError("Missing setting: " + label);
        }
        // After the notification prompt is declined, the next resume offers a system tile.
        // Leave Settings so it can't steal focus when the editor closes or the screen rotates.
        ui.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME);
        long until = SystemClock.uptimeMillis() + 5000;
        do {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root != null && String.valueOf(root.getPackageName()).endsWith("launcher")) return;
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < until);
        throw new AssertionError("Home did not take focus after changing the theme");
    }

    private AccessibilityNodeInfo keyboard() {
        for (AccessibilityWindowInfo window : ui.getWindows()) {
            if (window.getType() != AccessibilityWindowInfo.TYPE_INPUT_METHOD) continue;
            AccessibilityNodeInfo root = window.getRoot();
            if (root != null && "io.github.yongzhaooo.rimeflow".contentEquals(root.getPackageName())) {
                return root;
            }
        }
        return null;
    }

    // The IME is a different window from the focused editor. Resolve each target again
    // after a layout change; a display width or a key's position in a row isn't a locator.
    private Rect key(String label) {
        long deadline = SystemClock.uptimeMillis() + 20000;
        do {
            AccessibilityNodeInfo root = keyboard();
            if (root != null) {
                List<AccessibilityNodeInfo> nodes = label.startsWith("#")
                        ? root.findAccessibilityNodeInfosByViewId("io.github.yongzhaooo.rimeflow:id/" + label.substring(1))
                        : root.findAccessibilityNodeInfosByText(label);
                for (AccessibilityNodeInfo node : nodes) {
                    if (!node.isVisibleToUser()) continue;
                    if (!label.startsWith("#") && !label.equals(String.valueOf(node.getText()))
                            && !label.equals(String.valueOf(node.getContentDescription()))) continue;
                    Rect bounds = new Rect();
                    node.getBoundsInScreen(bounds);
                    if (!bounds.isEmpty()) return bounds;
                }
            }
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError("Missing IME key: " + label);
    }

    private void event(long start, int action, int x, int y) {
        MotionEvent e = MotionEvent.obtain(start, SystemClock.uptimeMillis(), action, x, y, 0);
        e.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        boolean sent = ui.injectInputEvent(e, true);
        e.recycle();
        if (!sent) throw new AssertionError("Touch rejected");
    }

    private void tap(String label) {
        Rect r = key(label);
        long start = SystemClock.uptimeMillis();
        event(start, MotionEvent.ACTION_DOWN, r.centerX(), r.centerY());
        event(start, MotionEvent.ACTION_UP, r.centerX(), r.centerY());
    }

    private void expect(String step, String text) {
        long deadline = SystemClock.uptimeMillis() + 5000;
        do {
            runOnMainSync(() -> actual = editor.field.getText().toString());
            if (text.equals(actual)) {
                passed.add(step);
                return;
            }
            SystemClock.sleep(50);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError(step + ": expected <" + text + "> got <" + actual + ">");
    }

    private void snapshot(String name) throws IOException {
        Bitmap screen = ui.takeScreenshot();
        try (FileOutputStream file = new FileOutputStream(editor.getExternalFilesDir(null) + "/" + name + ".png")) {
            if ((screen.getWidth() > screen.getHeight()) != mode.startsWith("landscape")) {
                throw new AssertionError("Unexpected orientation: " + screen.getWidth() + "x" + screen.getHeight());
            }
            passed.add(screen.getWidth() + "x" + screen.getHeight());
            if (!screen.compress(Bitmap.CompressFormat.PNG, 100, file)) throw new IOException(name);
            // Detect the near-invisible white-on-light keys even when accessibility can tap them.
            // Use the glyph's actual bounds, not a reference screen or whole-key screenshot.
            for (String label : new String[]{"分词", "符", "123", "中", "#button_backspace"}) {
                Rect box = key(label);
                box.inset(box.width() / 6, box.height() / 6);
                float min = 1, max = 0;
                for (int y = box.top; y < box.bottom; y++) {
                    for (int x = box.left; x < box.right; x++) {
                        float light = Color.luminance(screen.getPixel(x, y));
                        min = Math.min(min, light);
                        max = Math.max(max, light);
                    }
                }
                float contrast = (max + 0.05f) / (min + 0.05f);
                if (contrast < 3) throw new AssertionError(label + " contrast " + contrast + " < 3:1");
                // Without a cap the label and an ordinary letter share the same background.
                if (label.equals("中")) {
                    float background = backgroundLight(screen, key(label));
                    boolean cap = Math.abs(background - backgroundLight(screen, key("Q"))) > 0.05f;
                    if (cap != mode.equals("portrait")) throw new AssertionError("Unexpected border: " + mode);
                    if (!cap && (background < 0.5f) != mode.endsWith("dark")) {
                        throw new AssertionError("Unexpected theme: " + mode);
                    }
                }
            }
            passed.add("function key contrast and border state");
        } finally {
            screen.recycle();
        }
    }

    // The median ignores the thin strokes of the text on these solid-color themes.
    private float backgroundLight(Bitmap screen, Rect r) {
        float[] values = new float[r.width() * r.height()];
        int i = 0;
        for (int y = r.top; y < r.bottom; y++) {
            for (int x = r.left; x < r.right; x++) values[i++] = Color.luminance(screen.getPixel(x, y));
        }
        java.util.Arrays.sort(values);
        return values[values.length / 2];
    }

    private void selectRecent(String face) throws TimeoutException {
        // Recently used rows precede the face category. Scroll its list to the start,
        // then require the chosen face above the first normal row, not just anywhere.
        String neighbor = new String(Character.toChars(0x1f603));
        key(neighbor);
        AccessibilityNodeInfo list = keyboard().findAccessibilityNodeInfosByText(neighbor).get(0);
        while (list != null && !list.isScrollable()) list = list.getParent();
        if (list == null) throw new AssertionError("No scrollable face list");
        list.performAction(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
        ui.waitForIdle(250, 5000);
        if (key(face).centerY() >= key(neighbor).centerY()) throw new AssertionError("Face missing from recents");
        tap(face);
    }

    private void exercise() throws IOException, TimeoutException {
        key("分词");
        key("#button_space");
        key("#button_return");
        key("#button_backspace");
        key("中");
        key("123");
        key("符");
        // Wait for the newly bound IME's initial window, subtype and layout changes.
        ui.waitForIdle(500, 10000);
        snapshot("keyboard");
        String mixed = "帮我 check 一下";
        for (char c : "BANGWOCHECKYIXIA".toCharArray()) tap(String.valueOf(c));
        key(mixed);
        tap("#button_space");
        expect("mixed commit", mixed);
        tap("中");
        key("英");
        tap("a");
        expect("Latin", mixed + "a");
        tap("#button_backspace");
        expect("delete", mixed);
        tap("英");
        key("分词");
        Rect q = key("Q");
        int distance = Math.max(key("A").centerY() - q.centerY(),
                Math.round(48 * editor.getResources().getDisplayMetrics().density));
        long start = SystemClock.uptimeMillis();
        event(start, MotionEvent.ACTION_DOWN, q.centerX(), q.centerY());
        event(start, MotionEvent.ACTION_MOVE, q.centerX(), q.centerY() - distance);
        event(start, MotionEvent.ACTION_UP, q.centerX(), q.centerY() - distance);
        expect("swipe Q", mixed + "1");
        tap("123");
        key("ABC");
        tap("5");
        expect("number pad", mixed + "15");
        tap("ABC");
        tap("符");
        key("ABC");
        tap("@");
        String prefix = mixed + "15@";
        expect("symbol", prefix);
        tap("ABC");
        tap("Emoji");
        String face = new String(Character.toChars(0x1f600));
        tap(face);
        expect("face", prefix + face);
        tap(":-)");
        tap(":D");
        prefix += face + ":D";
        expect("emoticon", prefix);
        tap("ABC");
        tap("Emoji");
        selectRecent(face);
        expect("recent", prefix + face);
        tap("ABC");
        key("分词");
        tap("#button_backspace");
        expect("back to typing", prefix);
        tap("N");
        tap("I");
        tap("你");
        expect("candidate tap", prefix + "你");
        tap("中");
        key("英");
        String alphabet = "abcdefghijklmnopqrstuvwxyz";
        for (char c : alphabet.toCharArray()) tap(String.valueOf(c));
        expect("26 keys", prefix + "你" + alphabet);
        tap("英");
        key("分词");
    }
}
