#!/usr/bin/python3
"""Stands between the plugin and the core and notes message kinds with times. Never notes text."""
import subprocess, sys, threading, time
log = open('/t/spy.log', 'a', buffering=1)
child = subprocess.Popen(['/usr/lib/rime-flow/rime-flow-voice', *sys.argv[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def copy(source, sink):
    while line := source.readline():
        log.write(f'{time.monotonic()} {line.split(b"\t")[0].decode()}\n')
        sink.write(line)
        sink.flush()
    sink.close()
threading.Thread(target=copy, args=(child.stdout, sys.stdout.buffer), daemon=True).start()
copy(sys.stdin.buffer, child.stdin)
child.wait()
