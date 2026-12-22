package net.rimeflow.check;

import android.accessibilityservice.AccessibilityService;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.function.Predicate;

final class SettingsCheck {
    private static final String POPUP = "Popup on key press";
    private static final String SWIPE = "Swipe on space key to move cursor";
    private final UiAutomation ui;

    private SettingsCheck(UiAutomation ui) {
        this.ui = ui;
    }

    static void run(UiAutomation ui, String mode) throws Exception {
        SettingsCheck check = new SettingsCheck(ui);
        switch (mode) {
            case "settings-small": check.changeHeight(24, 49, 10, 90); break;
            case "settings-large": check.changeHeight(10, 90, 90, 10); break;
            case "settings-default":
                check.openHeight(90, 10);
                check.click("Default");
                check.summary(24, 49);
                check.home();
                check.openHeight(24, 49);
                check.click("Cancel");
                check.summary(24, 49);
                check.home();
                check.switches();
                check.voiceLog();
                break;
            default: throw new AssertionError(mode);
        }
    }

    static boolean toggleBorder(UiAutomation ui) throws Exception {
        SettingsCheck check = new SettingsCheck(ui);
        String label = "Enable key border";
        // The text enters the viewport before its trailing switch during the tab slide.
        check.text(label);
        ui.waitForIdle(300, 5000);
        AccessibilityNodeInfo toggle = find(check.row(label), AccessibilityNodeInfo::isCheckable);
        if (toggle == null || !toggle.isEnabled()) throw new AssertionError("Missing border switch");
        boolean next = !toggle.isChecked();
        check.click(label);
        check.verifySwitch(label, next);
        return next;
    }

    private void changeHeight(int oldPortrait, int oldLandscape, int portrait, int landscape) throws Exception {
        openHeight(oldPortrait, oldLandscape);
        setProgress("Portrait", portrait);
        setProgress("Landscape", landscape);
        verifyDialog(portrait, landscape);
        click("OK");
        summary(portrait, landscape);
        home();
    }

    private void openHeight(int portrait, int landscape) throws Exception {
        click("Virtual Keyboard");
        summary(portrait, landscape);
        click("Keyboard height");
        verifyDialog(portrait, landscape);
    }

    private void summary(int portrait, int landscape) {
        text(portrait + " % / " + landscape + " %");
    }

    private void verifyDialog(int portrait, int landscape) {
        verifyHeight("Portrait", portrait);
        verifyHeight("Landscape", landscape);
    }

    private void verifyHeight(String orientation, int percent) {
        // The label, the number and the slider reach the accessibility tree one after another.
        long deadline = SystemClock.uptimeMillis() + 5000;
        while (!showsHeight(orientation, percent)) {
            if (SystemClock.uptimeMillis() > deadline) {
                throw new AssertionError(orientation + " expected " + percent + " %, range 10–90 %");
            }
            SystemClock.sleep(80);
        }
    }

    private boolean showsHeight(String orientation, int percent) {
        Rect label = bounds(text(orientation));
        Rect value = bounds(text(percent + " %"));
        AccessibilityNodeInfo.RangeInfo range = slider(orientation).getRangeInfo();
        return value.centerY() >= label.top && value.centerY() < label.bottom && range != null
                && range.getMin() == 0 && range.getMax() == 80 && range.getCurrent() == percent - 10;
    }

    private AccessibilityNodeInfo slider(String orientation) {
        int top = bounds(text(orientation)).bottom;
        int bottom = orientation.equals("Portrait") ? bounds(text("Landscape")).top : Integer.MAX_VALUE;
        return await(orientation + " slider", node -> {
            if (!"android.widget.SeekBar".contentEquals(node.getClassName())) return false;
            int y = bounds(node).centerY();
            return y >= top && y < bottom;
        });
    }

    private void setProgress(String orientation, int percent) throws Exception {
        Bundle args = new Bundle();
        args.putFloat(AccessibilityNodeInfo.ACTION_ARGUMENT_PROGRESS_VALUE, percent - 10);
        if (!slider(orientation).performAction(
                AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS.getId(), args)) {
            throw new AssertionError("Cannot set " + orientation + " to " + percent + " %");
        }
        ui.waitForIdle(250, 5000);
    }

    private void switches() throws Exception {
        click("Advanced");
        verifySwitches(true, true);
        for (boolean enabled : new boolean[]{false, true}) {
            click(POPUP);
            verifySwitches(enabled, !enabled);
            click(SWIPE);
            verifySwitches(enabled, enabled);
            home();
            click("Advanced");
            verifySwitches(enabled, enabled);
        }
        home();
    }

    /** The log opens and names the build. No speech has been used yet, so nothing else is known. */
    private void voiceLog() throws Exception {
        AccessibilityNodeInfo more = await("overflow menu", node -> node.isClickable()
                && node.getContentDescription() != null
                && "More options".contentEquals(node.getContentDescription()));
        if (!more.performAction(AccessibilityNodeInfo.ACTION_CLICK)) throw new AssertionError("Cannot open menu");
        ui.waitForIdle(250, 5000);
        click("About");
        click("Voice diagnostic log");
        await("log header", node -> node.getText() != null
                && node.getText().toString().startsWith("version=")
                && node.getText().toString().contains(" sdk=" + android.os.Build.VERSION.SDK_INT + " "));
        click("Cancel");
        text("Project page"); // the dialog has gone, or it would take the next Back
        home();
    }

    private void verifySwitches(boolean popup, boolean swipe) {
        verifySwitch(POPUP, popup);
        verifySwitch(SWIPE, swipe);
    }

    private void verifySwitch(String label, boolean expected) {
        AccessibilityNodeInfo toggle = find(row(label), AccessibilityNodeInfo::isCheckable);
        if (toggle == null || !toggle.isEnabled() || toggle.isChecked() != expected) {
            throw new AssertionError(label + " expected checked=" + expected);
        }
    }

    private void home() throws Exception {
        if (!ui.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK)) {
            throw new AssertionError("Cannot return to settings");
        }
        ui.waitForIdle(250, 5000);
        text("Virtual Keyboard");
        text("Advanced");
    }

    private void click(String label) throws Exception {
        if (!row(label).performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
            throw new AssertionError("Cannot click " + label);
        }
        ui.waitForIdle(250, 5000);
    }

    private AccessibilityNodeInfo row(String label) {
        AccessibilityNodeInfo node = text(label);
        while (node != null && !node.isClickable()) node = node.getParent();
        if (node == null || !node.isEnabled()) throw new AssertionError("Not clickable: " + label);
        return node;
    }

    private AccessibilityNodeInfo text(String label) {
        return await(label, node -> node.getText() != null && label.equalsIgnoreCase(node.getText().toString()));
    }

    private AccessibilityNodeInfo await(String label, Predicate<AccessibilityNodeInfo> match) {
        long deadline = SystemClock.uptimeMillis() + 5000;
        do {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root != null && "io.github.yongzhaooo.rimeflow".contentEquals(root.getPackageName())) {
                AccessibilityNodeInfo node = find(root, match);
                if (node != null) return node;
            }
            SystemClock.sleep(80);
        } while (SystemClock.uptimeMillis() < deadline);
        throw new AssertionError("Missing setting: " + label);
    }

    private static AccessibilityNodeInfo find(AccessibilityNodeInfo node, Predicate<AccessibilityNodeInfo> match) {
        if (node == null) return null;
        if (node.isVisibleToUser() && match.test(node)) return node;
        for (int i = 0; i < node.getChildCount(); i++) {
            AccessibilityNodeInfo found = find(node.getChild(i), match);
            if (found != null) return found;
        }
        return null;
    }

    private static Rect bounds(AccessibilityNodeInfo node) {
        Rect rect = new Rect();
        node.getBoundsInScreen(rect);
        return rect;
    }
}
