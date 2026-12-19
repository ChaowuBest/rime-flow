"""Do real applications tell Fcitx5 when the user moves away? windows.py kwin|niri APP

A headless KWin (optionally with niri nested in it) runs real applications. For each way of moving
away, the key is released, the core is frozen, the focus moves without any key reaching the
application, then the core is allowed to answer. `cancel` must have been sent and no text may appear.
"""
import http.server, json, os, pathlib, struct, socket, sys, threading, urllib.parse
import dbus.service
from client import *

host, app = sys.argv[1:3]
R = os.environ['XDG_RUNTIME_DIR']
env = dict(os.environ, KWIN_WAYLAND_NO_PERMISSION_CHECKS='1', KWIN_COMPOSE='Q', LIBGL_ALWAYS_SOFTWARE='1', vblank_mode='0',
           XDG_SESSION_TYPE='wayland', XMODIFIERS='@im=fcitx', QT_IM_MODULES='wayland;fcitx', NO_AT_BRIDGE='1',
           QT_LOGGING_RULES='*.debug=false', ELECTRON_OZONE_PLATFORM_HINT='auto', GTK_A11Y='none')
os.makedirs('/t/home/.config/fcitx5/conf', exist_ok=True)
open('/t/home/.config/fcitx5/conf/rimeflowvoice.conf', 'w').write('Core=/h/spy.py\n')
open('/t/home/.config/kwinrc', 'w').write('[Wayland]\nInputMethod=/h/fcitx.desktop\nVirtualKeyboardEnabled=true\n' if host == 'kwin' else '')
log = lambda name: open(f'/t/log/{name}.log', 'w')


def start(name, *command, **extra):
    return subprocess.Popen(command, env=env | extra, stdout=log(name), stderr=subprocess.STDOUT, stdin=subprocess.PIPE, text=True)


def need(condition, seconds, what):
    assert pump(condition, seconds), what


class FakeInput:
    """Just enough of the Wayland wire protocol to press keys in KWin."""

    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.send(1, 1, struct.pack('<I', 2))                       # get_registry
        self.send(1, 0, struct.pack('<I', 3))                       # sync
        data, name = b'', None
        while True:
            data += self.s.recv(65536)
            while len(data) >= 8:
                obj, word = struct.unpack('<II', data[:8])
                if len(data) < word >> 16:
                    break
                body, data = data[8:word >> 16], data[word >> 16:]
                if obj == 2 and word & 0xffff == 0:
                    number, size = struct.unpack('<II', body[:8])
                    if body[8:8 + size - 1] == b'org_kde_kwin_fake_input':
                        name = number
                if obj == 3:
                    assert name, 'KWin offers no fake input'
                    self.send(2, 0, struct.pack('<I', name) + self.string('org_kde_kwin_fake_input') + struct.pack('<II', 4, 4))
                    self.send(4, 0, self.string('test') + self.string('test'))
                    return

    @staticmethod
    def string(text):
        raw = text.encode() + b'\0'
        return struct.pack('<I', len(raw)) + raw + b'\0' * (-len(raw) % 4)

    def send(self, obj, opcode, body):
        self.s.sendall(struct.pack('<II', obj, (8 + len(body)) << 16 | opcode) + body)

    def key(self, code, down):
        self.send(4, 10, struct.pack('<II', code, down))

    def tap(self, code):
        self.key(code, 1)
        pump(seconds=.03)
        self.key(code, 0)


def click():
    """In the middle of the screen, as a user would to start typing there."""
    keys.send(4, 9, struct.pack('<ii', 600 << 8, 400 << 8))
    for down in (1, 0):
        keys.send(4, 2, struct.pack('<II', 0x110, down))
        pump(seconds=.05)


TALK, SPACE, ESC = 100, 57, 1                                       # evdev codes
kwin = start('kwin', 'kwin_wayland', '--virtual', '--no-lockscreen', '--socket', 'wayland-k', '--width', '1200', '--height', '800')
need(lambda: os.path.exists(R + '/wayland-k'), 20, 'no KWin')
env['WAYLAND_DISPLAY'] = 'wayland-k'
if host == 'niri':
    pathlib.Path('/t/niri.kdl').write_text('hotkey-overlay { skip-at-startup; }\nxwayland-satellite { off; }\n')
    before = set(os.listdir(R))
    start('niri', 'niri', '-c', '/t/niri.kdl')
    fresh = lambda prefix: next((f for f in os.listdir(R) if f not in before and f.startswith(prefix) and not f.endswith('.lock')), None)
    need(lambda: fresh('niri') and fresh('wayland'), 30, 'no niri')
    env.update(WAYLAND_DISPLAY=fresh('wayland'), NIRI_SOCKET=R + '/' + fresh('niri'), XDG_CURRENT_DESKTOP='niri')
    start('fcitx', 'fcitx5', '--disable=cloudpinyin,classicui,notificationitem,xcb,xim')
else:
    env['XDG_CURRENT_DESKTOP'] = 'KDE'
wait_fcitx()
keys = FakeInput(R + '/wayland-k')


def titles():
    if host == 'niri':
        out = subprocess.run(['niri', 'msg', '-j', 'windows'], env=env, capture_output=True, text=True).stdout
        return {w['title'] or '': w for w in json.loads(out or '[]')}
    script('for (const w of workspace.windowList()) if (w.normalWindow) callDBus("test.Titles","/","test.Titles","Add",w.caption,w.active);')
    return dict(reported)


reported = {}


class Titles(dbus.service.Object):
    @dbus.service.method('test.Titles', in_signature='sb')
    def Add(self, caption, active):
        reported[str(caption)] = {'is_focused': bool(active)}


name_owner = dbus.service.BusName('test.Titles', bus)
collector = Titles(bus, '/')


def script(text):
    """Runs a KWin script and waits until it has reported back."""
    reported.clear()
    script.count += 1
    path = f'/t/s{script.count}.js'
    open(path, 'w').write(text + 'callDBus("test.Titles","/","test.Titles","Add","<done>",false);')
    k = bus.get_object('org.kde.KWin', '/Scripting')
    number = k.loadScript(path, f's{script.count}', dbus_interface='org.kde.kwin.Scripting', signature='ss')
    bus.get_object('org.kde.KWin', f'/Scripting/Script{number}').run(dbus_interface='org.kde.kwin.Script')
    need(lambda: '<done>' in reported, 5, 'KWin script did not run')
    del reported['<done>']


script.count = 0


def find(part):
    return next((t for t in titles() if part in t), None)


def activate(part):
    if host == 'niri':
        subprocess.run(['niri', 'msg', 'action', 'focus-window', '--id', str(titles()[find(part)]['id'])], env=env, check=True, stdout=subprocess.DEVNULL)
    else:
        script(f'for (const w of workspace.windowList()) if (w.caption.includes("{part}")) workspace.activeWindow = w;')


def close(part):
    if host == 'niri':
        subprocess.run(['niri', 'msg', 'action', 'close-window', '--id', str(titles()[find(part)]['id'])], env=env, check=True, stdout=subprocess.DEVNULL)
    else:
        script(f'for (const w of workspace.windowList()) if (w.caption.includes("{part}")) w.closeWindow();')


def spied(kind, since):
    if os.path.exists('/t/spy.log'):
        for line in open('/t/spy.log'):
            at, what = line.split()
            if what == kind and float(at) >= since:
                return float(at)


def contents():
    """Everything the applications have received so far."""
    return {f.name: f.read_text(errors='replace') for f in pathlib.Path('/t').glob('text-*')}


# --- applications: each gives a setup() and its ways of moving away -------------------------------

def gtk(version):
    def setup():
        setup.app = start('app', 'python3', '/h/gtkapp.py', version, GDK_BACKEND='wayland')
        need(lambda: find('winA') and find('winB'), 20, 'no window')

    def say(word):
        setup.app.stdin.write(word + '\n')
        setup.app.stdin.flush()
    return setup, lambda: say('first'), {'window': lambda: activate('winB'), 'field': lambda: say('field'), 'close': lambda: close('winA')}


PAGE = '''<!doctype html><title>win%s</title><input id=a autofocus><input id=b><script>
const $=i=>document.getElementById(i),n="%s";document.title="win"+n;
for(const i of ["a","b"])$(i).oninput=e=>fetch("/put?"+n+i+"="+encodeURIComponent(e.target.value));
$("a").focus();onfocus=()=>{if(document.activeElement===document.body)$("a").focus()};
let last=0;setInterval(async()=>{const r=await(await fetch("/get?"+n)).json();if(r.id>last){last=r.id;$(r.to).focus()}},100);</script>'''


def browser(*command):
    wish = {'id': 0, 'to': 'a'}

    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path, _, query = self.path.partition('?')
            body = ''
            if path == '/get':
                body = json.dumps(wish)
            elif path == '/put':
                name, value = query.split('=', 1)
                open(f'/t/text-{name}', 'w').write(urllib.parse.unquote(value))
            elif path.startswith('/win'):
                body = PAGE % (path[4:], path[4:])
            self.send_response(200)
            self.send_header('Content-Type', 'application/json' if path == '/get' else 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(body.encode())

    def setup():
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 8000), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        start('app', *command, 'http://127.0.0.1:8000/winB')
        need(lambda: find('winB'), 60, 'no window')
        start('app2', *command, '--new-window', 'http://127.0.0.1:8000/winA')
        need(lambda: find('winA'), 30, 'no second window')

    def field(which):
        wish.update(id=wish['id'] + 1, to=which)

    def tab():
        start('app3', *command, *(['--new-tab'] if 'firefox' in command else []), 'http://127.0.0.1:8000/winT')
        need(lambda: find('winT'), 15, 'no new tab')
    return setup, lambda: field('a'), {'window': lambda: activate('winB'), 'field': lambda: field('b'), 'tab': tab}


def konsole():
    service = []

    def setup():
        for n in 'BA':
            start('app' + n, 'konsole', '--separate', '-p', 'LocalTabTitleFormat=win' + n, '-p', 'RemoteTabTitleFormat=win' + n,
                  '-e', 'sh', '-c', f'stty -icanon -echo; cat > /t/text-{n}')
            need(lambda: find('win' + n), 30, 'no konsole')
        for s in bus.list_names():
            if s.startswith('org.kde.konsole'):
                service.append(str(s))

    def window():
        for s in service:
            o = bus.get_object(s, '/Windows/1', introspect=False)
            yield dbus.Interface(o, 'org.kde.konsole.Window')

    def tab():
        for w in window():
            w.newSession()
    return setup, lambda: None, {'window': lambda: activate('winB'), 'tab': tab} if app == 'konsole' else {'close': lambda: close('winA')}


def code():
    command = ['code', '--no-sandbox', '--disable-gpu', '--disable-extensions', '--user-data-dir=/t/code', '--skip-welcome', '--skip-release-notes', '--disable-workspace-trust',
               *(['--enable-wayland-ime', '--wayland-text-input-version=3'] if app == 'code-v3' else [])]

    def setup():
        os.makedirs('/t/code/User', exist_ok=True)
        json.dump({'files.autoSave': 'afterDelay', 'files.autoSaveDelay': 100, 'window.title': '${activeEditorShort}', 'update.mode': 'none',
                   'telemetry.telemetryLevel': 'off', 'workbench.startupEditor': 'none', 'chat.disableAIFeatures': True}, open('/t/code/User/settings.json', 'w'))
        for n in 'ABC':
            open(f'/t/text-win{n}', 'w').close()
        for n in 'BA':
            start('app' + n, *command, '--new-window', f'/t/text-win{n}')
            need(lambda: find('win' + n), 90, 'no editor')
            pump(seconds=3)

    def tab():
        start('app3', *command, '--reuse-window', '/t/text-winC')
        need(lambda: find('winC'), 20, 'no new tab')
    return setup, click, {'window': lambda: activate('winB'), 'tab': tab} if app != 'code-close' else {'close': lambda: close('winA')}


CHROME = ['google-chrome-stable', '--no-sandbox', '--no-first-run', '--disable-gpu', '--user-data-dir=/t/chrome', '--ozone-platform=wayland', '--password-store=basic']
setup, back, moves = {
    'gtk3': lambda: gtk('3.0'), 'gtk4': lambda: gtk('4.0'), 'konsole': konsole, 'konsole-close': konsole, 'code': code, 'code-close': code, 'code-v3': code,
    'firefox': lambda: browser('firefox', '--profile', '/t/firefox'),
    'chrome': lambda: browser(*CHROME), 'chrome-ime': lambda: browser(*CHROME, '--enable-wayland-ime'),
}[app]()
os.makedirs('/t/firefox', exist_ok=True)
open('/t/firefox/user.js', 'w').write(''.join(f'user_pref("{k}", {json.dumps(v)});\n' for k, v in {
    'browser.shell.checkDefaultBrowser': False, 'browser.aboutwelcome.enabled': False, 'datareporting.policy.dataSubmissionEnabled': False,
    'browser.startup.homepage_override.mstone': 'ignore', 'termsofuse.bypassNotification': True, 'browser.tabs.loadInBackground': False}.items()))
setup()
bad = 0


def speak():
    """Releases the key with the core frozen: the answer is now pending."""
    since = now()
    keys.key(TALK, 1)
    if not pump(lambda: spied('recording', since), 8):
        keys.key(TALK, 0)
        return None
    player = play('zh')
    need(lambda: player.poll() is not None, 20, 'playback')
    return since


def report(name, ok, **detail):
    global bad
    bad += not ok
    print('ok  ' if ok else 'FAIL', host, app, name, detail, flush=True)


for attempt in range(10):                                            # the application may still be loading
    activate('winA')
    back()
    pump(seconds=.5)
    since = speak()
    if since:
        break
if not since:
    keys.tap(30)                                                     # does an ordinary letter get there?
    pump(seconds=1)
    if host == 'niri':
        subprocess.run(['niri', 'msg', 'action', 'screenshot-screen', '--path', '/t/shot.png'], env=env)
        pump(seconds=1)
    report('key reaches the plugin', False, windows=titles(), typed={k: len(v) for k, v in contents().items()}, boxes=str(bus.get_object(
        'org.fcitx.Fcitx5', '/controller').DebugInfo(dbus_interface='org.fcitx.Fcitx.Controller1')))
    sys.exit(1)
keys.key(TALK, 0)
need(lambda: spied('final', since), 8, 'no result')
pump(seconds=.5)
stays = not spied('cancel', since)
keys.tap(SPACE)
arrived = pump(lambda: any(len(t.strip()) > 5 for t in contents().values()), 3)
report('without moving: confirmed text arrives', stays and arrived, stays=stays, arrived=arrived)
for name, move in moves.items():
    if name != 'window':
        activate('winA')
    back()
    pump(seconds=.5)
    for attempt in range(4):             # focus may still be settling: only an undisturbed recording counts
        since = speak()
        if since and not spied('cancel', since):
            break
        keys.key(TALK, 0)
        pump(seconds=1)
    else:
        report(name, False, reason='no undisturbed recording')
        continue
    before = {k: len(v) for k, v in contents().items()}
    freeze()
    keys.key(TALK, 0)
    pump(lambda: spied('stop', since), 2)
    moved = now()
    move()
    told = pump(lambda: spied('cancel', since), 1.5)
    late = round((spied('cancel', since) - moved) * 1000) if told else None
    thaw()
    pump(seconds=.8)
    keys.tap(SPACE)
    pump(seconds=.5)
    leaked = {k: len(v) - before.get(k, 0) for k, v in contents().items() if len(v) - before.get(k, 0) > 1}
    report(name, told and not leaked, cancel_after_ms=late, leaked=leaked)
sys.exit(bool(bad))
