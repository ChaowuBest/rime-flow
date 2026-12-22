"""Generate the English reference utterance without capturing a user microphone."""

import ctypes as c
from pathlib import Path
import subprocess
import sys

import espeakng_loader


library = c.CDLL(str(espeakng_loader.get_library_path()))
root = Path(espeakng_loader.get_data_path()).parent
rate = library.espeak_Initialize(2, 0, str(root).encode(), 0)  # synchronous, no playback
samples = bytearray()


@c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
def collect(buf, size, _events):
    if buf and size:
        samples.extend(c.string_at(buf, size * 2))
    return 0


library.espeak_SetSynthCallback(collect)
# The last two are pointers passed on the stack. Undeclared, ctypes writes a 32-bit 0 there and
# leaves the upper half as it was, so eSpeak may write through a garbage address.
library.espeak_Synth.argtypes = [c.c_char_p, c.c_size_t, c.c_uint, c.c_int, c.c_uint, c.c_uint,
                                 c.c_void_p, c.c_void_p]
library.espeak_SetVoiceByName.argtypes = [c.c_char_p]
for output, voice, phrase in [('tail.pcm', b'en', b'Hello world. This is a keyboard test.'),
                              ('sample.pcm', b'en-us', b'Please open the window.')]:
    samples.clear()
    if (rate <= 0 or library.espeak_SetVoiceByName(voice) != 0
            or library.espeak_SetParameter(1, 175, 0) != 0
            or library.espeak_Synth(phrase, len(phrase) + 1, 0, 1, 0, 1, 0, 0) != 0
            or library.espeak_Synchronize() != 0 or not samples):
        raise SystemExit('Cannot produce synthetic speech fixture')
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ac', '1', '-ar', str(rate),
                    '-i', 'pipe:', '-ar', '16000', '-f', 's16le', Path(sys.argv[1]) / output],
                   input=samples, check=True)
