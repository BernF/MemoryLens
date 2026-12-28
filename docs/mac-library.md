# Private photo and video library on a Mac

Use Docker Desktop with a recent Docker Compose release that supports
`!override`. This setup runs the API and converter for an existing media
collection. The original FireWire and GPU examples remain available separately.

## Set up a fresh checkout

From the repository root, create the private files. The `-n` option leaves
existing files alone. If you have an override already, review it before
combining settings. Keep only one active override. If both
`compose.override.yml` and `compose.override.yaml` exist, Compose may select
the other file.

```sh
cp -n .env.example .env
cp -n compose.mac.yaml.example compose.override.yaml
mkdir -p archive local
```

In `.env`, uncomment `PHOTO_PATH` and `VIDEO_PATH` and set each to an existing
folder on the Mac. Use absolute paths and quote paths containing spaces.
The containers see the folders as `/photos` and `/videos`, both read-only.
Keep the originals outside the checkout.

The writable catalog, thumbnails and generated media go in `./archive`.
To choose another location, set `ARCHIVE_PATH` to an existing directory
outside the checkout. Keep it separate from both media folders.
The container path stays `/srv/minidv`.

Check that both source folders are mounted and accessible in Docker Desktop.
Run these commands from the repository root, without `-f`, so Compose loads
the local override automatically.

```sh
docker compose config --services
docker compose up -d --build
```

The service list should contain only `api` and `converter`. Open
[the local library](http://127.0.0.1:8088) in a browser on the Mac.

## Local settings

For a single-user Mac deployment, publish the API only on `127.0.0.1` and
set `MEMORYLENS_LOCAL_SETTINGS=1` in your private environment. Recreate the API
and converter with the updated code. Open [Settings](http://127.0.0.1:8088/#settings)
to adjust the interface, scan interval, missing-file cleanup and face settings.

This is an installation-wide control panel without user accounts. Leave it disabled
on shared hosts and behind proxies. The local hostname check alone cannot restrict
network access. Disable it before making the API accessible to other users.

- **Save changes** stores overrides in the catalog database. Environment values
  remain the defaults. **Restore defaults** previews those values until you save.
  Hiding the panel does not clear saved overrides.
- Archive-only mode reloads the page. Other tabs pick up the new mode on refresh.
  Library settings apply to the next pass. Changing the interval can make a scan
  due immediately. Restarting the converter respects the previous completion time.
- A blank face scan time disables the daily schedule. Face settings cannot change
  while a face scan is queued or running. High-performance mode affects priority,
  not the container CPU limit.
- Analysis counts refresh every 15 seconds while Settings is open.

### Libraries

In **Settings → Libraries**, each configured Docker path has its own discovery rules.
Use **Check connection** to verify the container can list the root. An empty result
can indicate a disconnected share. This check does not verify every file.

1. Choose **Manage** to label or disable a library and select photos, videos or both.
2. **Browse folders** shows one level at a time. Click a folder name to open it.
   By default all folders qualify. **Include folder** limits imports to selected
   folders and their descendants. Remove the last selection to include all folders again.
   **Exclude** skips a folder tree or individual file. Exclusions take priority.
3. **Preview import** compares file sizes and timestamps with the catalog using
   the current draft. It walks the selected folders without decoding or importing
   media. Estimates can change as files settle. Skipped counts exclude pruned trees.
4. **Save library** stores rules in the private catalog for the next discovery pass.
   **Scan now** queues discovery for this library with saved settings. It preserves
   the regular schedule and never removes missing items. Processing of already
   queued items remains shared across libraries.

Disabling or excluding content keeps existing catalog items, faces and originals.
These filters do not restrict access to indexed media. Use Docker for host mounts
and access control. Nested roots and recognized empty bind mounts are locked.
Symlinks are skipped. Leave **Remove missing items** off for network shares.

## Network storage

If a share can disconnect or show only part of its contents, set
`MINIDV_MEDIA_REMOVE_MISSING=0` in your private `.env`. The indexer will
still discover new files and keep existing entries for missing files.
This also keeps entries for files you deliberately remove. The default
value of `1` allows automatic cleanup.

If a face scan cannot read a file or finish decoding a video, the next
scan will retry it. Once the share is available, use **Scan now** on the
People page to retry pending items.

## Optional visual search

The Mac example keeps the vision service in a separate profile. Apply the same
read-only mounts and exclusions to all three services before enabling the profile.
Set `COMPOSE_PROFILES=vision` and `LIBRARY_VISION_URL=http://vision:8091` in
the private .env file and recreate the services. This serves searches with
automatic analysis off. Set `LIBRARY_VISION_AUTO=1` only when ready to index
the library and recreate vision. This Mac override controls `MINIDV_VISION_AUTO`
inside the service. The default interval between passes is 24 hours.

## Keep local files private

- Keep personal settings in `.env` and `compose.override.yaml`. Leave the
  tracked examples generic.
- Put machine-specific scripts and notes under `local/`. Use `backups/`
  for local backup files and keep a separate backup outside the checkout.
- To exclude an existing folder, create an empty `local/empty/` directory,
  uncomment the `&excluded` mount in the private override, set its target
  to the folder inside the container and append `*excluded` to all active
  volume lists. For example, use
  `volumes: !override [*archive, *photos, *videos, *excluded]`.
  The empty directory masks that folder in each service.
- A local `exclusions.json` is ignored for use by personal scripts. The
  application does not read this file.

Git and Docker ignore these local files by default. Git ignore rules do
not remove tracked files or change earlier commits. Check `git diff --cached`
before publishing and avoid sharing resolved Compose output with private paths.
