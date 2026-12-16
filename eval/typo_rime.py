"""Linux test layer: the ctypes binding of eval/rime.py for a librime.so built on Linux.

Same methods as eval/rime.py, so workspace.py and the typo scripts can drive either one.
Results from this binding are "real engine (Linux librime)", not Weasel and not a real app.
`lib` is the path of librime.so; `shared` the shared data directory (may be empty).
"""
import ctypes as c
from pathlib import Path

from rime import BACKSPACE, ESCAPE, RETURN, SPACE, Candidate, Commit, Iterator, Traits  # noqa: F401


NAMES = ['setup', 'set_notification_handler', 'initialize', 'finalize', 'start_maintenance', 'is_maintenance_mode', 'join_maintenance_thread', 'deployer_initialize', 'prebuild', 'deploy', 'deploy_schema', 'deploy_config_file', 'sync_user_data', 'create_session', 'find_session', 'destroy_session', 'cleanup_stale_sessions', 'cleanup_all_sessions', 'process_key', 'commit_composition', 'clear_composition', 'get_commit', 'free_commit', 'get_context', 'free_context', 'get_status', 'free_status', 'set_option', 'get_option', 'set_property', 'get_property', 'get_schema_list', 'free_schema_list', 'get_current_schema', 'select_schema', 'schema_open', 'config_open', 'config_close', 'config_get_bool', 'config_get_int', 'config_get_double', 'config_get_string', 'config_get_cstring', 'config_update_signature', 'config_begin_map', 'config_next', 'config_end', 'simulate_key_sequence', 'register_module', 'find_module', 'run_task', 'get_shared_data_dir', 'get_user_data_dir', 'get_sync_dir', 'get_user_id', 'get_user_data_sync_dir', 'config_init', 'config_load_string', 'config_set_bool', 'config_set_int', 'config_set_double', 'config_set_string', 'config_get_item', 'config_set_item', 'config_clear', 'config_create_list', 'config_create_map', 'config_list_size', 'config_begin_list', 'get_input', 'get_caret_pos', 'select_candidate', 'get_version', 'set_caret_pos', 'select_candidate_on_current_page', 'candidate_list_begin', 'candidate_list_next', 'candidate_list_end', 'user_config_open', 'candidate_list_from_index', 'get_prebuilt_data_dir', 'get_staging_dir', 'commit_proto', 'context_proto', 'status_proto', 'get_state_label', 'delete_candidate', 'delete_candidate_on_current_page', 'get_state_label_abbreviated', 'set_input']  # RimeApi order, librime 1.13.1


class RimeLinux:
    def __init__(self, lib, root, shared=None, log_level=3, logs=None):
        lib, root = Path(lib).resolve(), Path(root).resolve()
        shared = Path(shared).resolve() if shared else root / '.shared'
        shared.mkdir(parents=True, exist_ok=True)
        lib_handle = c.CDLL(str(lib), mode=c.RTLD_GLOBAL)
        lib_handle.rime_get_api.restype = c.c_void_p
        base = lib_handle.rime_get_api()
        sid, B, P, S = c.c_size_t, c.c_int, c.c_void_p, c.c_char_p
        sigs = {  # name: (restype, argtypes); only what the scripts call
            'setup': (None, [P]), 'initialize': (None, [P]), 'finalize': (None, []),
            'start_maintenance': (B, [B]), 'join_maintenance_thread': (None, []),
            'create_session': (sid, []), 'destroy_session': (B, [sid]),
            'process_key': (B, [sid, c.c_int, c.c_int]), 'clear_composition': (None, [sid]),
            'commit_composition': (B, [sid]),
            'get_commit': (B, [sid, c.POINTER(Commit)]), 'free_commit': (B, [c.POINTER(Commit)]),
            'set_option': (None, [sid, S, B]), 'get_option': (B, [sid, S]),
            'select_schema': (B, [sid, S]), 'get_input': (S, [sid]), 'get_version': (S, []),
            'set_input': (B, [sid, S]),
            'candidate_list_begin': (B, [sid, c.POINTER(Iterator)]),
            'candidate_list_next': (B, [c.POINTER(Iterator)]),
            'candidate_list_end': (None, [c.POINTER(Iterator)]),
        }

        class Api:
            pass
        api = Api()
        for k, name in enumerate(NAMES):
            if name in sigs:
                res, argt = sigs[name]
                ptr = c.c_void_p.from_address(base + 8 + 8 * k).value
                setattr(api, name, c.CFUNCTYPE(res, *argt)(ptr))
        # The names eval/rime.py uses, so callers can treat both bindings alike.
        for old, new in (('RimeCreateSession', 'create_session'), ('RimeProcessKey', 'process_key'),
                         ('RimeGetCommit', 'get_commit'), ('RimeFreeCommit', 'free_commit'),
                         ('RimeSelectSchema', 'select_schema'), ('RimeDestroySession', 'destroy_session'),
                         ('RimeClearComposition', 'clear_composition'), ('RimeSetOption', 'set_option'),
                         ('RimeGetOption', 'get_option'), ('RimeCandidateListBegin', 'candidate_list_begin'),
                         ('RimeCandidateListNext', 'candidate_list_next'), ('RimeCandidateListEnd', 'candidate_list_end'),
                         ('RimeStartMaintenance', 'start_maintenance'), ('RimeGetInput', 'get_input'),
                         ('RimeJoinMaintenanceThread', 'join_maintenance_thread'), ('RimeSetup', 'setup'),
                         ('RimeInitialize', 'initialize'), ('RimeFinalize', 'finalize')):
            setattr(api, old, getattr(api, new))
        self.api = api
        logs = Path(logs).resolve() if logs else root / '.logs'
        logs.mkdir(parents=True, exist_ok=True)
        self._keep = [str(shared).encode(), str(root).encode(), str(logs).encode()]
        self.traits = Traits(c.sizeof(Traits) - 4, self._keep[0], self._keep[1], b'Rime',
                             b'RimeTypo', b'1', b'rime.typo.eval', None, log_level, self._keep[2])
        api.RimeSetup(c.cast(c.byref(self.traits), c.c_void_p))
        api.RimeInitialize(c.cast(c.byref(self.traits), c.c_void_p))

    def deploy(self):
        self.api.RimeStartMaintenance(1)
        self.api.RimeJoinMaintenanceThread()

    def session(self, schema='wanxiang'):
        sid = self.api.RimeCreateSession()
        if not sid or not self.api.RimeSelectSchema(sid, schema.encode()):
            raise RuntimeError(f'cannot select {schema}')
        return sid

    def key(self, sid, code):
        return self.api.RimeProcessKey(sid, code, 0)

    def candidates(self, sid, limit):
        it = Iterator()
        out = []
        if self.api.RimeCandidateListBegin(sid, c.byref(it)):
            while len(out) < limit and self.api.RimeCandidateListNext(c.byref(it)):
                out.append(it.candidate.text.decode('utf-8', 'replace'))
            self.api.RimeCandidateListEnd(c.byref(it))
        return out

    def set_input(self, sid, text):
        return self.api.set_input(sid, text.encode())

    def version(self):
        return self.api.get_version().decode()

    def input(self, sid):
        s = self.api.RimeGetInput(sid)
        return s.decode() if s else ''

    def commit(self, sid):
        commit = Commit(c.sizeof(Commit) - 4, None)
        if not self.api.RimeGetCommit(sid, c.byref(commit)):
            return None
        try:
            return commit.text.decode('utf-8', 'replace')
        finally:
            self.api.RimeFreeCommit(c.byref(commit))

    def clear(self, sid):
        self.api.RimeClearComposition(sid)

    def close(self, sid):
        self.api.RimeDestroySession(sid)

    def finalize(self):
        self.api.RimeFinalize()
