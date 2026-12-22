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
    private int selectionStart, selectionEnd;
    private int measuredHeight;
    private static final String FLOW = "io.github.yongzhaooo.rimeflow";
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
            if (mode.startsWith("privacy-")) {
                result.putString("checks", ClipboardPrivacy.run(getTargetContext(), mode.substring(8)));
                result.putString("result", "FLOW_OK");
                finish(Activity.RESULT_OK, result);
                return;
            }
            if (mode.startsWith("settings-")) {
                voiceSwitch(false);
                SettingsCheck.run(ui, mode);
                if (!mode.equals("settings-default")) goHome();
                result.putString("checks", mode);
                result.putString("result", "FLOW_OK");
                finish(Activity.RESULT_OK, result);
                return;
            }
            if (mode.equals("voice-on") || mode.equals("voice-off")) {
                boolean enable = mode.equals("voice-on");
                voiceSwitch(!enable);
                clickSetting("离线语音");
                voiceSwitch(enable);
                result.putString("result", "FLOW_OK");
                finish(Activity.RESULT_OK, result);
                return;
            }
            if (mode.equals("border-off") || mode.equals("legacy")) disableBorder();
            if (mode.equals("upgraded")) {
                clickSetting("暂不启用");
                voiceSwitch(false);
            }
            editor = (Editor) startActivitySync(new Intent(getTargetContext(), Editor.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            awaitEditorFocus();
            if (mode.equals("legacy") || mode.contains("height-")) {
                key("分词");
                ui.waitForIdle(500, 10000);
                snapshot("keyboard");
                tap("N");
                tap("I");
                tap("你");
                expect(mode + " candidate", "你");
            } else {
                exercise();
            }
            if (measuredHeight > 0) result.putInt("height", measuredHeight);
            result.putString("checks", String.join(", ", passed));
            result.putString("result", "FLOW_OK");
            finish(Activity.RESULT_OK, result);
        } catch (Exception | AssertionError failure) {
            if (editor != null) {
                runOnMainSync(() -> actual = editor.field.getText().toString());
                if (editor.hasWindowFocus()) {
                    Bitmap screen = ui.takeScreenshot();
                    try {
                        saveScreenshot(screen, "keyboard");
                    } catch (IOException e) {
                        result.putString("screenshot", e.toString());
                    } finally {
                        if (screen != null) screen.recycle();
                    }
                }
                result.putString("editor", actual);
            }
            result.putString("failure", failure + "; passed=" + passed);
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    private AccessibilityNodeInfo visible(AccessibilityNodeInfo root, String... labels) {
        for (String label : labels) {
            for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(label)) {
                if (node.isVisibleToUser() && (label.equalsIgnoreCase(String.valueOf(node.getText()))
                        || label.equalsIgnoreCase(String.valueOf(node.getContentDescription())))) return node;
            }
        }
        return null;
    }

    private void dismissTile(AccessibilityNodeInfo root) {
        if (root == null || !"com.android.systemui".equals(String.valueOf(root.getPackageName()))) return;
        if (visible(root, "Add tile", "添加磁贴", "添加图块", "添加快捷设置块", "添加功能块") == null) return;
        AccessibilityNodeInfo decline = visible(root, "Do not add tile", "Don't add tile", "Don’t add tile",
                "不添加磁贴", "不添加图块", "不添加快捷设置块", "不添加功能块",
                "Don't add", "Don’t add", "不添加", "暂不添加", "Cancel", "取消");
        if (decline != null) decline.performAction(AccessibilityNodeInfo.ACTION_CLICK);
    }

    private void awaitEditorFocus() {
        long deadline = SystemClock.uptimeMillis() + 10000;
        do {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root != null && getTargetContext().getPackageName().equals(String.valueOf(root.getPackageName()))) return;
            dismissTile(root);
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError("Editor did not regain focus");
    }

    private AccessibilityNodeInfo setting(String... labels) {
        long deadline = SystemClock.uptimeMillis() + 10000;
        do {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root != null && FLOW.contentEquals(root.getPackageName())) {
                AccessibilityNodeInfo node = visible(root, labels);
                if (node != null) return node;
            } else {
                dismissTile(root);
            }
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError("Missing setting: " + String.join(" / ", labels));
    }

    private void clickSetting(String... labels) {
        AccessibilityNodeInfo node = setting(labels);
        while (node != null && !node.isClickable()) node = node.getParent();
        if (node == null || !node.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
            throw new AssertionError("Cannot click " + labels[0]);
        }
    }

    private AccessibilityNodeInfo checkable(AccessibilityNodeInfo node) {
        if (node == null || node.isCheckable()) return node;
        for (int i = 0; i < node.getChildCount(); i++) {
            AccessibilityNodeInfo child = checkable(node.getChild(i));
            if (child != null) return child;
        }
        return null;
    }

    private void voiceSwitch(boolean enabled) {
        long deadline = SystemClock.uptimeMillis() + 10000;
        do {
            AccessibilityNodeInfo row = setting("离线语音");
            while (row != null && !row.isClickable()) row = row.getParent();
            AccessibilityNodeInfo toggle = checkable(row);
            if (toggle != null && toggle.isVisibleToUser() && toggle.isChecked() == enabled) return;
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError("Expected offline voice enabled=" + enabled);
    }

    private void settingsPage(String[] page, String[][] items, String... forbidden) throws TimeoutException {
        clickSetting(page);
        for (String[] labels : items) setting(labels);
        AccessibilityNodeInfo root = ui.getRootInActiveWindow();
        if (root == null || visible(root, forbidden) != null) throw new AssertionError("Unexpected option in " + page[0]);
        if (!ui.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)) {
            throw new AssertionError("Cannot leave " + page[0]);
        }
        voiceSwitch(false);
    }

    private void disableBorder() throws TimeoutException {
        clickSetting("OK", "确定");
        if (!mode.equals("legacy")) {
            setting("离线语音");
            setting("启用");
            clickSetting("暂不启用");
        }
        clickSetting("I don't need it", "我不需要");
        if (!mode.equals("legacy")) verifySettings();
        clickSetting("Theme", "主题");
        setting("New theme", "新增主题");
        clickSetting("Configure", "配置");
        setting("Enable key border", "启用按键边框");
        if (!mode.equals("legacy") && visible(ui.getRootInActiveWindow(), "Enable stroke for key border", "启用按键边框描边") != null) {
            throw new AssertionError("Unexpected border stroke option");
        }
        clickSetting("Enable key border", "启用按键边框");
        ui.waitForIdle(250, 5000);
        goHome();
    }

    private void verifySettings() throws TimeoutException {
        voiceSwitch(false);
        if (visible(ui.getRootInActiveWindow(), "Global Options", "全局选项", "Plugins", "插件") != null) {
            throw new AssertionError("Unfiltered settings on home screen");
        }
        settingsPage(new String[]{"Virtual Keyboard", "虚拟键盘"}, new String[][]{
                {"Haptic feedback on keypress", "按键时振动"}, {"Keyboard height", "键盘高度"}},
                "Show voice input button", "显示语音输入按钮");
        settingsPage(new String[]{"Advanced", "高级"}, new String[][]{
                {"Popup on key press", "按键时弹出显示字符"},
                {"Swipe on space key to move cursor", "划动空格键以移动光标"}},
                "Ignore system cursor position", "忽略系统光标位置");
        settingsPage(new String[]{"Clipboard", "剪贴板"}, new String[][]{
                {"Clipboard listening", "记录剪贴板历史"}, {"Show clipboard suggestions", "显示剪贴板提示"}},
                "Clipboard history limit", "剪贴板历史记录上限");
        passed.add("offline voice declined and settings filtered");
    }

    private void goHome() {
        if (!ui.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME)) {
            throw new AssertionError("Home action rejected");
        }
        long until = SystemClock.uptimeMillis() + 5000;
        do {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root != null && !FLOW.contentEquals(root.getPackageName())
                    && !"com.android.systemui".contentEquals(root.getPackageName())) return;
            dismissTile(root);
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < until);
        throw new AssertionError("Settings did not release focus");
    }

    private AccessibilityNodeInfo keyboard() {
        for (AccessibilityWindowInfo window : ui.getWindows()) {
            if (window.getType() != AccessibilityWindowInfo.TYPE_INPUT_METHOD) continue;
            AccessibilityNodeInfo root = window.getRoot();
            if (root != null && FLOW.contentEquals(root.getPackageName())) {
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
                        ? root.findAccessibilityNodeInfosByViewId(FLOW + ":id/" + label.substring(1))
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
        tap(key(label));
    }

    private void tap(Rect r) {
        long start = SystemClock.uptimeMillis();
        event(start, MotionEvent.ACTION_DOWN, r.centerX(), r.centerY());
        event(start, MotionEvent.ACTION_UP, r.centerX(), r.centerY());
    }

    private void expect(String step, String text) {
        long deadline = SystemClock.uptimeMillis() + 5000;
        do {
            runOnMainSync(() -> {
                actual = editor.field.getText().toString();
                selectionStart = editor.field.getSelectionStart();
                selectionEnd = editor.field.getSelectionEnd();
            });
            if (text.equals(actual) && selectionStart == text.length() && selectionEnd == text.length()) {
                passed.add(step);
                return;
            }
            SystemClock.sleep(50);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError(step + ": expected <" + text + "> got <" + actual
                + "> selection=" + selectionStart + ".." + selectionEnd);
    }

    private void saveScreenshot(Bitmap screen, String name) throws IOException {
        if (screen == null) throw new IOException("No screenshot");
        try (FileOutputStream file = new FileOutputStream(editor.getExternalFilesDir(null) + "/" + name + ".png")) {
            if (!screen.compress(Bitmap.CompressFormat.PNG, 100, file)) throw new IOException(name);
        }
    }

    private void snapshot(String name) throws IOException {
        Bitmap screen = ui.takeScreenshot();
        try {
            saveScreenshot(screen, name);
            if ((screen.getWidth() > screen.getHeight()) != mode.startsWith("landscape")) {
                throw new AssertionError("Unexpected orientation: " + screen.getWidth() + "x" + screen.getHeight());
            }
            passed.add(screen.getWidth() + "x" + screen.getHeight());
            if (mode.contains("height-")) {
                int percent = Integer.parseInt(mode.substring(mode.lastIndexOf('-') + 1));
                int height = key("#keyboard_view").height();
                float density = editor.getResources().getDisplayMetrics().density;
                float row = (key("A").centerY() - key("Q").centerY()) / density;
                // The raw slider range used to overlap the top legend at 10% and
                // place Q under the first candidate at 90%. Verify the usable layout.
                if (row < 40 || key("Q").top < 80 * density || height >= screen.getHeight() * 0.9f) {
                    throw new AssertionError("Unusable height: " + height + ", row dp=" + row);
                }
                measuredHeight = height;
                passed.add("requested " + percent + "%, measured " + height + "px");
            }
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
            if (screen != null) screen.recycle();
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

    private void letters() throws TimeoutException {
        tap("ABC");
        key("分词");
        ui.waitForIdle(250, 5000);
        key("分词");
    }

    private void openFaces(String neighbor) throws TimeoutException {
        tap("Emoji");
        key(neighbor);
        ui.waitForIdle(250, 5000);
        key(neighbor);
    }

    private Rect bounds(AccessibilityNodeInfo node) {
        Rect rect = new Rect();
        node.getBoundsInScreen(rect);
        return rect;
    }

    private void selectFace(String face, String neighbor, boolean recent) throws TimeoutException {
        // Use the same tab a user taps. Smooth scrolling can consume the next touch even
        // when accessibility already reports the final row coordinates on a tablet.
        if (recent) {
            tap("最近使用");
            ui.waitForIdle(350, 5000);
        }
        Rect row = key(neighbor);
        AccessibilityNodeInfo root = keyboard();
        for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(face)) {
            if (!node.isVisibleToUser() || !face.equals(String.valueOf(node.getText()))) continue;
            Rect box = bounds(node);
            if (box.isEmpty() || box.height() < row.height()) continue;
            // The same face may appear twice. Never let a tap on the ordinary row pass for recent.
            if (recent ? box.bottom <= row.top : box.top <= row.centerY() && row.centerY() < box.bottom) {
                tap(box);
                return;
            }
        }
        throw new AssertionError("Missing " + (recent ? "recent" : "ordinary") + " face row");
    }

    private void noEmoji(String pinyin, String word, int emoji, String prefix) throws TimeoutException {
        for (char c : pinyin.toCharArray()) tap(String.valueOf(c));
        key(word);
        ui.waitForIdle(250, 5000);
        AccessibilityNodeInfo root = keyboard();
        if (root == null || visible(root, word) == null) throw new AssertionError("Missing candidate " + word);
        String forbidden = new String(Character.toChars(emoji));
        for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(forbidden)) {
            if (node.isVisibleToUser()) throw new AssertionError(word + " suggests " + forbidden);
        }
        tap(word);
        expect(pinyin + " without emoji", prefix + word);
    }

    private void exercise() throws IOException, TimeoutException {
        if (mode.equals("portrait")) {
            long deadline = SystemClock.uptimeMillis() + 120000;
            while (SystemClock.uptimeMillis() < deadline) {
                AccessibilityNodeInfo root = keyboard();
                if (root != null) {
                    boolean loading = visible(root, "正在准备中文词库…") != null;
                    if (visible(root, "分词") != null) {
                        if (loading) throw new AssertionError("Keys exposed during dictionary preparation");
                        break;
                    }
                    if (loading && passed.isEmpty()) passed.add("preparing dictionary");
                }
                SystemClock.sleep(100);
            }
        }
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
        if (mode.equals("portrait") || mode.equals("border-off") || mode.equals("disabled")) {
            AccessibilityNodeInfo mic = visible(keyboard(), "Voice input", "语音输入");
            if (mic == null) throw new AssertionError("Missing microphone");
            tap(bounds(mic));
            ui.waitForIdle(250, 5000);
            awaitEditorFocus();
            expect("disabled microphone leaves editor untouched", "");
            Rect space = key("#button_space");
            long down = SystemClock.uptimeMillis();
            event(down, MotionEvent.ACTION_DOWN, space.centerX(), space.centerY());
            SystemClock.sleep(android.view.ViewConfiguration.getLongPressTimeout() + 100L);
            event(down, MotionEvent.ACTION_UP, space.centerX(), space.centerY());
            ui.waitForIdle(250, 5000);
            awaitEditorFocus();
            expect("disabled hold stays in editor", "");
        }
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
        letters();
        tap("符");
        key("ABC");
        tap("@");
        String prefix = mixed + "15@";
        expect("symbol", prefix);
        letters();
        String face = new String(Character.toChars(0x1f600));
        String neighbor = new String(Character.toChars(0x1f603));
        openFaces(neighbor);
        selectFace(face, neighbor, false);
        expect("face", prefix + face);
        tap(":-)");
        tap(":D");
        prefix += face + ":D";
        expect("emoticon", prefix);
        letters();
        openFaces(neighbor);
        selectFace(face, neighbor, true);
        expect("recent", prefix + face);
        letters();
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
        prefix += "你" + alphabet;
        expect("26 keys", prefix);
        tap("英");
        key("分词");
        noEmoji("XIAOKU", "笑哭", 0x1f602, prefix);
        noEmoji("DIANZAN", "点赞", 0x1f44d, prefix + "笑哭");
    }
}
