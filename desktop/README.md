# MemoryLens desktop

The Tauri shell owns the connection screen. The host serves the shared
interface and handles all media, queries and jobs. Keep the client free of
database dependencies, NAS mounts, analysis workers and native privileges
for server content.

With stable Rust and the [Tauri platform prerequisites](https://v2.tauri.app/start/prerequisites/)
installed, run `cargo run --locked` from this directory. No JavaScript package
manager or Docker installation is required on the client. The build embeds
only the local shell in `ui/`. Server images exclude the desktop directory.
