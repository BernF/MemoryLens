# Assess a library before moving it

Run the assessment in the Linux API container against an idle catalog or a
consistent snapshot. It uses read-only SQLite connections. It does not import
media, change paths, enqueue tasks or open media streams. A report contains
private paths, IDs and exclusion rules. Keep it outside the repository.

```sh
umask 077
docker compose exec -T api python -m minidv_archiver.portability > "$HOME/library-before.json"
```

Add `--check-files` to compare mounted names, sizes and timestamps. This can
take several minutes on a network share. Without the option no source folders
are traversed. The check cannot prove identical file content. An inaccessible
folder, a generated clip or a virtual DVD title requires separate review.

Review the proposed mapping by media ID, unresolved paths, case and Unicode
collisions, missing indexes and broken relationships. A collision is a warning
about a possible destination. Never merge records solely because their names
match after folding case. Fingerprints cover the recorded fields of the catalog
and the contents of the named index tables. Counts alone can miss swapped IDs.
Existing anomalies should be reviewed before making changes.

For comparisons, mount the first report read-only into the container and use
`--compare /private/library-before.json` with the same file-check option. The
report lists changed sections. Differences, unmappable paths and broken
relationships produce a nonzero exit code. Review file issues, conflicts and
unavailable optional indexes even when the exit code is zero.

## Rehearsal environment

- Use a separate Compose project, private storage directory, image tag, network
  and loopback port. Run API and vision only. Disable automatic vision, media
  scans, scheduled face recognition and missing-item removal.
- Snapshot jobs.db, speech.db and vision.db with SQLite's backup API while writers
  are idle. Check integrity and keep an untouched copy. Copy generated assets
  and models into independent storage. Never hard-link writable files.
- Mount originals read-only at the same container paths. Verify the project
  mounts before startup. Keep the production catalog completely unmounted.
- Compare reports before and after rehearsal. For rollback, stop development
  services and restore the matched database set and associated assets together.
  Changes in the sandbox have no automatic path back into production.
