"""Behaviour that must hold. Run through sandbox.sh: cases.py confirm|focus [switch|close]|failure|keep|terms|revise|panel|rime|speed"""
import array, pathlib, sys, wave
from client import *

failed = 0


def check(name, ok, **detail):
    global failed
    failed += not ok
    print('ok  ' if ok else 'FAIL', name, '' if ok else detail, flush=True)


def works(box, name):
    """A complete sentence still goes through."""
    count = len(box.commits)
    box.talk('zh')
    word = box.answer()
    box.tap('space')
    pump(seconds=.2)
    check(name, word and box.commits[count:] == [word] and box.clean, commits=len(box.commits) - count)


def confirm():
    box = Box()
    box.talk('zh')
    word = box.answer()
    check('one result is shown', len(box.candidates) == 1)
    check('microphone is closed once the result is there', not recording())
    pump(seconds=2)
    check('it waits to be confirmed', box.candidates and not box.commits)
    check('space is taken', box.tap('space'))
    pump(seconds=.5)
    check('space commits it once', box.commits == [word] and box.text == word and box.clean)
    for key in ('enter', 'one'):
        box.talk('zh')
        word, count = box.answer(), len(box.commits)
        taken = box.tap(key)
        pump(seconds=.3)
        check(f'{key} commits it once', taken and word and box.commits[count:] == [word])

    count = len(box.commits)
    box.talk('zh')
    box.answer()
    check('esc on the candidate', box.tap('esc') and pump(lambda: box.clean, 1) and len(box.commits) == count)
    box.press()
    pump(lambda: box.status, 5)
    player = play('zh')
    pump(seconds=1.5)
    taken = box.tap('esc')
    check('esc while recording closes the microphone', taken and pump(lambda: not recording(), 1))
    box.release()
    pump(seconds=1.5)
    player.kill()
    check('esc while recording leaves nothing', len(box.commits) == count and box.clean)
    works(box, 'next sentence after that')
    count = len(box.commits)
    box.press()
    pump(lambda: box.status, 5)
    player = play('zh')
    pump(lambda: player.poll() is not None, 20)
    freeze()
    box.release()
    taken = box.tap('esc')
    thaw()
    pump(seconds=1.5)
    check('esc while recognizing leaves nothing', taken and len(box.commits) == count and box.clean)
    works(box, 'next sentence after that')

    box.talk('zh')
    box.answer()
    count, before = len(box.commits), box.text
    box.tap('a')
    pump(seconds=.3)
    check('typing on drops the candidate, keeps the key', len(box.commits) == count and box.text == before + 'a' and box.clean)
    box.talk('zh')
    first = box.answer()
    box.talk('en')
    pump(lambda: box.candidates and box.candidates[0] != first, 8)
    second = box.answer()
    box.tap('space')
    pump(seconds=.3)
    check('speaking again replaces the candidate', box.commits[count:] == [second] and second != first)

    count = len(box.commits)
    box.press()
    pump(lambda: box.status, 5)
    player = play('zh')
    while player.poll() is None:
        box.press()                      # auto-repeat of a held key
        pump(seconds=.05)
    box.release()
    word = box.answer()
    check('key repeat does not restart', word and letters(word) == letters(first))
    box.tap('esc')
    for wav in ('zero', 'noise', 'click'):
        box.talk(wav)
        pump(seconds=1)
        check(f'{wav}: no text', not box.candidates and len(box.commits) == count, got=len(box.candidates))
        box.tap('esc')
    box.press()
    box.release()
    pump(seconds=1.5)
    check('a quick tap gives nothing', box.clean and len(box.commits) == count and not recording())
    works(box, 'next sentence after that')
    check('no recording is kept unless asked for', not list(pathlib.Path('/t').rglob('*.wav')))


def keep():
    box = Box()
    kept = pathlib.Path('/t/kept')

    def rows():
        lines = (kept / 'recordings.tsv').read_text().splitlines() if kept.exists() else ['']
        return [line.split('\t') for line in lines[1:]]

    def settled(count):
        return pump(lambda: len(rows()) >= count, 2) and len(rows()) == count

    box.talk('zh')
    word = box.answer()
    pump(seconds=.3)
    check('nothing is written before the user decides', not rows())
    box.tap('space')
    check('confirmed speech is kept', settled(1) and rows()[0][2:] == ['accept', word, ''], rows=rows())
    box.talk('en')
    other = box.answer()
    box.tap('esc')
    check('dismissed speech is kept as such', settled(2) and rows()[1][2:] == ['reject', other, ''], rows=rows())
    box.press()
    pump(lambda: box.status, 5)
    player = play('zh')
    pump(seconds=1)
    box.tap('esc')
    box.release()
    player.kill()
    pump(seconds=1)
    check('speech cancelled while recording is not kept', len(rows()) == 2 and len(list(kept.glob('*.wav'))) == 2)
    command = ['/usr/lib/rime-flow/rime-flow-voice', '--model', '/usr/share/rime-flow/voice-model', '--wav']
    files = [str(kept / row[0]) for row in rows()]
    again = subprocess.run(command + files, capture_output=True, text=True).stdout.splitlines()
    check('the files give the same text again', [line.split('\t')[2] for line in again] == [word, other], again=again)
    check('only the owner can read them', {oct(p.stat().st_mode & 0o77) for p in [kept, *kept.iterdir()]} == {'0o0'})


RIME = pathlib.Path('/t/home/.local/share/fcitx5/rime')
WORDS = 'name: test\n...\n' + ''.join(f'{word}\t{sound}\t{weight}\n' for word, sound, weight in (
    ('开放', 'kāi fàng', 900), ('菜饭', 'cài fàn', 300), ('时间', 'shí jiān', 900), ('事件', 'shì jiàn', 800),
    ('早上', 'zǎo shàng', 900), ('九点', 'jiǔ diǎn', 900), ('至', 'zhì', 900), ('下午', 'xià wǔ', 900), ('五点', 'wǔ diǎn', 900)))


def terms():
    path, box = RIME / 'mixed-input/terms.tsv', Box()
    path.parent.mkdir(parents=True, exist_ok=True)

    def hear():
        box.talk('zh')
        text = box.answer()
        box.tap('esc')
        return text

    path.write_text('')
    plain = hear()
    path.write_text('开饭时间\n')       # close to what is said, but never heard without the list
    with_word = hear()
    path.unlink()
    check('a new word works in the next sentence', '开饭' not in plain and '开饭' in with_word, plain=plain, got=with_word)
    check('and is gone once removed', '开饭' not in hear())


def panel():
    """Use exact final/choices pairs, independent of the model, dictionary and microphone."""
    assert pathlib.Path.home() == pathlib.Path('/t/home'), 'run through sandbox.sh'
    core = pathlib.Path('/t/panel-core')
    core.write_text(r'''#!/usr/bin/python3
import sys
for line in sys.stdin:
    verb, session, *_ = line.rstrip('\n').split('\t')
    if verb == 'start':
        print(f'recording\t{session}\t', flush=True)
    elif verb == 'stop':
        with open('/t/result') as result:
            print(result.read().format(session), flush=True)
''')
    core.chmod(0o700)
    pathlib.Path('/t/home/.config/fcitx5/conf/rimeflowvoice.conf').write_text(f'Core={core}\n')
    controller = dbus.Interface(bus.get_object('org.fcitx.Fcitx5', '/controller'), 'org.fcitx.Fcitx.Controller1')
    controller.ReloadAddonConfig('rimeflowvoice')
    box = Box()

    def ready(length):
        tail = '中' * (length - 5) + '𠀀'
        text = '开放时间' + tail
        choices = '开放\x1f开饭\t时间\x1f事件\t' + tail
        pathlib.Path('/t/result').write_text(f'final\t{{0}}\t{text}\nchoices\t{{0}}\t{choices}')
        box.press()
        assert pump(lambda: box.status == '正在听…'), box.status or 'recording did not start'
        box.release()
        assert box.answer() == text and box.candidates == [text] and not box.status
        box.seen.clear()
        return text

    for key in ('left', 'right', 'up', 'down', 'one', 'two', 'backspace', 'a', 'esc', 'space', 'enter'):
        text = ready(21)
        before, count = box.text, len(box.commits)
        taken = box.tap(key)
        commit = key in ('space', 'enter', 'one')
        held = key in ('left', 'right', 'up', 'down', 'two', 'backspace')
        typed = {'two': '2', 'a': 'a'}.get(key, '')
        if held:
            settled = pump(lambda: box.candidates == [text] and not box.commits[count:] and box.text == before)
            check(f'21: {key} keeps the long candidate', settled and taken,
                  taken=taken, commits=len(box.commits) - count, panel=box.seen)
            continue
        settled = pump(lambda: box.clean and box.commits[count:] == ([text] if commit else []))
        check(f'21: {key}', settled and taken == (commit or key == 'esc') and
              box.text == before + (text if commit else typed) and not any(n for _, _, n in box.seen),
              taken=taken, commits=len(box.commits) - count, panel=box.seen)

    text = ready(20)
    count = len(box.commits)

    def edit(key, marked, candidates):
        taken = box.tap(key)
        check(f'20: {key} {marked}', taken and pump(lambda: box.status == marked and box.candidates == candidates)
              and len(box.commits) == count)

    first, second = ['开放', '开饭'], ['时间', '事件']
    edit('right', '〔开放〕' + text[2:], first)
    edit('right', '开放〔时间〕' + text[4:], second)
    edit('two', '开放〔事件〕' + text[4:], second)
    edit('one', '开放〔时间〕' + text[4:], second)
    edit('two', '开放〔事件〕' + text[4:], second)
    edit('up', '开放〔时间〕' + text[4:], second)
    edit('down', '开放〔事件〕' + text[4:], second)
    edit('left', '〔开放〕事件' + text[4:], first)
    edit('backspace', '〔〕事件' + text[4:], first)
    edit('backspace', '〔开放〕事件' + text[4:], first)
    edit('esc', '', [text])
    check('no empty panel update during revision or restore', bool(box.seen) and all(n for _, _, n in box.seen))
    check('20: one still commits the original', box.tap('one') and pump(lambda: box.clean and box.commits[count:] == [text]))

    ready(20)
    count = len(box.commits)
    edit('right', '〔开放〕' + text[2:], first)
    edit('two', '〔开饭〕' + text[2:], first)
    check('20: space commits the correction', box.tap('space') and
          pump(lambda: box.clean and box.commits[count:] == ['开饭' + text[2:]]))

    ready(20)
    count = len(box.commits)
    edit('right', '〔开放〕' + text[2:], first)
    box.leave()
    box.focus()
    check('focus loss closes the menu and cancels revision', not box.tap('space') and box.clean and len(box.commits) == count)


def revise():
    (RIME / 'dicts').mkdir(parents=True, exist_ok=True)
    (RIME / 'dicts/test.dict.yaml').write_text(WORDS)
    box = Box()

    def ready():
        box.talk('zh')
        text = box.answer()
        pump(seconds=.2)                 # the words follow the sentence
        return text

    ready()
    box.tap('esc')
    text = ready()
    taken = box.tap('right')
    pump(seconds=.1)
    check('right marks the first word', taken and box.status.startswith('〔' + text[:2] + '〕') and len(box.candidates) == 2,
          status=box.status, got=box.candidates)
    box.tap('right')
    pump(seconds=.1)
    check('right again moves on', box.candidates == ['时间', '事件'], got=box.candidates)
    box.tap('two')
    pump(seconds=.1)
    check('a number replaces the word', '〔事件〕' in box.status and not box.commits, status=box.status)
    box.tap('up')
    pump(seconds=.1)
    back = '〔时间〕' in box.status
    box.tap('down')
    pump(seconds=.1)
    check('up and down do too', back and '〔事件〕' in box.status)
    box.tap('space')
    pump(seconds=.3)
    want = text.replace('时间', '事件')
    check('space commits the corrected sentence once', box.commits == [want] and box.clean, got=box.commits)
    rows = pathlib.Path('/t/kept/recordings.tsv').read_text().splitlines()
    check('the correction is kept with the recording', rows[-1].split('\t')[2:] == ['accept', text, want], row=rows[-1])

    text = ready()
    box.tap('left')
    pump(seconds=.1)
    check('left starts from the last word', '〔五点〕' in box.status, status=box.status)
    box.tap('backspace')
    pump(seconds=.1)
    check('backspace drops a word', '〔〕' in box.status, status=box.status)
    box.tap('esc')
    pump(seconds=.1)
    check('esc returns to what was recognized', box.candidates == [text] and not box.status, got=box.candidates)
    box.tap('enter')
    pump(seconds=.3)
    check('which can still be committed', box.commits[1:] == [text])
    ready()
    for _ in range(12):
        box.tap('right')                 # past the end
    box.tap('esc')
    box.tap('esc')
    pump(seconds=.3)
    check('esc twice leaves nothing', len(box.commits) == 2 and box.clean)
    ready()
    other = Box(focus=False)
    box.tap('right')
    box.leave()
    other.focus()
    other.tap('space')
    pump(seconds=.5)
    check('moving away while choosing leaks nothing', len(box.commits) == 2 and not other.commits and other.clean)


def focus(moves='switch close'):
    works(Box(), 'first sentence')

    def moment(stage, move):
        a, b = Box(), Box(focus=False)
        a.press()
        assert pump(lambda: a.status, 8)
        player = play('zh')
        if stage == 'recording':
            pump(seconds=1.5)
        else:
            pump(lambda: player.poll() is not None, 20)
            if stage == 'recognizing':
                freeze()
            a.release()
            if stage == 'candidate':
                assert a.answer()
        (a.leave if move == 'switch' else a.close)()
        b.focus()
        if stage == 'recognizing':
            thaw()
        taken = b.tap('space')
        pump(seconds=1.2)
        player.kill()
        good = not a.commits and not b.commits and b.clean and not taken and not recording()
        b.leave()
        pump(seconds=.1)
        return good

    for stage, times in (('recording', 3), ('recognizing', 12), ('candidate', 3)):
        for move in moves.split():
            good = sum(moment(stage, move) for _ in range(times))
            check(f'{move} while {stage}: nothing leaks', good == times, good=f'{good}/{times}')
    secret = Box(caps=PASSWORD)
    secret.press()
    pump(seconds=1)
    check('password box: microphone stays closed', not recording() and secret.clean)
    secret.release()
    secret.leave()
    box = Box()
    works(box, 'next sentence')
    box.leave()
    pump(seconds=.2)
    box.focus()
    works(box, 'same box after coming back')


def failure():
    box = Box()
    check('no core before the first use', core() is None)

    def kill():
        os.kill(core(), signal.SIGKILL)

    def once():
        box.talk('zh')
        text = box.answer()
        box.tap('esc')
        pump(seconds=.2)
        return letters(text)

    cold = [once()]                      # spoken while the model is still loading
    warm = [once() for _ in range(5)]
    for _ in range(4):
        kill()
        pump(seconds=.5)
        cold.append(once())
    # How the model hears the very first syllables varies; whether they are there does not.
    whole = {(len(text), text[2:]) for text in warm}
    check('nothing is lost while the model loads', {(len(text), text[2:]) for text in cold} <= whole, cold=cold, warm=warm)
    kill()
    pump(seconds=.5)
    check('core dies while idle: no effect', box.clean and not box.commits)
    works(box, 'core comes back')
    count = len(box.commits)
    box.press()
    pump(lambda: box.status, 8)
    player = play('zh')
    pump(seconds=1)
    kill()
    check('core dies while recording: said so', pump(lambda: '退出' in box.status, 2))
    box.release()
    player.wait()
    check('the message cannot be confirmed', not box.candidates and len(box.commits) == count)
    box.tap('space')
    pump(seconds=.3)
    check('and goes away', box.clean and len(box.commits) == count)
    works(box, 'core comes back')
    count = len(box.commits)
    box.press()
    pump(lambda: box.status, 8)
    player = play('zh')
    player.wait()
    freeze()
    box.release()
    kill()
    pump(seconds=2)
    check('core dies while recognizing: nothing is replayed', len(box.commits) == count and not box.candidates)
    works(box, 'core comes back')
    count = len(box.commits)
    subprocess.run(['pactl', 'unload-module', 'module-null-sink'], check=True)
    box.tap('esc')
    box.press()
    pump(seconds=1.5)
    box.release()
    pump(seconds=1)
    check('no microphone: no text, input method alive', len(box.commits) == count and input_method())


def rime():
    box = Box()
    if input_method() != 'rime':
        box.tap('space', CTRL)
        assert pump(lambda: input_method() == 'rime', 5)
    for _ in range(60):                  # first deployment of the schema
        box.type('n')
        if pump(lambda: box.candidates, .5):
            break
    box.tap('esc')
    works(box, 'speech with rime active')
    box.type('nihao')
    pump(seconds=.6)                     # candidates are redrawn after every letter
    shown = list(box.candidates)
    box.press()
    pump(seconds=.8)
    check('unfinished pinyin is left alone', box.candidates == shown and shown and not recording(), same=box.candidates == shown,
          shown=len(shown), mic=recording(), status=box.status)
    box.release()
    count = len(box.commits)
    box.tap('space')
    pump(seconds=.3)
    check('and can still be committed', box.commits[count:] == ['你好'], got=len(box.commits) - count)
    count = len(box.commits)
    box.type('bangwocheckyixia')
    pump(seconds=.6)
    box.tap('space')
    pump(seconds=.4)
    check('mixed typing', box.commits[count:] == ['帮我 check 一下'])
    states = []
    for key in ('shift_l', 'shift_l', 'shift_r', 'shift_r'):
        box.key(key)
        box.key(key, SHIFT, True)
        pump(seconds=.25)
        states.append(input_method())
    check('shift keys still switch', states == ['keyboard-us', 'rime'] * 2, states=states)


def speed():
    """Release to candidate, in ms, as the application sees it. Run alone on an idle machine."""
    def measure(name, wav, times, early=0.0):
        took = []
        for _ in range(times + 1):
            box.seen.clear()
            released = box.talk(wav, early=early)
            assert box.answer(), 'no result'
            took.append(next(at for at, _, count in box.seen if count and at > released) - released)
            box.tap('esc')
            pump(seconds=.3)
        took = sorted(round(t * 1000) for t in took[1:])     # the first one only warms up
        p95 = took[-(-95 * len(took) // 100) - 1]
        print(f'{name}: n={len(took)} p50={took[len(took) // 2]} p95={p95} max={took[-1]}', flush=True)
        return took, p95

    box = Box()
    short = [measure(wav, wav, 10)[0] for wav in ('zh', 'en', 'yue')]
    every = sorted(sum(short, []))
    p95 = every[-(-95 * len(every) // 100) - 1]
    print(f'short sentences: n={len(every)} p50={every[len(every) // 2]} p95={p95} max={every[-1]}')
    with wave.open('/a/zh.wav') as f:
        samples = array.array('h', f.readframes(f.getnframes()))
        loud = max(samples) * .05
        end = max(i for i, v in enumerate(samples) if v > loud) / f.getframerate()
    measure('let go on the last sound', 'zh', 10, early=end)
    measure('long sentence', 'long', 5)
    check('p95 within 100 ms', p95 <= 100, p95=p95)
    rss = next(line.split()[1] for line in open(f'/proc/{core()}/status') if line.startswith('VmRSS'))
    print(f'core memory: {int(rss) // 1024} MiB')


wait_fcitx()
globals()[sys.argv[1]](*sys.argv[2:])
sys.exit(bool(failed))
