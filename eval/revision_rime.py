"""Portable ctypes binding to librime through `rime_get_api`, for the revision experiments.

Unlike `eval/rime.py` (Weasel only, deprecated exports), this binding uses the RimeApi
table, so the same code drives Weasel's rime.dll on Windows and a librime.so built on Linux.
After every key it can read the whole context the way a candidate window does: current
page, highlighted row, preedit with its selection range, caret and pending commit.

Results from this binding are "real engine" results: librime and the schema's own Lua run,
but no application window draws anything.
"""
import ctypes as c
import os
import sys
from pathlib import Path

Bool = c.c_int
Sid = c.c_size_t


class Traits(c.Structure):
    _fields_ = [('data_size', c.c_int)] + [(n, c.c_char_p) for n in (
        'shared_data_dir', 'user_data_dir', 'distribution_name', 'distribution_code_name',
        'distribution_version', 'app_name')] + [
        ('modules', c.c_void_p), ('min_log_level', c.c_int), ('log_dir', c.c_char_p),
        ('prebuilt_data_dir', c.c_char_p), ('staging_dir', c.c_char_p)]


class Composition(c.Structure):
    _fields_ = [('length', c.c_int), ('cursor_pos', c.c_int), ('sel_start', c.c_int),
                ('sel_end', c.c_int), ('preedit', c.c_char_p)]


class Candidate(c.Structure):
    _fields_ = [('text', c.c_char_p), ('comment', c.c_char_p), ('reserved', c.c_void_p)]


class CandidateIterator(c.Structure):
    _fields_ = [('ptr', c.c_void_p), ('index', c.c_int), ('candidate', Candidate)]


class Menu(c.Structure):
    _fields_ = [('page_size', c.c_int), ('page_no', c.c_int), ('is_last_page', Bool),
                ('highlighted_candidate_index', c.c_int), ('num_candidates', c.c_int),
                ('candidates', c.POINTER(Candidate)), ('select_keys', c.c_char_p)]


class Context(c.Structure):
    _fields_ = [('data_size', c.c_int), ('composition', Composition), ('menu', Menu),
                ('commit_text_preview', c.c_char_p), ('select_labels', c.POINTER(c.c_char_p))]


class Commit(c.Structure):
    _fields_ = [('data_size', c.c_int), ('text', c.c_char_p)]


class Status(c.Structure):
    _fields_ = [('data_size', c.c_int), ('schema_id', c.c_char_p), ('schema_name', c.c_char_p)] + [
        (n, Bool) for n in ('is_disabled', 'is_composing', 'is_ascii_mode', 'is_full_shape',
                            'is_simplified', 'is_traditional', 'is_ascii_punct')]


def _fn(res, *args):
    return c.CFUNCTYPE(res, *args)


V = None
# Slots of RimeApi in librime 1.13.1, in declaration order. Unused slots keep a placeholder.
_API = [
    ('setup', _fn(V, c.POINTER(Traits))), ('set_notification_handler', c.c_void_p),
    ('initialize', _fn(V, c.POINTER(Traits))), ('finalize', _fn(V)),
    ('start_maintenance', _fn(Bool, Bool)), ('is_maintenance_mode', _fn(Bool)),
    ('join_maintenance_thread', _fn(V)), ('deployer_initialize', c.c_void_p),
    ('prebuild', c.c_void_p), ('deploy', c.c_void_p), ('deploy_schema', c.c_void_p),
    ('deploy_config_file', c.c_void_p), ('sync_user_data', c.c_void_p),
    ('create_session', _fn(Sid)), ('find_session', _fn(Bool, Sid)),
    ('destroy_session', _fn(Bool, Sid)), ('cleanup_stale_sessions', c.c_void_p),
    ('cleanup_all_sessions', c.c_void_p), ('process_key', _fn(Bool, Sid, c.c_int, c.c_int)),
    ('commit_composition', _fn(Bool, Sid)), ('clear_composition', _fn(V, Sid)),
    ('get_commit', _fn(Bool, Sid, c.POINTER(Commit))), ('free_commit', _fn(Bool, c.POINTER(Commit))),
    ('get_context', _fn(Bool, Sid, c.POINTER(Context))), ('free_context', _fn(Bool, c.POINTER(Context))),
    ('get_status', _fn(Bool, Sid, c.POINTER(Status))), ('free_status', _fn(Bool, c.POINTER(Status))),
    ('set_option', _fn(V, Sid, c.c_char_p, Bool)), ('get_option', _fn(Bool, Sid, c.c_char_p)),
    ('set_property', c.c_void_p), ('get_property', _fn(Bool, Sid, c.c_char_p, c.c_char_p, c.c_size_t)), ('get_schema_list', c.c_void_p),
    ('free_schema_list', c.c_void_p), ('get_current_schema', c.c_void_p),
    ('select_schema', _fn(Bool, Sid, c.c_char_p)),
] + [(f'config_{i}', c.c_void_p) for i in range(12)] + [
    ('simulate_key_sequence', _fn(Bool, Sid, c.c_char_p)),
    ('register_module', c.c_void_p), ('find_module', c.c_void_p), ('run_task', c.c_void_p),
    ('get_shared_data_dir', c.c_void_p), ('get_user_data_dir', c.c_void_p),
    ('get_sync_dir', c.c_void_p), ('get_user_id', c.c_void_p), ('get_user_data_sync_dir', c.c_void_p),
] + [(f'config2_{i}', c.c_void_p) for i in range(13)] + [
    ('get_input', _fn(c.c_char_p, Sid)), ('get_caret_pos', _fn(c.c_size_t, Sid)),
    ('select_candidate', _fn(Bool, Sid, c.c_size_t)), ('get_version', _fn(c.c_char_p)),
    ('set_caret_pos', _fn(V, Sid, c.c_size_t)),
    ('select_candidate_on_current_page', _fn(Bool, Sid, c.c_size_t)),
    ('candidate_list_begin', _fn(Bool, Sid, c.POINTER(CandidateIterator))),
    ('candidate_list_next', _fn(Bool, c.POINTER(CandidateIterator))),
    ('candidate_list_end', _fn(V, c.POINTER(CandidateIterator))), ('user_config_open', c.c_void_p),
    ('candidate_list_from_index', c.c_void_p), ('get_prebuilt_data_dir', c.c_void_p),
    ('get_staging_dir', c.c_void_p), ('commit_proto', c.c_void_p), ('context_proto', c.c_void_p),
    ('status_proto', c.c_void_p), ('get_state_label', c.c_void_p),
    ('delete_candidate', c.c_void_p), ('delete_candidate_on_current_page', c.c_void_p),
    ('get_state_label_abbreviated', c.c_void_p), ('set_input', _fn(Bool, Sid, c.c_char_p)),
] + [(f'dir_s_{i}', c.c_void_p) for i in range(5)] + [
    ('highlight_candidate', _fn(Bool, Sid, c.c_size_t)),
    ('highlight_candidate_on_current_page', _fn(Bool, Sid, c.c_size_t)),
    ('change_page', _fn(Bool, Sid, Bool)),
]


class Api(c.Structure):
    _fields_ = [('data_size', c.c_int)] + _API


SHIFT, CONTROL, ALT, RELEASE = 1, 4, 8, 1 << 30
KEYS = {'space': 0x20, 'BackSpace': 0xff08, 'Tab': 0xff09, 'Return': 0xff0d, 'Escape': 0xff1b,
        'Home': 0xff50, 'Left': 0xff51, 'Up': 0xff52, 'Right': 0xff53, 'Down': 0xff54,
        'Page_Up': 0xff55, 'Page_Down': 0xff56, 'End': 0xff57, 'Delete': 0xffff,
        'minus': 0x2d, 'equal': 0x3d, 'comma': 0x2c, 'period': 0x2e, 'grave': 0x60,
        'bracketleft': 0x5b, 'bracketright': 0x5d, 'apostrophe': 0x27, 'semicolon': 0x3b}
MASKS = {'Shift': SHIFT, 'Control': CONTROL, 'Alt': ALT}


def parse_key(name):
    """'Control+r' -> (keycode, mask). A single character stands for itself."""
    *mods, key = name.split('+') if name != '+' else ['+']
    mask = 0
    for m in mods:
        mask |= MASKS[m]
    code = KEYS.get(key) or (ord(key) if len(key) == 1 else None)
    if code is None:
        raise ValueError(f'unknown key {name!r}')
    return code, mask


def default_library():
    if sys.platform == 'win32':
        return Path(r'C:\Program Files\Rime\weasel-0.17.4') / 'rime.dll'
    return Path(__file__).resolve().parents[1] / '.work/deps/rime/lib/librime.so'


def choice_labels(ctx):
    """Use the focus labels for picking, while traces retain actual commit strings."""
    rows = ctx.get('candidates', [])
    comments = ctx.get('comments', [])
    if comments and len(comments) == len(rows) and all(c.startswith('〔') and c.endswith('〕') for c in comments):
        return [c[1:-1] for c in comments]
    return rows


class Rime:
    """librime can be initialised once per process; run each configuration in its own process."""

    def __init__(self, library, user, shared=None, log_level=2, log_dir=None):
        library, user = Path(library).resolve(), Path(user).resolve()
        if sys.platform == 'win32':
            with os.add_dll_directory(str(library.parent)):
                self.lib = c.CDLL(str(library))
            shared = shared or library.parent / 'data'
        else:
            self.lib = c.CDLL(str(library))
            shared = shared or Path(__file__).resolve().parents[1] / '.work/deps/shared'
        self.lib.rime_get_api.restype = c.POINTER(Api)
        self.api = self.lib.rime_get_api().contents
        self._keep = [str(Path(shared).resolve()).encode(), str(user).encode(),
                      str(log_dir).encode() if log_dir else b'']
        self.traits = Traits(c.sizeof(Traits) - c.sizeof(c.c_int), self._keep[0], self._keep[1], b'Rime',
                             b'revision', b'1', b'rime.revision.eval', None, log_level, self._keep[2])
        self.api.setup(c.byref(self.traits))
        self.api.initialize(c.byref(self.traits))
        self.version = self.api.get_version().decode()

    def deploy(self):
        self.api.start_maintenance(1)
        self.api.join_maintenance_thread()

    def session(self, schema='wanxiang'):
        sid = self.api.create_session()
        if not sid or not self.api.select_schema(sid, schema.encode()):
            raise RuntimeError(f'cannot select {schema}')
        return sid

    def key(self, sid, name):
        code, mask = parse_key(name) if isinstance(name, str) else (name, 0)
        return bool(self.api.process_key(sid, code, mask))

    def commit(self, sid):
        commit = Commit(c.sizeof(Commit) - c.sizeof(c.c_int), None)
        if not self.api.get_commit(sid, c.byref(commit)):
            return None
        try:
            return commit.text.decode('utf-8', 'replace')
        finally:
            self.api.free_commit(c.byref(commit))

    def candidates(self, sid, limit):
        it, out = CandidateIterator(), []
        if self.api.candidate_list_begin(sid, c.byref(it)):
            try:
                while len(out) < limit and self.api.candidate_list_next(c.byref(it)):
                    out.append(it.candidate.text.decode('utf-8', 'replace'))
            finally:
                self.api.candidate_list_end(c.byref(it))
        return out

    def context(self, sid):
        """What a candidate window would draw now, as plain data."""
        ctx = Context(c.sizeof(Context) - c.sizeof(c.c_int))
        if not self.api.get_context(sid, c.byref(ctx)):
            return None
        try:
            comp, menu = ctx.composition, ctx.menu
            preedit = (comp.preedit or b'').decode('utf-8', 'replace')
            raw = comp.preedit or b''

            def chars(n):  # byte offsets in the preedit -> character offsets
                return len(raw[:n].decode('utf-8', 'replace'))
            rows = [((menu.candidates[i].text or b'').decode('utf-8', 'replace'),
                     (menu.candidates[i].comment or b'').decode('utf-8', 'replace'))
                    for i in range(menu.num_candidates)]
            return {
                'input': (self.api.get_input(sid) or b'').decode('utf-8', 'replace'),
                'caret': self.api.get_caret_pos(sid),
                'preedit': preedit, 'cursor': chars(comp.cursor_pos),
                'sel': [chars(comp.sel_start), chars(comp.sel_end)],
                'page_no': menu.page_no, 'page_size': menu.page_size,
                'last_page': bool(menu.is_last_page),
                'highlighted': menu.highlighted_candidate_index,
                'candidates': [t for t, _ in rows], 'comments': [m for _, m in rows],
                'preview': (ctx.commit_text_preview or b'').decode('utf-8', 'replace'),
            }
        finally:
            self.api.free_context(c.byref(ctx))

    def option(self, sid, name, value=None):
        if value is not None:
            self.api.set_option(sid, name.encode(), int(value))
        return bool(self.api.get_option(sid, name.encode()))

    def property(self, sid, name, size=1 << 16):
        buf = c.create_string_buffer(size)
        if not self.api.get_property(sid, name.encode(), buf, size):
            return ''
        return buf.value.decode('utf-8', 'replace')

    def clear(self, sid):
        self.api.clear_composition(sid)

    def close(self, sid):
        self.api.destroy_session(sid)

    def finalize(self):
        self.api.finalize()
