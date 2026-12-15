"""Minimal ctypes binding to a stock Weasel rime.dll for isolated, scripted evaluation."""
import ctypes as c
import os
from pathlib import Path


class Traits(c.Structure):
    _fields_ = [('size', c.c_int)] + [(n, c.c_char_p) for n in (
        'shared', 'user', 'distribution', 'code', 'version', 'app')] + [
        ('modules', c.c_void_p), ('level', c.c_int), ('logs', c.c_char_p),
        ('prebuilt', c.c_char_p), ('staging', c.c_char_p)]


class Commit(c.Structure):
    _fields_ = [('size', c.c_int), ('text', c.c_char_p)]


class Candidate(c.Structure):
    _fields_ = [('text', c.c_char_p), ('comment', c.c_char_p), ('reserved', c.c_void_p)]


class Iterator(c.Structure):
    _fields_ = [('ptr', c.c_void_p), ('index', c.c_int), ('candidate', Candidate)]


SPACE, ESCAPE, BACKSPACE, RETURN = 0x20, 0xff1b, 0xff08, 0xff0d


class Rime:
    """One process can initialise librime once; run each configuration in its own process."""

    def __init__(self, weasel, root, log_level=3):
        weasel, root = Path(weasel).resolve(), Path(root).resolve()
        with os.add_dll_directory(str(weasel)):
            api = c.CDLL(str(weasel / 'rime.dll'))
        sid = c.c_size_t
        api.RimeCreateSession.restype = sid
        api.RimeProcessKey.argtypes = [sid, c.c_int, c.c_int]
        api.RimeGetCommit.argtypes = [sid, c.POINTER(Commit)]
        api.RimeFreeCommit.argtypes = [c.POINTER(Commit)]
        api.RimeSelectSchema.argtypes = [sid, c.c_char_p]
        api.RimeDestroySession.argtypes = [sid]
        api.RimeClearComposition.argtypes = [sid]
        api.RimeCandidateListBegin.argtypes = [sid, c.POINTER(Iterator)]
        api.RimeCandidateListNext.argtypes = [c.POINTER(Iterator)]
        api.RimeCandidateListEnd.argtypes = [c.POINTER(Iterator)]
        api.RimeSetOption.argtypes = [sid, c.c_char_p, c.c_int]
        api.RimeGetOption.argtypes = [sid, c.c_char_p]
        api.RimeStartMaintenance.argtypes = [c.c_int]
        self.api = api
        self._keep = [str(weasel / 'data').encode(), str(root).encode()]
        self.traits = Traits(c.sizeof(Traits) - 4, self._keep[0], self._keep[1], b'Rime',
                             b'Weasel', b'1', b'rime.mixed.eval', None, log_level, self._keep[1])
        api.RimeSetup(c.byref(self.traits))
        api.RimeInitialize(c.byref(self.traits))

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
