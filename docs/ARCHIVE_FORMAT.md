# Archive format

Each scene has an ID such as `NNNN_YYYY-MM-DD_HH-MM-SS` or `NNNN_UNKNOWN-DATE`
and three files with that ID as the base name.

- `.dv.zst` contains the compressed DV master.
- `.mp4` contains an H.264 viewing copy with AAC audio. Each detected audio track
  remains separate. For interlaced sources, `bwdif` produces one frame per field.
- `.json` contains [scene metadata](DV_METADATA.md).

`tape.json` preserves physical scene order. `tape.sha256` lists checksums,
`capture.log` records capture events and `thumbnails/` holds JPEG previews.

Before deleting the working DV file, the archiver calculates its SHA-256 digest,
compresses it with Zstandard, runs `zstd -t`, then streams the decompressed
archive through SHA-256 again. It removes the working copy only if the digests match.
