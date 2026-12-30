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
3. Case and Unicode variants appear under `verified_pairs` when both trees
   preserve the exact path components, independent file identities and matching
   contents. Aliases, unknown identities and collapsed names block confirmation.
   Missing, changed, inaccessible, ambiguous and virtual files block the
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

## Disconnection and recovery

Mapped catalogs always retain missing items. Discovery stages a complete
metadata pass before registering files. Missing expected items, empty scans,
changed originals or traversal errors stop the pass. Excluded items stay in
the catalog. An intentional deletion or edit also requires manual review.
This costs additional memory proportional to the number of files. Metadata
alone cannot detect replacement with the same size and timestamp.

Keep the same configured roots during a disconnection. Search, catalog data
and cached images use local storage. Uncached originals may be unavailable.
Check the mount, permissions and exact filenames from inside each worker.
Restore connectivity, use the library check and preview, then scan again.
Automatic discovery will also retry if enabled. Previously skipped face
scenes can be picked up on the next face scan. Never point the old mount
at an unrelated directory to clear an error.

For recovery after a failed rehearsal or relocation:

1. Stop all writers. Preserve the failed state separately for diagnosis.
2. Restore a matched snapshot of jobs.db, speech.db, vision.db, generated
   assets and configuration into a fresh private directory. Use SQLite
   backups, never mix in WAL or SHM files from another snapshot.
3. Check `PRAGMA integrity_check` on each restored database. Run the
   portability comparison with the matching mount configuration. Verify
   media and index fingerprints, baseline anomalies and rule revisions.
4. Start isolated readers first. Check cached browsing with disconnected
   originals, reconnect read-only mounts and check representative playback,
   search and exclusions before allowing writes. If anything differs,
   keep the previous installation intact and investigate.
