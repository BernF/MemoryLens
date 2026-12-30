# MemoryLens desktop

The Tauri shell owns the connection screen. The host serves the shared
interface and handles all media, queries and jobs. Keep the client free of
database dependencies, NAS mounts, analysis workers and native privileges
for server content.

With stable Rust and the [Tauri platform prerequisites](https://v2.tauri.app/start/prerequisites/)
installed, run `cargo run --locked` from this directory. No JavaScript package
manager or Docker installation is required on the client. The build embeds
only the local shell in `ui/`. Server images exclude the desktop directory.

The development client accepts loopback HTTP addresses only. It requests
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
- Optionally set `MEMORYLENS_DESKTOP_DATES=1` to permit individual date edits
  on disposable development data. Otherwise date edits are denied.
- Run the host film worker for film creation. Desktop films use original
  sound. The desktop listener has no soundtrack download or remix endpoints.

Leave the port unset to disable the listener. Never publish either interface
to the LAN or the internet for this phase. The desktop listener trusts local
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
returns to the local connection screen and restarting the app reconnects to
the same development library.
