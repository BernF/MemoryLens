# DV metadata and scene boundaries

After capture, `dvgrab -autosplit` looks for the new recording flag, backward
timecode jumps and gaps longer than one second in the raw stream. Scene numbers
follow tape order even when the camera clock was wrong.

A single-frame `dvgrab -timestamp` pass reads the recording date and time from
DV VAUX at the start of each scene. Missing or damaged dates become
`UNKNOWN-DATE`. The JSON includes frame counts, source discontinuities and
the standard, resolution, frame rate, aspect ratio, pixel format, audio and
initial timecode reported by `ffprobe`.

A `frame dropped` entry in the capture log indicates loss during capture.
Offline splitting also reports `source_discontinuities`, which can reflect
breaks in the recording or timecode on the tape itself.
