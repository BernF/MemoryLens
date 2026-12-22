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

## Keep local files private

- Keep personal settings in `.env` and `compose.override.yaml`. Leave the
  tracked examples generic.
- Put machine-specific scripts and notes under `local/`. Use `backups/`
  for local backup files and keep a separate backup outside the checkout.
- To exclude an existing folder, create an empty `local/empty/` directory,
  uncomment the `&excluded` mount in the private override, set its target
  to the folder inside the container and append `*excluded` to **both**
  volume lists. For example, use
  `volumes: !override [*archive, *photos, *videos, *excluded]`.
  The empty directory masks that folder in both services.
- A local `exclusions.json` is ignored for use by personal scripts. The
  application does not read this file.

Git and Docker ignore these local files by default. Git ignore rules do
not remove tracked files or change earlier commits. Check `git diff --cached`
before publishing and avoid sharing resolved Compose output with private paths.
