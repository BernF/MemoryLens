# Storage

Bind persistent storage to `/srv/minidv` in the containers. Keep source photo and
video libraries on separate read-only mounts. See the [library setup guide](mac-library.md).

| Directory | Contents |
|---|---|
| `state/` | Catalog, face assignments, analysis databases and model files |
| `media/` | Generated thumbnails and browser copies |
| `memories/` | Generated films |
| `tapes/` | Archived captures |
| `working/`, `failed/` | Incomplete captures and processing files |
| `logs/`, `tmp/` | Logs and temporary files |

The default capture threshold is 80 GiB of free space. The dashboard estimates
remaining DV capture time. Check that the expected volume is mounted before
starting a capture.

For recovery, stop services using the affected volume, check drive health and
unmount the filesystem before running filesystem repair tools. Inspect
`working/` for incomplete captures before resuming.
