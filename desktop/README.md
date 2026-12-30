# MemoryLens desktop

The Tauri shell owns the connection screen. The host serves the shared
interface and handles all media, queries and jobs. Keep the client free of
database dependencies, NAS mounts, analysis workers and native privileges
for server content.

With stable Rust and the [Tauri platform prerequisites](https://v2.tauri.app/start/prerequisites/)
installed, run `cargo run --locked` from this directory. No JavaScript package
manager or Docker installation is required on the client. The build embeds
only the local shell in `ui/`. Server images exclude the desktop directory.

The client accepts loopback and private IPv4 HTTP addresses with explicit ports. It requests
`/desktop/connect` in a sandboxed frame. The parent checks the exact frame,
origin, protocol version and library identifier before opening the shared
interface. The identifier guards against accidental switching. It does not
authenticate a server. Use only a trusted private desktop endpoint. A lost
connection reloads the interface and can discard unsaved changes. The client
never replays interrupted requests. Run `node tests/protocol.mjs` in this directory
to check the address and compatibility rules.

## Private development server

Use a separate development installation with read-only media and independent
databases. Keep automatic discovery and analysis off. The API can serve a
second, restricted listener alongside the existing administrator interface.
Configure the API service only, in a private Compose override.

- Set `MEMORYLENS_DESKTOP_PORT` to `8092` and publish **only**
  `127.0.0.1:8092:8092`. On a bare host bind the API to loopback.
- Generate a stable, unique `MEMORYLENS_DESKTOP_ID` for the installation with
  `python -c "import uuid; print(uuid.uuid4().hex)"`. Keep the ID in the override.
- Set `MEMORYLENS_DESKTOP_EDITOR=1` only to allow anyone with access to this
  listener to choose Editor. It defaults to Viewer only. The former dates-only
  flag does not grant broader editing rights.
- Run the host film worker for film creation. Desktop films use original
  sound. The desktop listener has no soundtrack download or remix endpoints.

Leave the port unset to disable the listener. Keep both Docker interfaces on loopback. The desktop listener trusts local
clients and allows film creation. The host and origin checks are not accounts
or access control for an untrusted network. In a VM use a private forward to
the desktop port only, preserving the same port number on both ends.

## Mac development build

Install Tauri CLI 2 using Cargo or add the Tauri CLI executable to PATH.
Run `./build-mac.sh` from this directory and open
`target/debug/bundle/macos/MemoryLens.app`. This is a local development
bundle. Signing and distribution are separate release work.

Connect to the private port, run a spoken-word search and open a timestamp.
If WebKit pauses at the match, press Play. Verify that changing the server
returns to the local connection screen and restarting the app offers a mode
choice for the remembered library.

## Windows development build

Use the native MSVC Rust toolchain for your Windows architecture, Visual
Studio C++ tools for that architecture, a Windows SDK and WebView2. Copy the
desktop source directory to a Windows filesystem, excluding target and gen.
Run `.\build-windows.ps1` from PowerShell. Open the executable it prints.

For private VM development, use a trusted tunnel restricted to the desktop
port. A local forward must listen on VM loopback and reach the **same**
loopback port on the host. For an existing SSH service with a restricted
forwarding key and verified host key, the command has this form.

```text
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8092:127.0.0.1:8092 user@private-host
```

Keep the forward running while connected. Enter `http://127.0.0.1:8092` in
the app. Do not forward the administrative interface. Stop the tunnel
when finished. This phase does not provide public or multi-user access.

## Verify a shared development library

Use an isolated host with a verified backup, read-only media mounts and
automatic indexing disabled. Start both clients against its private port.

1. Search for the same spoken phrase. Compare the results and thumbnails,
   open the same match, and check that playback advances from its timestamp.
2. With individual date edits enabled on the development host, record one
   item's original override, change it on one side and reopen details on the
   other. Restore the original override (clear it if originally unset) and
   verify both sides again.
3. Create one short photo film. Check that both galleries show the same job
   and can stream its finished file. Only the host should render it.
4. Once idle, stop the development API for at least 20 seconds. Check the
   retry message, restart the API and verify automatic reconnect. Repeat
   the search. Verify that no job was duplicated and compare catalog and
   analysis counts with the backup.

An optional read-only check uses Python 3.9+ on either machine. Run
`python tests/shared_library.py --speech "example" --film 1` with the same
matching phrase and finished film ID on each side. Omit the film option
to check search and playback alone. Matching digests compare the library,
top speech matches and initial byte ranges. The check also requires settings
to be denied. It cannot verify decoding, so still play the match in both apps.

## Personal service development builds

The normal build remains a client. The optional `personal` feature starts
a private child only on request. It serves the desktop interface on an
ephemeral loopback port and exits when its parent closes the input pipe.
It has a separate MemoryLens-Dev/Personal directory in local application
data. The API role starts without scanning or capture workers.

Build on each target OS in an isolated Python 3.13 environment with
PyInstaller 6.22.3, Pillow and tzdata installed. From `desktop/`, run
`python service/package.py MEDIA_TOOLS`, substituting the directory of
trusted self-contained ffmpeg and ffprobe executables for that platform.
The local renderer needs an FFmpeg build with libx264. Keep these tools
outside version control. The generated service under `dist/personal`
includes Python, the interface and the two media tools.

Run `python tests/service.py` and
`cargo test --locked --test child -- --ignored` to check the local package.
Build with `./build-mac.sh --personal` or `.\build-windows.ps1 -Personal`.
On Windows keep the executable and personal directory together in dist.
On macOS the application bundle contains both. Signing is deferred.

### Release requirement

These are private development packages. Do not upload or distribute them.
Before distributing installers, record exact tool versions, source and
checksums, build flags, dependencies and license notices for every target.
Review the [FFmpeg licensing guidance](https://ffmpeg.org/legal.html)
for the selected libx264 build and arrange corresponding source, patches
and reproducible build instructions for the shipped binaries. Verify the
distribution terms for all bundled components before signing a release.

Choose **Viewer** or **Editor** on each launch. The first launch of a
standalone build uses this computer. **Change library** lets you select
another host. Only the location and library identifier are remembered.
To switch during a session, choose **Change mode**. A browser opening
the restricted listener at its root gets the same choice when enabled.
Update the desktop client and the host together for this protocol.

Viewer can search, download and create films. Editor also controls dates,
people and film deletion. Local source and analysis controls belong to the
host app. A mode choice prevents accidents. Anyone who can reach an
editing-enabled listener can choose Editor without signing in.

### Share from a standalone host

From **Editor** on **This computer**, choose **Share** and select one private
IPv4 interface. Confirm that the address and network belong to a trusted LAN.
Virtual adapters and VPNs may also appear. Click **Start sharing** and keep
the app open. On another device, open the displayed address in a browser or
enter it under **Change library** in the desktop app.

Anyone on the selected subnet can browse, download originals and generate
films. HTTP is unencrypted and there is no login. Keep editing off unless
everyone on that network may also change the catalog and delete films.
Do not forward the port, share on guest networks or expose the admin API.
Choosing Editor on a client never grants the host's folder or analysis tools.

The host binds the selected interface on TCP port 8093 and checks the peer
subnet and requested host. **Stop sharing** disconnects clients. Changing
mode or exiting the host stops the listener. Sharing starts off on every
launch. Stop it before changing networks, even when both use the same
address range. Downloads already saved and queued films remain.

The hosting control is for the standalone app. Existing Docker deployments
keep their private listener. Run `python tests/network.py` in the packaging
environment for a loopback-only check with synthetic interface records.

### Add folders

Open **Library folders** in a personal library. Choose a local folder, a
removable drive folder or a connected SMB folder via the system picker.
Connect to network storage in Finder or File Explorer first. Let the OS
handle credentials. MemoryLens stores paths and exclusions locally.

Enter excluded paths relative to the selected folder, one per line, with
forward slashes. Preview before confirming. Selecting the same folder
again allows a new preview or a rescan. Exclusions affect discovery and
leave previously indexed items intact. Files modified within the last
two minutes are skipped while they settle. Reconnect the original source
if the scan detects missing or changed originals.

Run `python tests/folders.py` on a local package to exercise the flow with
synthetic folders. Separately verify any target network share, including
its disconnected state, before relying on it.

### Storage and conversion

Use **Library folders** to choose separate destinations for films and
playback copies. The catalog stays in local app data. The service creates
a dedicated subdirectory with a unique marker under each chosen folder.
Keep that marker in place. Existing copies keep their previous locations.

Importing thumbnails does not authorize video conversion. For each batch
of incompatible videos, review the count and estimated space before
selecting **Create playback copies** or **Skip batch**. The estimate uses
the greater of source size or a duration-based allowance for each item.
It is approximate because output bitrate varies with the footage.

If storage disconnects, reconnect it before resuming the approved batch.
Completed items stay recorded. Pending film renders wait for their selected
destination. Originals are never moved. Run `python tests/outputs.py` for
a local exercise using a generated video and a simulated drive replacement.

### Optional local analysis

For a personal build also install the runtime dependencies listed in
`service/requirements.txt` in the packaging environment. The libraries are
included in the executable distribution. Model weights are separate.

Open **Analysis** in a personal library to see the download size and
installation state for each feature. Choose **Download**, then **Run
analysis** after importing files. Downloads use HTTPS and fixed file sizes
and SHA-256 checksums. No media or search text is sent to model hosts.
The application can browse without downloading any models.

- Faces uses [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
  and [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface).
  Personal libraries use the first-pass matcher with named people protected.
  They omit the server's ArcFace refinement and reclustering pass. Benchmark
  a replacement against labeled samples before changing the recognition model.
- Visual search uses the same SigLIP 2 checkpoint as the host.
- Speech uses the Large v3 Turbo checkpoint listed in the main README.
  The worker runs offline after installation.

### Windows component setup

Windows previews require the [Microsoft Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
separately. In a personal library, open **Local analysis** as Editor and
choose **Set up** for a feature. Check the listed packages and size before
choosing **Download components**. Face recognition and visual search share
NumPy. Speech also needs CTranslate2. The app only requests missing packages.
Choose **Download** separately for the model, then **Run analysis**.
You can cancel setup and keep browsing. Without NumPy, films use default
timing when a soundtrack has no cached beat information.

Verified packages are stored in the personal library's `analysis-components`
directory. Reopening the library works offline. Missing or damaged downloads
require setup again. On Windows, append the path to this directory as the
second argument to both analysis_pack.py and recovery.py below. Use a
disposable development profile with all required components downloaded.

Run `python tests/analysis_pack.py MODEL_DIRECTORY` with just the two face
files and the vision and speech subdirectories to exercise all three engines
on a generated pattern with silence. This checks indexing, not accuracy.

### Pausing and reopening a library

Use **Pause analysis** to stop after the current work item. Choose **Resume**
in **Analysis** to continue. Closing the app stops the local service.
After a restart, check **Analysis** for unfinished work. Interrupted imports
and queued films can resume automatically. Reconnect the same output drive
before resuming a conversion. Only one service can own a personal catalog.

### Desktop workflow checks

Run these commands from the desktop directory with a local personal build
and the packaging environment active on each operating system.

- `python tests/recovery.py MODEL_DIRECTORY` checks exclusive access and
  reopening after a normal exit and a forced shutdown. Provide the two
  OpenCV face models at the top level of the directory.
- `python tests/standalone.py` creates six temporary photos and assigns
  synthetic face records in a disposable catalog. It checks naming, search,
  a disconnected film destination, restart, playback and original file hashes.
- `node tests/protocol.mjs` checks the shared library connection rules.

Before using a network library, check the picker with a connected share,
preview an excluded subfolder, then disconnect and reconnect the share.
Local folder simulations cannot verify operating system credentials or
network reconnect behavior. Use a disposable share for this check.

### Verify mode isolation before sharing real media

Run `python tests/standalone.py` with the packaged service. Its temporary
library starts with editing disabled. It checks simultaneous reads during
a date correction, denied Viewer edits, film creation without an Editor
grant, expired access after changing mode or restarting, and original hashes.

For a manual two-device check, use a disposable catalog containing only
generated files. Never enable sharing on a real library for this check.

1. On the host, choose Editor and verify the sharing control is off.
2. Select a trusted interface and start Viewer-only sharing. Open the address
   in a second browser and the desktop client. Confirm that both can search,
   play, download and make a film. Neither should offer catalog edits.
3. Stop sharing and confirm both clients lose access. Restart sharing with
   editing explicitly enabled. Open one Viewer and one Editor concurrently.
   Correct a sample date in Editor and refresh Viewer. Confirm the update
   without giving Viewer any editing controls.
4. Switch the host to Viewer and verify clients lose access. Reopen the app
   and confirm the location is remembered, the mode is requested again and
   sharing is off. Verify the source hashes and remove only the disposable
   fixture when finished.

### Portable preview versions

Use the desktop Cargo package version for preview releases. The Python
server package has its own version. For a new desktop version, update
`Cargo.toml`, refresh the desktop lockfile with Cargo and match the version
and visible window title in `tauri.conf.json`. From the repository root run
`python3 desktop/preview.py --tag v0.1.0` with the intended tag (Python 3.11+).
The command checks for mismatches and prints the prerelease metadata and
expected ZIP filenames. It does not create a tag or publish files.

### Replacing a standalone preview and recovering a catalog

Quit MemoryLens before replacing the application. Keep the same OS account and
replace the entire app or extracted folder, including its bundled service. Keep
the previous download until you have reopened the library. Do not put a catalog
or originals in the application folder.

The current personal data directory stays at
`~/Library/Application Support/MemoryLens-Dev/Personal` on macOS or
`%LOCALAPPDATA%\MemoryLens-Dev\Personal` on Windows. This preserves existing
development libraries. Search indexes, models, thumbnails and catalog data stay
there. Outputs can also be on separately chosen drives. Desktop connection
preferences are stored separately by the webview.

Before opening a pre-preview catalog or applying a changed schema, the host
saves a verified copy under `Personal/backups/<UTC time>-<id>/`. Allow room
for another copy of the databases. A failed backup blocks startup. Check free
space and write access before retrying. An unchanged schema needs no new copy.
Developers should increase `REVISION` in `service/upgrade.py` for incompatible
changes or data transformations, even when the SQL declarations stay the same.

To roll back on the same computer:

1. Quit the app and keep a separate copy of the entire Personal directory.
   Use the previous matching application build. Restoring loses catalog edits
   made after the snapshot.
2. Choose a completed backup for that library from before the upgrade.
   Ignore folders starting with `.partial-`. Confirm `personal.id` matches.
3. Move the current `jobs.db`, `vision.db`, `speech.db` and all their
   `-wal`, `-shm` and `-journal` files out of `Personal/state`. Move
   `Personal/catalog-schema.json` aside too. Keep other data in place.
4. Copy the saved databases together into `Personal/state`. Optional analysis
   databases may be absent. Copy the saved schema file into Personal if present.
   Reopen and verify your sources, names and dates before resuming work.

Snapshots contain private catalog data and library identity. They exclude
originals, models, thumbnails, generated files and webview preferences.
Back up originals, outputs and the whole closed library separately on another
drive. This procedure applies only to standalone libraries.
