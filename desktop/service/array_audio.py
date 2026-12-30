"""Array-only adapter for the standalone faster-whisper 1.2.1 worker.

MemoryLens decodes with the separate FFmpeg executable and supplies 16 kHz
NumPy samples. Only feature padding is needed from faster_whisper.audio.
"""
def decode_audio(*args, **kwargs):
    raise TypeError("Use MemoryLens speech.transcribe to decode with external FFmpeg")


def pad_or_trim(array, length=3000, *, axis=-1):
    import numpy as np
    size = array.shape[axis]
    if size == length:
        return array
    if size > length:
        slices = [slice(None)] * array.ndim
        slices[axis] = slice(length)
        return array[tuple(slices)]
    padding = [(0, 0)] * array.ndim
    padding[axis] = (0, length - size)
    return np.pad(array, padding)
