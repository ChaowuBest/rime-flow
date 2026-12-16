"""Hold the shared benchmark mutex while timing, replaying in bulk or compiling.

Other local tasks take the same Windows mutex, so timings are not taken while they load the CPU.
As a command it runs the given program under the mutex: perf_lock.py -- cargo build --release
"""
import contextlib
import ctypes
import subprocess
import sys
import time

NAME = 'Local\\RimeMixedInputBench'
WAIT_OBJECT_0, WAIT_ABANDONED, WAIT_TIMEOUT = 0, 0x80, 0x102


@contextlib.contextmanager
def bench_lock(timeout_s=None, name=NAME):
    """Own the mutex in this thread for the block. Raises TimeoutError if it stays taken."""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.ReleaseMutex.argtypes = k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.CreateMutexW(None, False, name)
    if not handle:
        raise OSError(ctypes.get_last_error(), 'CreateMutexW failed')
    try:
        start = time.monotonic()
        wait = 0xFFFFFFFF if timeout_s is None else int(timeout_s * 1000)
        # An abandoned mutex is ours now; its last owner died without releasing it.
        state = k32.WaitForSingleObject(handle, wait)
        if state == WAIT_TIMEOUT:
            raise TimeoutError(f'{name} still taken after {timeout_s}s')
        if state not in (WAIT_OBJECT_0, WAIT_ABANDONED):
            raise OSError(ctypes.get_last_error(), 'WaitForSingleObject failed')
        waited = time.monotonic() - start
        if waited > 1:
            print(f'waited {waited:.0f}s for {name}', file=sys.stderr)
        try:
            yield
        finally:
            k32.ReleaseMutex(handle)
    finally:
        k32.CloseHandle(handle)


if __name__ == '__main__':
    argv = sys.argv[1:]
    if argv[:1] == ['--']:
        argv = argv[1:]
    if not argv:
        raise SystemExit(__doc__)
    with bench_lock():
        sys.exit(subprocess.call(argv))
