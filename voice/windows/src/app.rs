//! Windows integration: key hook, focus tracking, core process, candidate window, tray icon.
//! Everything runs on the UI thread except the reader of the core's output.
//!
//! During speech one preview line follows the caret. On confirmation, Weasel shows the menu
//! through `lua/mixed_voice.lua` if available. Other layouts use our own candidate window.
use crate::config::{self, Config};
use crate::rime::{self, Op};
use crate::session::{Action, Key, Session, State, View};
use std::cell::RefCell;
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Write};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use std::time::{Duration, Instant};
use windows::core::{w, Interface, BOOL, HSTRING, PCWSTR};
use windows::Win32::Foundation::*;
use windows::Win32::Graphics::Dwm::*;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::Com::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::Accessibility::*;
use windows::Win32::UI::HiDpi::*;
use windows::Win32::UI::Input::KeyboardAndMouse::*;
use windows::Win32::UI::Shell::*;
use windows::Win32::UI::WindowsAndMessaging::*;

const WM_LISTEN: u32 = WM_APP + 1;
const WM_CORE_LINE: u32 = WM_APP + 2;
const WM_CORE_EXIT: u32 = WM_APP + 3;
const WM_COMMIT: u32 = WM_APP + 4;
const WM_TRAY: u32 = WM_APP + 5;
/// Press F24 in the focused window, so Rime reads the view file.
const WM_REFRESH: u32 = WM_APP + 6;
const TIMER_ACK: usize = 1;
/// How long Rime may take to show the first view before this program draws its own window.
const ACK_LIMIT: Duration = Duration::from_millis(300);
const ACK_POLL_MS: u32 = 30;
const MENU_SETTINGS: usize = 1;
const MENU_EXIT: usize = 2;
const MENU_ENABLED: usize = 3;
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
/// Marks the text this program types, so its own input passes the key hook untouched.
const OWN_INPUT: usize = 0x5246_5643; // "RFVC"

static TASKBAR_CREATED: AtomicU32 = AtomicU32::new(0);

thread_local! {
    static APP: RefCell<Option<App>> = const { RefCell::new(None) };
    // Releases must stay paired even when Windows reenters during a tray command.
    static SWALLOWED: RefCell<Vec<u16>> = const { RefCell::new(Vec::new()) };
}

/// Runs `f` on the app unless it is already in use further up the stack, for example while a
/// modal menu pumps messages. A key that arrives then simply reaches the application.
fn with_app<R>(f: impl FnOnce(&mut App) -> R) -> Option<R> {
    APP.with(|cell| {
        cell.try_borrow_mut()
            .ok()
            .and_then(|mut app| app.as_mut().map(f))
    })
}

struct Core {
    child: Child,
    stdin: ChildStdin,
    generation: usize,
}

/// The window and control a session belongs to.
struct Target {
    foreground: HWND,
    focus: HWND,
    /// The exact accessible object, when the last focus event was for this control.
    object: Option<(HWND, i32, i32)>,
    /// Where the candidate window goes, in screen pixels.
    anchor: RECT,
    caret: bool,
}

/// Who draws the current session.
#[derive(Clone, Copy)]
enum Presenter {
    /// Shown through Rime in `window`; the frontend's own window takes over unless Rime
    /// acknowledges the first view in time.
    Probe {
        window: HWND,
        since: Option<Instant>,
    },
    Rime {
        window: HWND,
    },
    Panel,
}

struct Item {
    rect: RECT,
    /// Room between the highlight and the text.
    inset: i32,
    text: Vec<u16>,
    highlight: bool,
    muted: bool,
    wrap: bool,
    alert: bool,
}

struct App {
    config: Config,
    session: Session,
    core: Option<Core>,
    generation: usize,
    /// `Listen` was posted and not yet handled. Lines for the session wait until it is.
    listening: bool,
    deferred: Vec<(&'static str, u64, String)>,
    target: Option<Target>,
    last_focus: (HWND, i32, i32),
    /// Session id and text.
    commits: VecDeque<(u64, String)>,
    presenter: Presenter,
    /// Where the view for Rime goes; `None` when %LOCALAPPDATA% is unknown.
    rime_dir: Option<PathBuf>,
    /// The new session replaces one that may still show in Weasel's window.
    replacing: bool,
    /// Rime shows this session's candidates.
    rime_shown: bool,
    /// The newest view for Rime and its window, written and announced with F24 from the
    /// message loop rather than the key hook.
    pending: Option<(HWND, String)>,
    /// Windows whose Rime may still show a session that ended while they were in the background.
    stale: Vec<HWND>,
    window: HWND,
    popup: HWND,
    /// Windows 11 rounds the popup's corners and draws its border.
    rounded: bool,
    uia: Option<IUIAutomation>,
    items: Vec<Item>,
    font: Option<(u32, HFONT)>,
}

impl App {
    fn key(&mut self, vk: u16, down: bool) -> bool {
        if !self.config.enabled {
            return false;
        }
        let mut key = classify(vk, self.config.trigger);
        // Fcitx checks plain keys. A shortcut such as Ctrl+1 or Shift+Enter belongs to
        // the application, not to the candidate list. Leave the trigger itself alone.
        if down
            && self.session.state() != State::Idle
            && !matches!(key, Key::Trigger | Key::Modifier | Key::Other)
            && [VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN]
                .iter()
                .any(|k| unsafe { GetAsyncKeyState(i32::from(k.0)) } < 0)
        {
            key = Key::Other;
        }
        // Weasel may still show the last session, or the commit that ends it may be on its way.
        let busy =
            self.session.state() != State::Idle || self.rime_shown || !self.commits.is_empty();
        let (kept, actions) = self.session.key(key, down);
        if actions.contains(&Action::Listen) {
            self.replacing = busy;
        }
        self.apply(actions);
        kept
    }

    fn toggle(&mut self) {
        self.config.enabled = !self.config.enabled;
        if self.config.enabled {
            self.start_core();
        } else {
            self.commits.clear();
            self.target = None;
            self.listening = false;
            self.deferred.clear();
            self.session.clear();
            self.draw(); // clear either presenter, including a pending Weasel commit
            self.presenter = Presenter::Panel;
            unsafe {
                let _ = KillTimer(Some(self.window), TIMER_ACK);
            }
            self.stop_core();
        }
        tray_icon(self.window, &self.config, false);
        if config::save_enabled(&settings_path(), self.config.enabled).is_err() {
            notify(
                self.window,
                "开关已生效，但未能保存到 voice.ini。重启后将使用原设置。",
            );
        }
    }

    fn apply(&mut self, actions: Vec<Action>) {
        for action in actions {
            match action {
                Action::Listen => {
                    // The last session's text goes in before this session takes over the
                    // window and the presenter it would go through.
                    while !self.commits.is_empty() {
                        self.settle(true);
                        self.commit();
                    }
                    unsafe {
                        let _ = KillTimer(Some(self.window), TIMER_ACK);
                    }
                    self.listening = true;
                    self.deferred.clear();
                    self.target = capture_target(self.last_focus);
                    self.presenter = match (&self.target, &self.rime_dir) {
                        (Some(target), Some(_)) => Presenter::Probe {
                            window: target.foreground,
                            since: None,
                        },
                        _ => Presenter::Panel,
                    };
                    post(self.window, WM_LISTEN, 0, 0);
                }
                Action::Send(verb, id, text) if self.listening => {
                    self.deferred.push((verb, id, text))
                }
                Action::Send(verb, id, text) => self.send(verb, id, &text),
                Action::Commit(text) => {
                    self.commits.push_back((self.session.id, text));
                    post(self.window, WM_COMMIT, 0, 0);
                }
                Action::SaveError => {
                    notify(self.window, "录音或识别结果保存失败，请检查保存目录。")
                }
                Action::Draw => self.draw(),
            }
        }
    }

    fn listen(&mut self) {
        if !std::mem::take(&mut self.listening) {
            return;
        }
        let deferred = std::mem::take(&mut self.deferred);
        if !matches!(self.session.state(), State::Recording | State::Recognizing) {
            return; // cancelled before it began: the core never heard of it
        }
        // Weasel's window may still show the session this one replaces.
        let composing = !self.replacing && weasel_composing();
        if self.target.is_none() || composing || self.focused_is_password() {
            self.session.clear();
            self.target = None;
            return self.draw();
        }
        if !self.start_core() {
            let actions = self
                .session
                .fail("语音核心无法启动，请检查 voice.ini 里的 Core 和 Model".into());
            return self.apply(actions);
        }
        self.send("start", self.session.id, "");
        for (verb, id, text) in deferred {
            self.send(verb, id, &text);
        }
    }

    fn focus_event(&mut self, event: u32, hwnd: HWND, object: i32, child: i32) {
        if event == EVENT_OBJECT_FOCUS {
            self.last_focus = (hwnd, object, child);
        }
        if event == EVENT_SYSTEM_FOREGROUND {
            if let Some(at) = self.stale.iter().position(|w| *w == hwnd) {
                self.stale.swap_remove(at);
                self.queue_rime(hwnd, rime::format(self.session.id, Op::Clear, None, ""));
            }
        }
        let Some(target) = &self.target else { return };
        if self.session.state() == State::Idle {
            return;
        }
        let moved = if event == EVENT_SYSTEM_FOREGROUND {
            hwnd != target.foreground
        } else if unsafe { GetAncestor(hwnd, GA_ROOT) } != target.foreground {
            // Chromium raises focus events in windows that are not in front; only the
            // foreground event moves the keyboard to another window.
            false
        } else {
            match target.object {
                Some(exact) => (hwnd, object, child) != exact,
                None => hwnd != target.focus,
            }
        };
        if moved {
            let mut actions = Vec::new();
            self.session.cancel(&mut actions);
            self.target = None;
            self.apply(actions);
        }
    }

    fn commit(&mut self) {
        // Rime may not have answered yet; the probe timer commits once it decides.
        if self.commits.is_empty() || !self.settle(false) {
            return;
        }
        let Some((id, text)) = self.commits.pop_front() else {
            return;
        };
        let Some(target) = self.target.take() else {
            return;
        };
        // The confirming key was kept from the application, so the focus can only have moved
        // since if a window closed or took the front on its own.
        if unsafe { GetForegroundWindow() } != target.foreground {
            if std::mem::take(&mut self.rime_shown) && !self.stale.contains(&target.foreground) {
                self.stale.push(target.foreground);
            }
            return;
        }
        if let Presenter::Rime { window } = self.presenter {
            // Through Rime, so the text replaces the composition Weasel shows.
            self.rime_shown = false;
            self.queue_rime(window, rime::format(id, Op::Commit, None, &text));
            return self.refresh(); // before a new session's view could replace it
        }
        let inputs: Vec<INPUT> = text
            .encode_utf16()
            .flat_map(|unit| {
                [KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP].map(|flags| INPUT {
                    r#type: INPUT_KEYBOARD,
                    Anonymous: INPUT_0 {
                        ki: KEYBDINPUT {
                            wVk: VIRTUAL_KEY(0),
                            wScan: unit,
                            dwFlags: flags,
                            time: 0,
                            dwExtraInfo: OWN_INPUT,
                        },
                    },
                })
            })
            .collect();
        unsafe { SendInput(&inputs, size_of::<INPUT>() as i32) };
    }

    fn focused_is_password(&mut self) -> bool {
        if self.uia.is_none() {
            let uia: Option<IUIAutomation> =
                unsafe { CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER) }.ok();
            // A hung application must not hold the key hook for long.
            if let Some(two) = uia.as_ref().and_then(|u| u.cast::<IUIAutomation2>().ok()) {
                let _ = unsafe { two.SetConnectionTimeout(500) };
            }
            self.uia = uia;
        }
        let Some(uia) = &self.uia else { return false };
        unsafe { uia.GetFocusedElement() }
            .and_then(|element| unsafe { element.CurrentIsPassword() })
            .is_ok_and(|password| password.as_bool())
    }

    fn start_core(&mut self) -> bool {
        if let Some(core) = &mut self.core {
            if matches!(core.child.try_wait(), Ok(None)) {
                return true;
            }
            self.core = None;
        }
        let mut command = Command::new(&self.config.core);
        command
            .arg("--model")
            .arg(&self.config.model)
            .arg("--rime")
            .arg(&self.config.rime)
            // Libraries write what they please there; nothing about speech may end up in a log.
            .stderr(Stdio::null())
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .creation_flags(CREATE_NO_WINDOW);
        if let Some(keep) = &self.config.recordings {
            command.arg("--keep").arg(keep);
        }
        let Ok(mut child) = command.spawn() else {
            return false;
        };
        let (Some(stdin), Some(stdout)) = (child.stdin.take(), child.stdout.take()) else {
            let _ = child.kill();
            return false;
        };
        self.generation += 1;
        let generation = self.generation;
        let window = self.window.0 as isize;
        std::thread::spawn(move || {
            let window = HWND(window as _);
            for line in BufReader::new(stdout).lines() {
                let Ok(line) = line else { break };
                let boxed = Box::into_raw(Box::new(line));
                if unsafe {
                    PostMessageW(
                        Some(window),
                        WM_CORE_LINE,
                        WPARAM(generation),
                        LPARAM(boxed as isize),
                    )
                }
                .is_err()
                {
                    drop(unsafe { Box::from_raw(boxed) });
                    return;
                }
            }
            post(window, WM_CORE_EXIT, generation, 0);
        });
        self.core = Some(Core {
            child,
            stdin,
            generation,
        });
        true
    }

    fn send(&mut self, verb: &str, id: u64, text: &str) {
        let Some(core) = &mut self.core else { return };
        let line = if text.is_empty() {
            format!("{verb}\t{id}\n")
        } else {
            format!("{verb}\t{id}\t{}\n", text.replace(['\t', '\n', '\r'], " "))
        };
        // A dead core is noticed and reported through its closed output.
        let _ = core
            .stdin
            .write_all(line.as_bytes())
            .and_then(|()| core.stdin.flush());
    }

    fn core_line(&mut self, generation: usize, line: &str) {
        if self
            .core
            .as_ref()
            .is_some_and(|c| c.generation == generation)
        {
            let actions = self.session.message(line);
            self.apply(actions);
        }
    }

    fn core_exit(&mut self, generation: usize) {
        if !self
            .core
            .as_ref()
            .is_some_and(|c| c.generation == generation)
        {
            return;
        }
        if let Some(mut core) = self.core.take() {
            let _ = core.child.kill();
            let _ = core.child.wait();
        }
        let actions = self.session.core_exited();
        self.apply(actions);
    }

    fn stop_core(&mut self) {
        if let Some(mut core) = self.core.take() {
            drop(core.stdin); // closing stdin ends the core
            let _ = core.child.kill();
            let _ = core.child.wait();
        }
    }

    // ---- Weasel's candidate window ----

    /// A partial replaces the listening prompt. It is never a selectable candidate or
    /// inline composition. Only the final sentence starts a Weasel probe.
    fn draw(&mut self) {
        let view = self.session.view();
        let window = match self.presenter {
            Presenter::Panel => return self.draw_panel(view),
            Presenter::Probe { window, .. } | Presenter::Rime { window } => window,
        };
        match &view {
            Some(view) if !view.candidates.is_empty() => {
                self.rime_shown = true;
                self.queue_rime(
                    window,
                    rime::format(self.session.id, Op::Show, Some(view), ""),
                );
                if let Presenter::Probe {
                    since: since @ None,
                    ..
                } = &mut self.presenter
                {
                    *since = Some(Instant::now());
                    unsafe { SetTimer(Some(self.window), TIMER_ACK, ACK_POLL_MS, None) };
                }
            }
            // Over. A pending commit ends what Rime shows.
            None if self.rime_shown && self.commits.is_empty() => {
                self.rime_shown = false;
                self.queue_rime(window, rime::format(self.session.id, Op::Clear, None, ""));
            }
            Some(_) | None => {}
        }
        // Keep the last preview until either presenter takes over, without flashing an
        // empty panel between partial and final. A cancellation always hides it now.
        if !self.rime_shown || view.is_none() {
            self.draw_panel(view);
        }
    }

    /// Queues the newest view for Rime in `window`; the message loop writes it.
    fn queue_rime(&mut self, window: HWND, contents: String) {
        if self.rime_dir.is_some() {
            self.pending = Some((window, contents));
            post(self.window, WM_REFRESH, 0, 0);
        }
    }

    /// Writes the queued view and presses F24, unless its window lost the focus: the key would
    /// land somewhere else, and Rime there has nothing of this session. Rime in that window
    /// then gets a clear when it comes back to the front.
    fn refresh(&mut self) {
        let (Some((window, contents)), Some(dir)) = (self.pending.take(), &self.rime_dir) else {
            return;
        };
        if unsafe { GetForegroundWindow() } != window {
            if !self.stale.contains(&window) {
                self.stale.push(window);
            }
            return;
        }
        if rime::write(dir, &contents).is_err() {
            notify(
                self.window,
                "无法更新小狼毫候选，请检查本地目录的写入权限。",
            );
            return;
        }
        let inputs = [KEYBD_EVENT_FLAGS(0), KEYEVENTF_KEYUP].map(|flags| INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: VK_F24,
                    wScan: 0,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: OWN_INPUT,
                },
            },
        });
        unsafe { SendInput(&inputs, size_of::<INPUT>() as i32) };
    }

    /// Decides a pending probe once Rime acknowledged the view, took too long, or `force`.
    /// Returns whether the presenter is decided.
    fn settle(&mut self, force: bool) -> bool {
        let Presenter::Probe { window, since } = self.presenter else {
            return true;
        };
        // A waiting commit belongs to the session the probe was for.
        let id = self.commits.front().map_or(self.session.id, |c| c.0);
        let acknowledged = self
            .rime_dir
            .as_deref()
            .is_some_and(|dir| rime::acknowledged(dir, id));
        if acknowledged {
            self.presenter = Presenter::Rime { window };
            self.draw_panel(None);
        } else if !force && since.is_some_and(|since| since.elapsed() < ACK_LIMIT) {
            return false;
        } else {
            // Weasel is not the input method there. Take back anything it shows late.
            self.queue_rime(window, rime::format(self.session.id, Op::Clear, None, ""));
            self.rime_shown = false;
            self.presenter = Presenter::Panel;
            self.draw_panel(self.session.view());
        }
        unsafe {
            let _ = KillTimer(Some(self.window), TIMER_ACK);
        }
        true
    }

    // ---- own candidate window ----

    fn draw_panel(&mut self, view: Option<View>) {
        let (Some(view), Some((anchor, caret))) =
            (view, self.target.as_ref().map(|t| (t.anchor, t.caret)))
        else {
            self.items.clear();
            unsafe {
                let _ = ShowWindow(self.popup, SW_HIDE);
            }
            return;
        };
        let monitor = unsafe { MonitorFromRect(&anchor, MONITOR_DEFAULTTONEAREST) };
        let mut info = MONITORINFO {
            cbSize: size_of::<MONITORINFO>() as u32,
            ..Default::default()
        };
        let _ = unsafe { GetMonitorInfoW(monitor, &mut info) };
        let work = info.rcWork;
        let (mut dpi, mut dpi_y) = (96, 96);
        let _ = unsafe { GetDpiForMonitor(monitor, MDT_EFFECTIVE_DPI, &mut dpi, &mut dpi_y) };
        let scale = |n: i32| n * dpi as i32 / 96;
        let font = self.font(dpi);
        let max_width = scale(880).min(work.right - work.left - scale(40));
        let (pad, gap, inset) = (scale(8), scale(14), scale(4));

        let dc = unsafe { GetDC(Some(self.popup)) };
        let old = unsafe { SelectObject(dc, font.into()) };
        let measure = |text: &[u16], wrap: bool| {
            let mut rect = RECT {
                right: max_width,
                ..Default::default()
            };
            let mut buffer = text.to_vec();
            let flags = DT_CALCRECT | DT_NOPREFIX | if wrap { DT_WORDBREAK } else { DT_SINGLELINE };
            unsafe { DrawTextW(dc, &mut buffer, &mut rect, flags) };
            (rect.right, rect.bottom)
        };
        let mut items = Vec::new();
        let (mut width, mut y) = (0, pad);
        if !view.aux.is_empty() {
            let text = wide(&view.aux);
            let (w, h) = measure(&text, true);
            items.push(Item {
                rect: RECT {
                    left: pad,
                    top: y,
                    right: pad + w,
                    bottom: y + h,
                },
                inset: 0,
                text,
                highlight: false,
                muted: !view.candidates.is_empty(),
                wrap: true,
                alert: self.session.state() == State::Failed,
            });
            width = width.max(w);
            y += h + if view.candidates.is_empty() {
                0
            } else {
                scale(6)
            };
        }
        let multiple = view.candidates.len() > 1;
        let (mut x, mut row) = (pad, 0);
        for (i, candidate) in view.candidates.iter().enumerate() {
            let label = format!("{} {candidate}", i + 1);
            let text = wide(&label);
            let (w, h) = measure(&text, !multiple);
            let (w, h) = (w + 2 * inset, h + inset);
            if multiple && x > pad && x + w > pad + max_width {
                x = pad;
                y += row + scale(4);
                row = 0;
            }
            items.push(Item {
                rect: RECT {
                    left: x,
                    top: y,
                    right: x + w,
                    bottom: y + h,
                },
                inset,
                text,
                highlight: view.cursor == Some(i),
                muted: false,
                wrap: !multiple,
                alert: false,
            });
            x += w + gap;
            row = row.max(h);
            width = width.max(x - gap - pad);
        }
        y += row;
        unsafe {
            SelectObject(dc, old);
            ReleaseDC(Some(self.popup), dc);
        }
        let (w, h) = (width + 2 * pad, y + pad);
        let (mut left, mut top) = if caret {
            (anchor.left, anchor.bottom + scale(4))
        } else {
            (
                (anchor.left + anchor.right - w) / 2,
                anchor.bottom - h - scale(48),
            )
        };
        if caret && top + h > work.bottom {
            top = anchor.top - h - scale(4); // no room below the caret
        }
        left = left.clamp(work.left, (work.right - w).max(work.left));
        top = top.clamp(work.top, (work.bottom - h).max(work.top));
        self.items = items;
        unsafe {
            let _ = SetWindowPos(
                self.popup,
                Some(HWND_TOPMOST),
                left,
                top,
                w,
                h,
                SWP_NOACTIVATE | SWP_SHOWWINDOW,
            );
            let _ = InvalidateRect(Some(self.popup), None, true);
        }
    }

    fn font(&mut self, dpi: u32) -> HFONT {
        if let Some((cached, font)) = self.font {
            if cached == dpi {
                return font;
            }
            unsafe {
                let _ = DeleteObject(font.into());
            }
        }
        let font = unsafe {
            CreateFontW(
                -(18 * dpi as i32 / 96),
                0,
                0,
                0,
                FW_NORMAL.0 as i32,
                0,
                0,
                0,
                DEFAULT_CHARSET,
                OUT_DEFAULT_PRECIS,
                CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY,
                0,
                w!("Microsoft YaHei UI"),
            )
        };
        self.font = Some((dpi, font));
        font
    }

    fn paint(&mut self) {
        let mut ps = PAINTSTRUCT::default();
        unsafe {
            let dc = BeginPaint(self.popup, &mut ps);
            let mut client = RECT::default();
            let _ = GetClientRect(self.popup, &mut client);
            let background = CreateSolidBrush(COLORREF(0x00FF_FFFF));
            let border = CreateSolidBrush(COLORREF(0x00C8_C8C8));
            let accent = CreateSolidBrush(COLORREF(0x00DF_6C2B)); // BGR: #2B6CDF
            FillRect(dc, &client, background);
            if !self.rounded {
                FrameRect(dc, &client, border); // Windows 11 draws its own around rounded corners
            }
            if let Some((_, font)) = self.font {
                let old = SelectObject(dc, font.into());
                SetBkMode(dc, TRANSPARENT);
                for item in &mut self.items {
                    let mut rect = item.rect;
                    let color = if item.highlight {
                        FillRect(dc, &rect, accent);
                        0x00FF_FFFF
                    } else if item.alert {
                        0x002B_2BD0 // BGR: #D02B2B
                    } else if item.muted {
                        0x0055_5555
                    } else {
                        0x0020_2020
                    };
                    SetTextColor(dc, COLORREF(color));
                    rect.left += item.inset;
                    rect.right -= item.inset;
                    rect.top += item.inset / 2;
                    let flags = DT_NOPREFIX
                        | if item.wrap {
                            DT_WORDBREAK
                        } else {
                            DT_SINGLELINE | DT_VCENTER
                        };
                    DrawTextW(dc, &mut item.text, &mut rect, flags);
                }
                SelectObject(dc, old);
            }
            for brush in [background, border, accent] {
                let _ = DeleteObject(brush.into());
            }
            let _ = EndPaint(self.popup, &ps);
        }
    }
}

fn classify(vk: u16, trigger: u16) -> Key {
    match vk {
        _ if vk == trigger => Key::Trigger,
        0x10..=0x12 | 0xA0..=0xA5 | 0x5B | 0x5C | 0x14 => Key::Modifier,
        0x1B => Key::Escape,
        0x25 => Key::Left,
        0x27 => Key::Right,
        0x26 => Key::Up,
        0x28 => Key::Down,
        0x24 => Key::Home,
        0x23 => Key::End,
        0x21 => Key::PageUp,
        0x22 => Key::PageDown,
        0x08 => Key::Backspace,
        0x2E => Key::Delete,
        0x20 => Key::Space,
        0x0D => Key::Enter,
        0x30..=0x39 => Key::Digit((vk - 0x30) as u8),
        0x60..=0x69 => Key::Digit((vk - 0x60) as u8),
        _ => Key::Other,
    }
}

/// While Weasel shows its candidates the user is in the middle of pinyin; speech must not
/// disturb it. The candidate panel is the only window of the Weasel server that is ever shown,
/// and its class name is generated, so the server is found through its IPC window.
fn weasel_composing() -> bool {
    unsafe extern "system" fn visible_of(window: HWND, found: LPARAM) -> BOOL {
        let found = &mut *(found.0 as *mut (u32, bool));
        let mut process = 0;
        GetWindowThreadProcessId(window, Some(&mut process));
        if process == found.0 && IsWindowVisible(window).as_bool() {
            found.1 = true;
            return FALSE;
        }
        TRUE
    }
    let Ok(ipc) = (unsafe { FindWindowW(w!("WeaselIPCWindow_1.0"), PCWSTR::null()) }) else {
        return false;
    };
    let mut found = (0u32, false);
    unsafe {
        GetWindowThreadProcessId(ipc, Some(&mut found.0));
        let _ = EnumWindows(Some(visible_of), LPARAM(&mut found as *mut _ as isize));
    }
    found.1
}

fn capture_target(last_focus: (HWND, i32, i32)) -> Option<Target> {
    unsafe {
        let foreground = GetForegroundWindow();
        if foreground.is_invalid() {
            return None;
        }
        let thread = GetWindowThreadProcessId(foreground, None);
        let mut gui = GUITHREADINFO {
            cbSize: size_of::<GUITHREADINFO>() as u32,
            ..Default::default()
        };
        let _ = GetGUIThreadInfo(thread, &mut gui);
        let focus = if gui.hwndFocus.is_invalid() {
            foreground
        } else {
            gui.hwndFocus
        };
        let object = (last_focus.0 == focus).then_some(last_focus);
        let caret = &gui.rcCaret;
        if !gui.hwndCaret.is_invalid() && caret.bottom > caret.top {
            let mut corners = [
                POINT {
                    x: caret.left,
                    y: caret.top,
                },
                POINT {
                    x: caret.right,
                    y: caret.bottom,
                },
            ];
            for corner in &mut corners {
                let _ = ClientToScreen(gui.hwndCaret, corner);
            }
            let anchor = RECT {
                left: corners[0].x,
                top: corners[0].y,
                right: corners[1].x,
                bottom: corners[1].y,
            };
            return Some(Target {
                foreground,
                focus,
                object,
                anchor,
                caret: true,
            });
        }
        // Browsers, Electron and terminals keep no system caret: use the bottom of the window.
        let mut anchor = RECT::default();
        let _ = GetWindowRect(foreground, &mut anchor);
        Some(Target {
            foreground,
            focus,
            object,
            anchor,
            caret: false,
        })
    }
}

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().collect()
}

fn post(window: HWND, message: u32, wparam: usize, lparam: isize) {
    let _ = unsafe { PostMessageW(Some(window), message, WPARAM(wparam), LPARAM(lparam)) };
}

unsafe extern "system" fn keyboard(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        let info = &*(lparam.0 as *const KBDLLHOOKSTRUCT);
        // Our own committed text passes untouched. Other synthetic input, such as a key
        // remapper's, counts like a real key.
        if info.dwExtraInfo != OWN_INPUT {
            let down = matches!(wparam.0 as u32, WM_KEYDOWN | WM_SYSKEYDOWN);
            let vk = info.vkCode as u16;
            let held = SWALLOWED.with_borrow(|keys| keys.contains(&vk));
            if !down && held {
                SWALLOWED.with_borrow_mut(|keys| keys.retain(|key| *key != vk));
            }
            let kept = with_app(|app| {
                if down && held && (!app.config.enabled || vk == app.config.trigger) {
                    return true; // do not restart on a repeat after disabling and enabling
                }
                app.key(vk, down)
            });
            if down && kept == Some(true) && !held {
                SWALLOWED.with_borrow_mut(|keys| keys.push(vk));
            }
            // The async state still reflects the previous event: if Windows saw a
            // leaked repeat it needs the up, even if we kept the original press.
            if (down && kept.unwrap_or(held)) || (!down && held && GetAsyncKeyState(vk.into()) >= 0)
            {
                return LRESULT(1);
            }
        }
    }
    CallNextHookEx(None, code, wparam, lparam)
}

unsafe extern "system" fn focus_changed(
    _hook: HWINEVENTHOOK,
    event: u32,
    hwnd: HWND,
    object: i32,
    child: i32,
    _thread: u32,
    _time: u32,
) {
    with_app(|app| app.focus_event(event, hwnd, object, child));
}

unsafe extern "system" fn window_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match message {
        WM_LISTEN => {
            with_app(App::listen);
        }
        WM_CORE_LINE => {
            let line = Box::from_raw(lparam.0 as *mut String);
            with_app(|app| app.core_line(wparam.0, &line));
        }
        WM_CORE_EXIT => {
            with_app(|app| app.core_exit(wparam.0));
        }
        WM_COMMIT => {
            with_app(App::commit);
        }
        WM_REFRESH => {
            with_app(App::refresh);
        }
        WM_TIMER if wparam.0 == TIMER_ACK => {
            with_app(|app| {
                if app.settle(false) {
                    app.commit(); // one may be waiting for the answer
                }
            });
        }
        WM_TRAY if matches!((lparam.0 & 0xFFFF) as u32, WM_RBUTTONUP | WM_CONTEXTMENU) => {
            tray_menu(window)
        }
        WM_COMMAND => match wparam.0 & 0xFFFF {
            MENU_ENABLED => {
                with_app(App::toggle);
            }
            MENU_SETTINGS => {
                let path = HSTRING::from(settings_path().as_os_str());
                ShellExecuteW(
                    None,
                    w!("open"),
                    w!("notepad.exe"),
                    &path,
                    PCWSTR::null(),
                    SW_SHOWNORMAL,
                );
            }
            MENU_EXIT => {
                let _ = DestroyWindow(window);
            }
            _ => {}
        },
        WM_DESTROY => {
            remove_tray(window);
            with_app(App::stop_core);
            PostQuitMessage(0);
        }
        _ if message == TASKBAR_CREATED.load(Relaxed) && message != 0 => {
            with_app(|app| tray_icon(window, &app.config, true)); // Explorer restarted
        }
        _ => return DefWindowProcW(window, message, wparam, lparam),
    }
    LRESULT(0)
}

unsafe extern "system" fn popup_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match message {
        WM_PAINT => {
            if with_app(App::paint).is_none() {
                return DefWindowProcW(window, message, wparam, lparam);
            }
            LRESULT(0)
        }
        WM_MOUSEACTIVATE => LRESULT(MA_NOACTIVATE as isize),
        _ => DefWindowProcW(window, message, wparam, lparam),
    }
}

fn tray_data(window: HWND) -> NOTIFYICONDATAW {
    NOTIFYICONDATAW {
        cbSize: size_of::<NOTIFYICONDATAW>() as u32,
        hWnd: window,
        uID: 1,
        ..Default::default()
    }
}

fn tray_icon(window: HWND, config: &Config, add: bool) {
    let mut data = tray_data(window);
    data.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP;
    data.uCallbackMessage = WM_TRAY;
    data.hIcon = unsafe { LoadIconW(None, IDI_APPLICATION) }.unwrap_or_default();
    let tip = if config.enabled {
        wide(&format!("行云语音：按住 {} 说话", config.trigger_name))
    } else {
        wide("行云语音：已停用")
    };
    let n = tip.len().min(data.szTip.len() - 1);
    data.szTip[..n].copy_from_slice(&tip[..n]);
    let _ = unsafe { Shell_NotifyIconW(if add { NIM_ADD } else { NIM_MODIFY }, &data) };
}

fn notify(window: HWND, message: &str) {
    let mut data = tray_data(window);
    data.uFlags = NIF_INFO;
    data.dwInfoFlags = NIIF_WARNING;
    let title = wide("行云语音");
    data.szInfoTitle[..title.len()].copy_from_slice(&title);
    let text = wide(message);
    data.szInfo[..text.len()].copy_from_slice(&text);
    let _ = unsafe { Shell_NotifyIconW(NIM_MODIFY, &data) };
}

fn remove_tray(window: HWND) {
    let _ = unsafe { Shell_NotifyIconW(NIM_DELETE, &tray_data(window)) };
}

fn tray_menu(window: HWND) {
    unsafe {
        let Ok(menu) = CreatePopupMenu() else { return };
        let checked = if with_app(|app| app.config.enabled) == Some(true) {
            MF_CHECKED
        } else {
            MF_UNCHECKED
        };
        let _ = AppendMenuW(menu, MF_STRING | checked, MENU_ENABLED, w!("启用语音输入"));
        let _ = AppendMenuW(menu, MF_STRING, MENU_SETTINGS, w!("设置…"));
        let _ = AppendMenuW(menu, MF_SEPARATOR, 0, PCWSTR::null());
        let _ = AppendMenuW(menu, MF_STRING, MENU_EXIT, w!("退出行云语音"));
        let mut at = POINT::default();
        let _ = GetCursorPos(&mut at);
        let _ = SetForegroundWindow(window); // otherwise the menu does not close on outside clicks
        let _ = TrackPopupMenu(menu, TPM_RIGHTBUTTON, at.x, at.y, None, window, None);
        let _ = PostMessageW(Some(window), WM_NULL, WPARAM(0), LPARAM(0));
        let _ = DestroyMenu(menu);
    }
}

fn settings_path() -> PathBuf {
    let base = std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_default();
    base.join("rime-flow").join("voice.ini")
}

fn load_config() -> Result<Config, String> {
    let path = settings_path();
    let text = match std::fs::read_to_string(&path) {
        Ok(text) => text,
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => {
            std::fs::create_dir_all(path.parent().unwrap())
                .and_then(|()| std::fs::write(&path, config::TEMPLATE))
                .map_err(|_| "无法创建 voice.ini，语音输入未启动")?;
            config::TEMPLATE.into()
        }
        Err(_) => return Err("无法读取 voice.ini，语音输入未启动".into()),
    };
    let env = |name| {
        std::env::var_os(name)
            .map(PathBuf::from)
            .unwrap_or_default()
    };
    let here = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(PathBuf::from))
        .unwrap_or_default();
    config::parse(
        &text,
        config::Defaults {
            core: here.join("rime-flow-voice.exe"),
            model: env("LOCALAPPDATA").join("rime-flow").join("voice-model"),
            rime: env("APPDATA").join("Rime"),
        },
    )
}

fn complain(text: &str) {
    let text = HSTRING::from(text);
    unsafe { MessageBoxW(None, &text, w!("行云语音"), MB_OK | MB_ICONWARNING) };
}

pub fn run() {
    unsafe {
        // One instance per session; a second start just leaves.
        let _mutex = CreateMutexW(None, true, w!("Local\\RimeFlowVoiceWindows"));
        if GetLastError() == ERROR_ALREADY_EXISTS {
            return;
        }
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        let config = match load_config() {
            Ok(config) => config,
            Err(reason) => return complain(&reason),
        };
        let instance: HINSTANCE = GetModuleHandleW(None).unwrap_or_default().into();
        let cursor = LoadCursorW(None, IDC_ARROW).unwrap_or_default();
        RegisterClassW(&WNDCLASSW {
            lpfnWndProc: Some(window_proc),
            hInstance: instance,
            lpszClassName: w!("RimeFlowVoice"),
            ..Default::default()
        });
        RegisterClassW(&WNDCLASSW {
            style: CS_DROPSHADOW,
            lpfnWndProc: Some(popup_proc),
            hInstance: instance,
            hCursor: cursor,
            lpszClassName: w!("RimeFlowVoicePanel"),
            ..Default::default()
        });
        // A hidden top-level window: message-only windows miss Explorer's restart broadcast.
        let window = CreateWindowExW(
            WINDOW_EX_STYLE::default(),
            w!("RimeFlowVoice"),
            w!("行云语音"),
            WS_OVERLAPPED,
            0,
            0,
            0,
            0,
            None,
            None,
            Some(instance),
            None,
        );
        let popup = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            w!("RimeFlowVoicePanel"),
            w!(""),
            WS_POPUP,
            0,
            0,
            0,
            0,
            None,
            None,
            Some(instance),
            None,
        );
        let (Ok(window), Ok(popup)) = (window, popup) else {
            return complain("无法创建窗口");
        };
        let round = DWMWCP_ROUND;
        let rounded = DwmSetWindowAttribute(
            popup,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            (&raw const round).cast(),
            size_of::<DWM_WINDOW_CORNER_PREFERENCE>() as u32,
        )
        .is_ok();
        TASKBAR_CREATED.store(RegisterWindowMessageW(w!("TaskbarCreated")), Relaxed);
        tray_icon(window, &config, true);
        APP.with(|cell| {
            *cell.borrow_mut() = Some(App {
                config,
                session: Session::default(),
                core: None,
                generation: 0,
                listening: false,
                deferred: Vec::new(),
                target: None,
                last_focus: (HWND::default(), 0, 0),
                commits: VecDeque::new(),
                presenter: Presenter::Panel,
                rime_dir: rime::dir().inspect(|dir| rime::forget(dir)),
                replacing: false,
                rime_shown: false,
                pending: None,
                stale: Vec::new(),
                rounded,
                window,
                popup,
                uia: None,
                items: Vec::new(),
                font: None,
            })
        });
        let Ok(hook) = SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard), Some(instance), 0) else {
            remove_tray(window);
            return complain("无法安装键盘钩子");
        };
        // Loading the model takes about ten seconds on Windows; do it before the first press,
        // not during it. A core that fails to start is retried on the next press.
        with_app(|app| app.config.enabled && app.start_core());
        let flags = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS;
        let foreground = SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            None,
            Some(focus_changed),
            0,
            0,
            flags,
        );
        let focus = SetWinEventHook(
            EVENT_OBJECT_FOCUS,
            EVENT_OBJECT_FOCUS,
            None,
            Some(focus_changed),
            0,
            0,
            flags,
        );
        let mut message = MSG::default();
        while GetMessageW(&mut message, None, 0, 0).as_bool() {
            let _ = TranslateMessage(&message);
            DispatchMessageW(&message);
        }
        let _ = UnhookWinEvent(foreground);
        let _ = UnhookWinEvent(focus);
        let _ = UnhookWindowsHookEx(hook);
    }
}
