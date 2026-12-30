# MemoryLens product vision and roadmap

MemoryLens helps families find and share moments in the photos and videos they
already own. A family should be able to point the app at a folder, search for
the people in a scene or the words someone said, and turn those moments into a
film. The originals stay where the family put them. No subscription, cloud
storage or vendor account should be required.

## Where we are today

The [Docker installation](mac-library.md) provides a browser interface, local
face recognition, visual and spoken-word search, and filmmaking. It can index
folders mounted on the host. Development builds for Mac and Windows can open a local or
SMB library or connect to a trusted household host. Docker will remain a supported option for
an always-on home server.

## The first time someone opens MemoryLens

| Choice | What happens |
| --- | --- |
| **Choose a local folder** | Pick a folder on the computer or a removable drive. Preview what will be indexed and exclude private folders before importing. |
| **Connect a network folder** | Select an SMB share on a NAS or another computer, check the connection and choose which folders to include. |
| **Join a family library** | Pair with an existing MemoryLens server. Browse its catalog and stream media without mounting the share or copying the collection. |

A standalone installation can combine local and network folders. A shared
installation runs one catalog and one set of analysis workers. Desktop and
browser clients use the server API. Only the host opens the database files.

## What families should be able to count on

- **Originals stay untouched.** Index in place. Write thumbnails, conversions
  and films separately. Explain the effect of excluding an already indexed
  item. Discovery exclusions alone do not control who can see it.
- **Analysis stays local.** Run recognition on the owner's computer or home
  server. Explain model sizes before downloading them. Once models are
  installed, everyday use should work without internet access.
- **A disconnected drive is recoverable.** Keep the catalog, thumbnails,
  transcripts and analysis indexes on local storage by default. Keep cached
  search and browsing available on the host. Mark unavailable originals clearly
  and resume when they reconnect. A shared client still needs its server.
- **The collection can move.** Let owners choose where films and converted
  copies go, back up their catalog and reconnect originals on another machine.
  Explain which files a backup contains. A catalog backup alone cannot restore
  lost photos or videos.
- **Setup uses familiar controls.** A desktop user should be able to install,
  connect storage, understand progress and recover from a connection problem
  without a terminal, Docker or a configuration file.

## Roadmap

Work through these phases in order. Each linked issue owns its checklist and
completion criteria. Start with the storage work before building desktop clients.

### 1. [Make libraries portable](https://github.com/BernF/MemoryLens/issues/50)

Give each library a permanent ID and each item a path relative to that library.
For example, moving a library from a USB drive to a NAS changes its root while
`Holidays/Day 1.jpg` keeps the same identity. Reconnecting must preserve names,
face assignments, corrected dates, exclusions and analysis results. Provide a
backup and rollback path for existing catalogs.

### 2. [Connect macOS and Windows desktop apps](https://github.com/BernF/MemoryLens/issues/51)

Use the existing server to deliver the same search results, playback and film
jobs to both apps. Start with a Mac host and a Windows virtual machine on a
private connection. Verify that an edit made in one client appears in the other
without duplicating analysis. Keep wider sharing off until access controls exist.

### 3. [Run standalone with local and SMB folders](https://github.com/BernF/MemoryLens/issues/52)

Bundle the backend and media tools. Let someone add a folder, choose optional
analysis features and create a film on one computer. Make credentials, storage
usage, exclusions and recovery from a dropped connection understandable in the
app.

### 4. [Share a library with family](https://github.com/BernF/MemoryLens/issues/53)

Remember one library and ask for Viewer or Editor at launch. Viewers can
browse, search, download and make films. Editors can maintain the catalog.
Keep host administration private. Sharing on a trusted local network is
opt-in, with network editing disabled by default. Anyone who can reach an
editing-enabled address can choose Editor. No sign-in is required.

Track [authenticated remote sharing](https://github.com/BernF/MemoryLens/issues/103)
separately, including invitations, individual permissions and revocation.

### 5. [Publish portable desktop previews](https://github.com/BernF/MemoryLens/issues/54)

Start with v0.1.0 prerelease ZIPs for Apple Silicon Macs and ARM64 and x64
Windows PCs. Keep data separate from the app so replacing the extracted
files preserves the catalog. Provide checksums, unsigned launch guidance,
automatic backups before schema changes and manual recovery instructions.
Clear redistribution requirements before uploading any binaries.

Defer installers, signing, notarization, automatic updates and guided migration
until families have had time to try the portable workflow.
