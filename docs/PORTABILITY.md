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

## Opt-in mapping

Stop writers and take a matched backup first. In an isolated copy, run
`python -m minidv_archiver.library_ids --apply` with the same mounted roots.
The command makes an additional verified backup of jobs.db, then assigns a
UUID to each root and an exact relative path to each original in side tables.
It leaves the media rows, legacy rule keys, analysis indexes and generated
clips intact. The legacy root remains a stable key for existing discovery rules.

Repeated runs verify the mappings and retain UUIDs. Missing ownership, changed
roots and nested roots stop the transaction. A mapping does not verify the
contents of a destination. Before relocation, `--undo` removes only these
tables and their maintenance triggers. Compare the assessment again.

## Offline relocation

The mapping tables opt the catalog into portable paths. Every worker must
have the same MINIDV_MEDIA_DIRS. Stop writers and take a matched snapshot.
Use a private maintenance container with the old configuration and both
originals and the new copy mounted read-only. Keep the destination outside
application storage. Preserve timestamps and filenames when copying.

1. Look up the library UUID with `SELECT id,root FROM media_roots` in jobs.db.
2. Run `python -m minidv_archiver.relink UUID /replacement`. This reads both
   copies in full. It may take hours. Keep the output private. Review the
   source, destination, count and all reported IDs. Additional destination
   files are outside this comparison and may be discovered later.
3. Missing, changed, inaccessible, ambiguous and virtual files block the
   operation. Never rename or discard a collision automatically. Restore
   access to the original before proceeding. An empty folder is insufficient.
4. Only after approval, repeat with `--confirm TOKEN` from the report.
   This makes a verified jobs.db backup, rechecks contents and settings
   and changes one binding in a transaction. Keep both trees quiescent.
5. Replace the old root in every service configuration and restart with the
   new read-only mount. Keep the original until verification is complete.
   For reversal, run the same preview and confirmation in the other direction
   before restoring the old configuration.

The command does not copy or delete originals. It requires an operator with
storage access. There is no remote mount or live path-editing endpoint.
