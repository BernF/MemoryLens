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
