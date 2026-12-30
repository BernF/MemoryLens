"""Compare the frozen worker adapter with the pinned development dependency."""
from pathlib import Path
import sys

import numpy as np
from faster_whisper.audio import pad_or_trim

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
import array_audio

features = np.arange(30, dtype=np.float32).reshape(2, 3, 5)
for axis in (0, 1, 2, -1):
    for size in (1, features.shape[axis], 9):
        expected = pad_or_trim(features, size, axis=axis)
        actual = array_audio.pad_or_trim(features, size, axis=axis)
        np.testing.assert_array_equal(actual, expected, strict=True)
try:
    array_audio.decode_audio("unused")
except TypeError:
    pass
else:
    raise AssertionError("Unexpected decoder fallback")
print("Standalone speech padding and trimming match faster-whisper")
