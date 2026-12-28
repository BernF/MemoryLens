# MemoryLens

[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Docker Compose](https://img.shields.io/badge/docker-compose-2496ED)
![Linux · FireWire](https://img.shields.io/badge/linux-FireWire%20%2F%20IEEE%201394-lightgrey)

**Find people, places and conversations in your family photos and videos.**

MemoryLens indexes your archive locally. Search by face, date, visual content or spoken
words, play the matching moments, and turn favorites into a film. For an existing library,
start with the [Mac library guide](docs/mac-library.md) and enable `MEMORYLENS_ARCHIVE_ONLY=true`
to hide capture controls.

Our goal is to make family archives easy to use on macOS and Windows, whether
the originals live on a local drive or an SMB share. See the
[product vision and five-phase roadmap](docs/ROADMAP.md) for the planned desktop
apps, standalone setup and family sharing.

MemoryLens builds on [MiniDV Archiver](https://github.com/tomek10861/MiniDV-Archiver). The full interface also supports FireWire capture,
lossless DV archiving, scene splitting and restoration.

![The dashboard: capture panel and status cards](docs/dashboard.png)

<table>
<tr>
<td width="50%"><img src="docs/timeline.png" alt="Timeline: year → month → scene"></td>
<td>

**What you get**

- 🎞️ **Lossless capture**: the raw DV bitstream is kept, compressed with zstd, and
  verified byte for byte
- ✂️ **Automatic scene split** on recording breaks, with date and time read from the tape
- 🗓️ **Timeline** by recording date, across all tapes
- 🧑‍🤝‍🧑 **People**: on-device face recognition, so naming a face finds every recording
  of that person
- 🎬 **Films about a person**, like the iPhone's Memories: their best moments over the
  years, cut to music, with dates
- 📷 **Photos, videos and DVDs** from a NAS share, on the same timeline and in the same
  face recognition
- 🧹 **Restore**: deinterlace, denoise, deblock, plus optional stabilisation and upscaling
- ⬇️ **Share**: a ~90 MB Messenger-ready MP4, a single video joined from many tapes, or a ZIP
- 🔍 **Search what's in the footage**: "a pond", "an old CRT monitor", "Italy" — plus who's in it,
  when and from what; collect the moments in an editing basket and export them as clips
- 🐳 **One `docker compose up`**: local services and an English web interface

</td>
</tr>
</table>

---

**Contents:** [What's new](#whats-new-december-2026) · [Features](#features) · [Quick start](#quick-start-docker) ·
[Requirements](#requirements) · [Configuration](#configuration) · [Usage](#usage) ·
[API](#api) · [FireWire notes](#camera-compatibility--firewire-notes) ·
[Development](#development)

## What's new (December 2026)

- **Settings → Libraries** lets you browse mounted folders, check connections, choose media types,
  exclude files or folders, preview changes and scan one library at a time.
- **Settings** lets you adjust library scans, face recognition and archive-only mode
  from a [local installation](docs/mac-library.md#local-settings).
- Use **Spoken words** to find approximate English phrases in videos. Combine a phrase with
  a person or date, then click a transcript excerpt to play the moment. The optional
  offline worker uses Whisper Large v3 Turbo with voice activity filtering disabled.
- In **Search**, combine groups of people. For example, selecting either parent
  in one group and either grandparent in another finds moments with someone from both.
  The same filters work in **Make a film**.
- **Face review** groups suggestions by person. Enable `MINIDV_FACES_PROTECT_NAMED=1`
  to approve changes to named people. Open a photo or video's details to name one
  appearance or ignore the remaining unnamed faces in that item.
- The **Films** section has its own gallery, custom titles and reusable settings. Choose up to
  15 minutes and adjust photo duration and the time before and after video clips.
- **Visual search** includes 173 tags, with more coverage of pets, horses, outdoor
  activities and sports. The analysis status reports video decoding problems.
- **Large libraries** load search results from the database, retry thumbnail requests
  and process thumbnail backlogs without repeatedly scanning the source folders.
- **English is the only supported interface language.** New films use English date
  captions. Basket exports now include `list.csv` with English headings and tag names.

## What's new (November 2026)

- 🔍 **[Search](#-search-whats-in-the-footage)**: an image-text model looks through every tape, video and photo in
  the background (its own CPU-capped service) and tags what's there; search by words or tags, kind of
  source, dates, and people who must or mustn't be in it.
- 🎞️ **Every camera and phone video gets a full-quality MP4** like the MiniDV ones (camcorder MPG / MTS in
  50p, native size), downloadable with **⬇ MP4** next to the untouched original.
- 🧺 **Editing basket**: keep the moments you'll cut a film from; export them as one ZIP of clips
  (original quality and frame rate) with a `list.csv` saying where each came from.

## What's new (October 2026)

- 🎬 **[Make a film](#-people-face-recognition-that-stays-on-your-machine) about a person**:
  picked by face, cut to the beat, dates at the bottom, music that ducks when someone talks.
  Free music by mood, a search of free music, or your own.
- 📀 **DVDs of old VHS tapes in 50p**: every field becomes a frame, so motion is as smooth
  as on the tape, at the native 720×576 with the right 4:3 shape (measured VMAF 97, was 93).
  Existing copies are re-encoded only when you ask.
- 🎞️ **Mixed films from the timeline stay 50p**, and MiniDV in them is no longer squeezed
  (4:3 was coming out 6 % too narrow); sound stays in sync across every piece.
- ⏯️ **Frame-by-frame stepping at the real frame rate** (1/50 s for MiniDV and DVD copies).
- 🗓️ **Scans and tape transfers are dated from their name or folder**, not from the day they
  were scanned; dates before 1990 in names count.
- 🧑‍🤝‍🧑 The detailed face pass samples by time, so 50p copies don't cost it twice as much.

## Features

### 🎞️ Capture: set it running and walk away

- **Works with any AV/C MiniDV camcorder or deck** through `dvgrab`. Transport is
  automatic (rewind, PLAY and STOP over AV/C), or fully manual for cameras whose AV/C
  stack misbehaves.
- **Smart end-of-tape detection.** It rides through blank stretches and signal loss,
  relaunching `dvgrab` and stitching the pieces back together losslessly. It stops
  shortly after the recorded material really ends.
- **Live preview**, with elapsed tape time and bytes captured while it runs.
- **Pipelined work.** Capture owns the FireWire port while splitting, compression and
  encoding run in a background queue, so you can start the next tape straight away.
  Processing shows per-scene progress and an ETA.
- **Camera clock timezone, per capture.** The DV recording date has no timezone, so you
  pick the zone the camera's clock was set to (for a holiday abroad, for example) and
  every `creation_time` comes out as the correct real moment.
- **Workspaces.** Keep several people's or families' tapes apart: each workspace has its
  own tapes, timeline, duplicates and people.

### 🔒 Archive: a master you can trust in 30 years

- **The raw DV is the master.** For each scene: `sha256` → `zstd` → `zstd -t` →
  stream-decompress → compare. The original `.dv` is deleted only after the `.dv.zst`
  reproduces it exactly.
- **Derivatives you can always regenerate**:
  - per-scene H.264/AAC proxies;
  - one continuous `tape.mp4`;
  - thumbnails;
  - rich per-scene JSON (timecode, VAUX recording date, interlacing, audio layout,
    dropped frames).
- **Files that remember where they came from.** MP4s carry `creation_time`, a title and
  a comment taken from the tape. *📅 Fix recording date* backfills these into older files.
- **`sha256sum -c tape.sha256`** verifies a whole tape folder end to end. The format is
  documented in [`docs/ARCHIVE_FORMAT.md`](docs/ARCHIVE_FORMAT.md).
- **The tape is treated as read-only.** The `RECORD` opcode is never sent.

### 🗓️ Browse: Photos-style, not folder-style

- **Timeline**: year → month → scene. Scenes from different tapes shot on the same day
  are interleaved by the actual time of recording.
- **Tapes**: an album grid, per-scene cards, in-page preview, and whole-tape playback
  with click-to-seek chapters.
- **List or grid view.** Tapping a tile opens a full-screen viewer with swipe and arrow
  keys.
- **Housekeeping from the UI**: rename tapes, set labels and recording dates, delete
  scenes or tapes. Slow operations run as background tasks.
- **Duplicates.** A quality scan fingerprints every scene and counts its decode errors.
  The *Duplicates* view groups the same recording across separate captures of one tape,
  marks the cleanest version, and offers *✓ Keep best in every group*. False matches can
  be dismissed with *✕ Not a duplicate*.

### 🧑‍🤝‍🧑 People: face recognition that stays on your machine

- **Name a face once, and that person's page lists every recording they appear in.**
  Buttons like **▶ 0:12–0:20** start playback at the exact moment they're on screen.
- **Edited the way you'd expect from a phone**:
  - naming someone with an existing name merges the two;
  - *⇄ Same person as…* merges by picking from a list;
  - **✕** on a face means "not this person";
  - you can hide strangers.
- **Protect named people.** Set `MINIDV_FACES_PROTECT_NAMED=1` in your private
  `.env` and recreate both the API and converter with the same setting.
  Look for **Named people protected** on the People page. Scans and regrouping
  leave named assignments intact. A scene containing a protected face is
  skipped when a new model would otherwise replace its detections.
  You can still move or remove faces manually.
- **Two passes.**
  1. A fast scan of new scenes (OpenCV YuNet + SFace). For each second of video it
     analyses the first frame that isn't blurred.
  2. A detailed pass goes back to every face it found, scores each view (frontal, sharp,
     large) and embeds the best few with ArcFace. It then regroups unprotected faces:
     - two faces in the same frame are never the same person;
     - profile or blurry faces join someone only when it's a clear match;
     - **your merges, removals and names are hard rules** that regrouping never breaks.
- **Polite to the machine it runs on.**
  - The scan runs nightly at 03:00 or on demand, one scan at a time.
  - It appears in *Tasks* with a progress bar and an ETA, and can be stopped.
  - It pauses while a capture or conversion runs, uses one core at idle priority, and
    resumes where it stopped.
  - On a 2017 quad-core i7 the fast pass runs at about 10× real time.
- **Scoped by workspace.** Faces from different workspaces are never matched against each
  other.

- **Organise people**:
  - put people in groups (Family, Friends, Neighbours, Others, or your own), even without a name;
  - filter the list by group;
  - **To confirm** groups suggested appearances by person. Open a name to
    preview faces and recordings. Use **✕** to exclude an appearance. You can
    undo exclusions in the same tab before saving.
  - **Yes** saves the exclusions and adds all remaining appearances to that
    person. Excluded appearances stay unnamed. If you exclude everything,
    choose **Save exclusions**. If the suggestions change during review,
    refresh and review them again before saving.
  - *⤧ Dissolve* breaks up a group of different people, and *🗑 Delete faces* removes statues and posters for good, one person or many at once.
- **A person's own timeline**: their faces on a date axis, scaled from the first to the last recording.
  - Tap a cluster to review, play or remove each face.
  - Fix a recording's date, or mark it *unknown* to keep it off every timeline.
- **Films** lists the current workspace’s films, newest first. Choose **Make a film** and select
  people, or start on a person’s profile to preselect them. The first person also keeps the film
  on their profile. Enter an optional title for the opening and end cards or leave it blank to use
  the selected names. **Duplicate settings** opens an editable draft. Creating it picks moments
  again and leaves the original film untouched.
- **🎬 Make a film** about a person, in the spirit of the iPhone's Memories:
  - choose about 1, 2, 3, 5, 10 or 15 minutes. Longer films can use extra photos and continue with the original sound after the music ends. Limited matches may give a shorter result.
  - it picks the moments where their face is seen best, spread over the whole period (or the years you choose), from MiniDV, videos and photos;
  - the cuts and cross-fades follow the music's beat, dates appear at the bottom, a title opens it and the music is credited at the end;
  - 4:3 tapes and vertical phone clips sit on a blurred copy of themselves instead of black bars; photos get a slow zoom;
  - the recordings keep their own sound, and the music ducks while somebody talks;
  - music: a built-in list of free tracks by mood (Kevin MacLeod, CC BY), a search of free music on Openverse (CC0 / CC BY), or your own files in `<storage>/music/own`;
  - every film is a different pick; keep several, swap the music, download or delete them.
  - Recordings open paused on the frame where the person appears, with ±1 / ±5 frame stepping (`,` / `.`).

### 🔍 Search what's in the footage

- **Describe it, or pick it.** *"a pond"*, *"an old CRT monitor and cables"*, *"children sledging"*, *"Italy"*,
  in English. Or choose from 173 tags grouped by subject, including family events,
  pets, sports, equestrian activities, travel and seasons — a click means *must have*, another *must not have*.
- **Narrow it down**: MiniDV / VHS-DVD / videos / photos, a period, people who must all be there, people who
  mustn't.
- **Results are moments**, not just files: *▶ 0:42–1:10* plays from there; ＋ puts it in the basket.
- **The editing basket** keeps what you picked (per workspace). *Export ZIP* cuts every moment a second wider
  on each side at its source's own size and frame rate, adds photos as the originals, and writes a
  `list.csv` (file, date, source, from/to, people, tags) for your editor.
- **How it works.** SigLIP2 (ViT-B/16, multilingual, ONNX, ~1.5 GB, downloaded once and checksum-checked)
  runs in the `vision` service on the CPU. Every 2 s of video it looks at a frame, but only analyses it
  when the picture changed; black, blown-out and flat frames are skipped. Vectors and tags live in
  `state/vision.db`. Changing the tag list re-tags from the stored vectors without decoding anything.
- **Visual analysis settings.** Set `MINIDV_VISION_AUTO=0` to serve searches without starting an
  indexing thread. Recreate the vision container after changing this flag. Automatic indexing
  waits `MINIDV_VISION_INTERVAL` seconds (default 86400) between passes. Unreadable files
  are retried on the next pass. Keep `MINIDV_MEDIA_REMOVE_MISSING=0` for removable shares.
  For faster indexing adjust `MINIDV_VISION_CPUS` and `MINIDV_VISION_THREADS` together.
- **Spoken words (optional).** Search approximate English phrases in imported library videos.
  Select people to require faces within ten seconds of the phrase, choose strict overlap for
  concurrent appearances, or allow faces anywhere in the video. A visible person may be a
  listener. Visual prompts and tags filter the video as a whole. Click a transcript excerpt
  to play it with a one-second lead-in. Recognition can produce false matches on quiet audio.
- **Offline speech setup.** Put `model.bin`, `config.json`, `preprocessor_config.json`,
  `tokenizer.json` and `vocabulary.json` from
  [faster-whisper Large v3 Turbo](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo/tree/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf)
  in `state/models/speech/` under the archive storage root. Mirror any read-only library
  mounts and exclusions from the API under the speech service in your local override.
  With the updated API running, use `docker compose --profile speech up -d --build --no-deps speech`.
  The network-isolated CPU worker uses INT8 with VAD disabled, reads the library catalog,
  and saves word timings and private transcripts in `state/speech.db`. Back it up like the
  archive. Completed files survive stops and restarts. Use `docker compose stop speech` to
  pause indexing. The default limits are one CPU and 3 GB (`MINIDV_SPEECH_CPUS`,
  `MINIDV_SPEECH_MEM`). Existing results remain searchable while the worker is stopped.
- **Archive tags.** Tag-specific thresholds in `vision_vocab.py` adjust the global defaults for
  subjects such as pets and sports. Screenshots and documents are searchable tags. They do not
  automatically exclude an item from films.
- **Decoding warnings.** Search reports the number of videos or scenes where FFmpeg emitted errors
  but returned usable frames. Some moments may be missing. A clean replacement clears its warning
  after reindexing. The vision database records affected IDs in `decode_warnings`.
- **Stage 2 ("distillate").** After every round the tags are re-decided with context, from the stored vectors
  in batches. A frame keeps a tag only if it beats what that tag is mistaken for
  (sunlit sand or a white wall for snow, a blurry lawn for rain, plus blurry / overexposed / dark pictures in
  general), and a weak hit only if another frame of the same scene, or a couple of frames of the same event
  (same tape and day, same album and day), agree. On this archive it dropped snow on beaches and most "rain"
  and "night" false alarms while keeping real beaches and snow.
- **Background-friendly.** The container is capped (`MINIDV_VISION_CPUS`, default 1.5 cores, and
  `MINIDV_VISION_MEM`), runs at idle priority, waits while a tape is captured or processed, and can be
  paused from the *Search* tab. It shows in *Tasks* with its progress.
- **Limits.** It recognises things, scenes and landscapes well, and famous landmarks; fine detail less so,
  and a country without anything characteristic in the picture not at all (tapes carry no GPS). Results
  are ranked by how well they match, so the best come first.

### 📷 Photos & videos from cameras and phones

- **Point it at a read-only folder or NAS share** (`MINIDV_MEDIA_DIRS`), and a *Photos & videos* tab shows it as albums (one per folder).
- **Dates** come from the EXIF date, or the video's own recording time (phone UTC is converted to local), or the file name (`IMG_20190704_123456`, `VID-20190704-WA0001`, Pixel names). The copy date is never used.
  - Files with no date at all get one from trustworthy file times or from the numbered photos next to them, marked as approximate; *📅 Album date* fills in the rest of an album.
  - **Scans and tape transfers** (a scanner in the EXIF, `Scan0001.jpg`, folders like *scans*, *VHS*, *negatives*) are dated from their name or folder, e.g. `Wedding 25.04.1987/`. Their own date is only when they were scanned, so without a date in the name they stay undated and say so. Dates before 1990 in names and folders count.
- **DVDs** (a `VIDEO_TS` folder, or the VOBs copied as they are) show up as one film per title, dated from the folder name. The browser copy is **50p**: each field of the interlaced VHS picture becomes a frame, nothing invented. Native 720×576 with its 4:3 shape, x264 CRF 17. Disc menus aren't indexed.
- **Long videos are split into scenes** (45 s – 5 min, cut where the picture changes) so they open at once; the whole original stays downloadable.
- **Screenshots, icons and program folders stay out.**
- **Viewing in the browser**: HEIC photos get a JPEG for display. Videos browsers can't play (camcorder MPG / MTS / M2TS, AVI, 3GP, WMV, HEVC…) get an MP4 copy made like the MiniDV ones: interlaced footage becomes one frame per field (50p), progressive keeps its own frame rate, native size and pixel aspect, x264 CRF 17. **⬇ MP4** downloads that copy under the original's name; **⬇ Original** the file as it is. Everything lands under `<storage>/media`; the originals are never touched.
- **On the timeline next to the tapes**, with a *MiniDV only* checkbox.
- Open **Details** from the photo or video viewer to correct the catalog date
  and review faces. Select a timestamp to play the matching part of a video.
  Assigning or correcting a face changes only that appearance, including all
  timestamps on its card.
- To name someone new in **Details**, click **Assign** on an unnamed face,
  select **+ New person**, click **Assign** again and enter a name.
  Only that appearance moves. The new name is immediately available for
  other faces. If the name already exists, select it from the list.
- **Ignore all unnamed** skips named faces and affects only the current item.
  You can also ignore a single unnamed appearance. Open **Ignored faces**
  to restore one or all as unnamed faces. While any remain ignored, scans
  skip replacing the face detections for that item.
- **Through the same face recognition**, so a person's page lists their tapes, photos and videos together.
- **Large imports.** The indexer processes queued thumbnails in batches of 500
  without scanning the folders between batches. After a restart, it resumes
  unfinished thumbnails first. New files and manual rescan requests wait for
  the next folder scan. Files still being copied are skipped.
  With `MINIDV_MEDIA_REMOVE_MISSING=0`, files that remain inaccessible after
  a read failure stay queued for a later pass while other files continue.

### 🧹 Restore & ⬇️ share

- **🧹 Restore** builds a cleaned-up MP4 **decoded from the DV master**, not the proxy:
  - `bwdif` deinterlace using the probed field order;
  - `atadenoise` and `deblock` (the whole chain is configurable);
  - optional **stabilisation** (2-pass `libvidstab`);
  - optional **higher resolution**: ffmpeg's `libplacebo` upscaler over Vulkan, which
    needs a GPU at `/dev/dri`.
- **⬇ FB** re-encodes a scene, a selection or a whole tape to a ~90 MB same-resolution MP4
  for Messenger or Facebook.
- **🎬 Build one video** from scenes picked across several tapes, straight from the
  timeline, either as a lossless join or restored from the masters.
- **🎬 A mixed film** from the timeline joins MiniDV, phone videos and photos: 50p when any
  of it is 50p, 4:3 pictures kept 4:3 (anamorphic pixels made square first), each piece's
  sound padded or cut to its picture so nothing drifts.
- **📦 ZIP** downloads a selection as separate files.
- **The master and the proxies are never modified.** Builds are temporary and pruned
  automatically.

### 🐳 Operations

- **Five containers, or one process.**
  - **`grabber`** handles FireWire.
  - **`converter`** handles processing, re-encodes and the face scan.
  - **`api`** serves HTTP/JSON.
  - **`vision`** looks through the pictures for *Search*, CPU-capped.
  - **`ui`** is an nginx front end.

  They coordinate through a small SQLite job store, so you can restart the api or move
  the converter to another box mid-capture. See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- **Crash-safe.** On restart, half-finished conversions are re-queued from the raw DV.
- **Dashboard**: server load (CPU, memory, swap), free space with an estimate of how many
  hours of DV still fit, and a camera status card.
- **Optional HTTP basic auth** for internet-facing setups. It's off by default, so a fresh
  clone just works on a LAN.

## Quick start (Docker)

For a private photo and video library on a Mac, follow the
[Mac setup guide](docs/mac-library.md) instead of the FireWire setup below.

```bash
git clone https://github.com/BernF/MemoryLens.git
cd MemoryLens
cp .env.example .env          # optional; e.g. MINIDV_ALLOW_FCP=0 for a Sony DCR-PC2E
sudo mkdir -p /srv/minidv
docker compose up -d --build
# UI on http://<host>:8088
```

Five containers share `/srv/minidv` (and its `state/jobs.db`):

| service | container | does |
|---|---|---|
| `grabber` | `privileged`, host `/dev` + `/sys` | owns FireWire, runs `dvgrab` |
| `converter` | — | scene split, zstd + byte-verify, proxies, re-encodes, quality scans, face recognition |
| `api` | `expose: 8080` (not published) | HTTP/JSON; reads the filesystem + job store |
| `vision` | `cpus: 1.5`, `mem_limit: 6g` | *Search*: analyses frames in the background, answers searches (`api` asks it at `:8091`) |
| `ui` | `nginx`, publishes `:8088` | serves `frontend/`, proxies `/api` → `api:8080` |

You can restart any one service without touching the others
(`docker compose restart api`).

Only `ui` publishes a port, and there is **no authentication by default**. Either keep
`:8088` behind a firewall on a trusted LAN, or turn on HTTP basic auth for an
internet-facing deployment (for example behind a Cloudflare Tunnel); see
[`docker/.htpasswd.example`](docker/.htpasswd.example).

`grabber` is `privileged` because the camera's `/dev/fw*` node is hot-plugged. It, the
api and the converter also mount the host's `/sys` read-only so `camera.info()` can
resolve the FireWire node.

### Other ways to run

```bash
sudo ./scripts/install.sh            # systemd, single process on :8080
sudo ./scripts/install.sh --split    # systemd, bare-metal grabber + converter + api + nginx
MINIDV_STORAGE=$HOME/minidv python3 -m minidv_archiver.server   # no install, single process
```

`scripts/install.sh` does the following:
- copies the app to `/opt/minidv-archive`;
- installs the udev rule (`systemd/99-minidv-firewire.rules`) and the systemd unit(s);
- starts them.

Configuration goes in `/etc/minidv-archive.env`. The systemd split units and the
bare-metal nginx config (`deploy/nginx-minidv.conf`) are the no-Docker equivalent of the
four containers.

## Requirements

The host is always **Linux with the `firewire_ohci` / `firewire_core` kernel stack** and
a working OHCI 1394 controller (`/dev/fw*`). You also need a MiniDV camcorder or deck
with a DV/i.LINK port, switched to **PLAYER / VCR** mode.

- **Docker** (recommended): Docker Engine + Compose. Everything ships in the image:
  - `dvgrab`, `ffmpeg`, `zstd`, `linux-firewire-utils`;
  - OpenCV, onnxruntime and the face models (~210 MB, checksum-verified at build time).
- **Bare-metal**: Python **3.11+** and these tools on `PATH`:

  ```bash
  sudo apt install dvgrab ffmpeg zstd linux-firewire-utils util-linux python3
  pip install ".[faces]"       # optional: People / face recognition
  ```

  The core uses only the Python standard library. Without the `faces` extra, the People
  view simply reports that face recognition isn't available.

## Configuration

Everything is set through environment variables: in `.env` with Docker, or in
`/etc/minidv-archive.env` with systemd. [`.env.example`](.env.example) has the full list
with defaults. The ones you're most likely to touch:

| Variable | Default | Meaning |
|---|---|---|
| `MEMORYLENS_LOCAL_SETTINGS` | `0` | Enable Settings only for an API published exclusively on loopback. Anyone with local access can change installation-wide preferences. |
| `MINIDV_MEDIA_AUTO` | `1` | Automatically scan the library. Manual rescans work when disabled. |
| `MEMORYLENS_ARCHIVE_ONLY` | `false` | Set to `true` and recreate the API container to open MemoryLens on Search and hide capture tools. The browser uses photo and video filters and skips camera and tape polling. Existing files, capture services and API access stay unchanged. |
| `MINIDV_STORAGE` | `/srv/minidv` | archive root (bind-mounted into every container) |
| `MINIDV_CAMERA_GUID` | *(auto)* | empty = first AV/C tape device on the bus; set a GUID if several are connected |
| `MINIDV_ALLOW_FCP` | `1` | `1` = drive transport over AV/C; `0` = manual PLAY/STOP on the camera |
| `MINIDV_MP4_PRESET` | `medium` | x264 preset for proxies (`veryfast` is ~4–6× quicker, larger files) |
| `MINIDV_DEFAULT_RECORDING_TZ` | `Europe/Warsaw` | the zone the camera's clock was set to, for turning the DV date into a real UTC `creation_time`; overridable per capture |
| `MINIDV_SHARE_MAX_MB` | `90` | target size for the "share" re-encode |
| `MINIDV_RESTORE_FILTERS` | `bwdif…,atadenoise,deblock…` | ffmpeg `-vf` chain for "restore" |
| `MINIDV_STABILIZE_SHAKINESS` / `_SMOOTHING` | `8` / `20` | vidstab strength for the *Stabilization* checkbox |
| `MINIDV_UPSCALE_FACTOR` / `_SCALER` | `2` / `ewa_lanczos4sharpest` | the *Higher resolution* checkbox |
| `MINIDV_FACES` | `1` | `0` turns face recognition off |
| `MINIDV_FACES_PROTECT_NAMED` | `0` | `1` keeps automatic scans from adding or removing faces on named people |
| `MINIDV_FACES_SCAN_AT` | `03:00` | daily scan of new scenes (local time); empty = manual only |
| `MINIDV_FACES_PERFORMANCE` | `0` | Set to `1` to keep the face scan worker at normal priority on Linux. Thread count and CPU limits are separate settings. |
| `MINIDV_FACES_THREADS` | `1` | CPU threads for the face scan (`2` is about twice as fast) |
| `MINIDV_FACES_CLUSTER` | `0.24` | how readily faces are grouped (lower = fewer split people, more mixed ones) |
| `MINIDV_MEDIA_DIRS` | *(empty)* | read-only photo/video folders for the *Photos & videos* tab (as the containers see them) |
| `MINIDV_VISION_CPUS` / `MINIDV_VISION_MEM` | `1.5` / `6g` | how much of the machine the *Search* analysis may take at most |
| `MINIDV_VISION_THREADS` | `2` | onnx threads per frame inside that cap |
| `MINIDV_VISION_STEP` / `MINIDV_VISION_MAX_GAP` | `2` / `10` | seconds between frames looked at / analysed at least this often even if the picture doesn't change |
| `MINIDV_VISION_TAG` | `0.100` | how similar a frame must be to a tag's description to get it |
| `MINIDV_VISION_TAG_STRONG` / `MINIDV_VISION_TAG_MARGIN` / `MINIDV_VISION_EVENT_SUPPORT` | `0.110` / `0.005` / `2` | stage 2: a hit this strong stands alone / how much it must beat its rivals by / how many frames of the same event must agree with a weaker one |
| `MINIDV_VIDEO_CRF` / `MINIDV_VIDEO_PRESET` / `MINIDV_VIDEO_PRESET_HD` | `17` / `slow` / `medium` | MP4 copies of camera, phone and DVD videos (the older names `MINIDV_DVD_CRF` / `_PRESET` still work). Existing copies are re-made only on request: `POST /api/media/<id>/reencode` for one, `POST /api/media/reencode-all` for all (parts and face times are kept) |
| `MINIDV_INDEX_INTERVAL` | `300` | seconds between background refreshes of the tape/scene index |
| `MINIDV_BIND` / `MINIDV_PORT` | `0.0.0.0` / `8080` | api HTTP listener (inside its container) |

## Usage

1. Insert the tape, switch the camera to **PLAYER / VCR**, and connect FireWire (mind the
   [cabling warning](#camera-compatibility--firewire-notes)).
2. Open the dashboard (`:8088` with Docker, `:8080` single-process). Optionally pick a
   **workspace** and the **camera clock's timezone**, then **New capture** → *Start*. The
   tape id is assigned automatically, for example `TAPE-0001`.
3. **Auto mode** (`MINIDV_ALLOW_FCP=1`): it rewinds and presses PLAY for you.
   **Manual mode**: wait for `WAITING FOR PLAY`, then press **PLAY** on the camera. When
   the material ends, press **STOP**, or let it stop itself after the blank-tail timeout.
4. The capture hands off to the background pipeline, so you can start the next tape
   whenever you like. Browse the results under **Tapes**, **Timeline** and **People**.
   Background work is listed under **Tasks**.

### CLI

```bash
python3 -m minidv_archiver.cli camera status        # AV/C transport + timecode
python3 -m minidv_archiver.cli camera play|stop     # only if MINIDV_ALLOW_FCP=1
python3 -m minidv_archiver.cli process take.dv --tape-id TAPE-0007   # ingest an existing .dv
python3 -m minidv_archiver.cli serve                # single process (capture + converter + api)
python3 -m minidv_archiver.cli grabber              # split: FireWire capture only
python3 -m minidv_archiver.cli converter            # split: background processing / re-encodes
python3 -m minidv_archiver.cli api                  # split: HTTP/JSON only
```

### Verifying / restoring a master

```bash
zstd -t 0001_*.dv.zst                       # integrity of the archive
zstd -dc 0001_*.dv.zst > recovered.dv       # exact raw DV back
sha256sum -c tape.sha256                    # every file in the tape folder
```

[`examples/demo-tape/`](examples/demo-tape/) holds a complete sample archive: one real
scene of about 6 s, ~20 MB. Copy it into `$MINIDV_STORAGE/tapes/` to see it in the
dashboard.

## API

JSON over HTTP, served by the `api` process (`nginx` proxies `/api` to it). Every list
endpoint accepts `?workspace=<name>` and defaults to `"default"`. Long jobs
(re-encodes, scene deletion, scans) return `202` and are polled by repeating the same
call until they report `QUEUED` → `RUNNING` → `READY`.

<details>
<summary><b>Endpoint reference</b></summary>

**`GET`**
`/api/status` · `/api/storage` · `/api/sysload` · `/api/jobs` · `/api/jobs/{id}` ·
`/api/workspaces` (`"default"` always first) ·
`/api/tapes` (from the index) · `/api/tapes/{id}` · `/api/tapes/{id}/scenes` ·
`/api/tapes/{id}/scenes/{scene_id}` ·
`/api/timeline` · `/api/timeline/{year}/{month}` · `/api/duplicates` ·
`/api/tapes/{id}/files/{name}` (archive files; `Range` for MP4; `?dl=1` forces download) ·
`/api/tapes/{id}/compressed/{token}.mp4|.zip` serves an on-demand build. `token` is
`TAPE`, `<scene_id>`, `<scene_id>-RES[-STAB][-UP]` (restore, +stabilize, +upscale), or
`SEL-<hash>[-FB|-RES[-STAB][-UP]|-ZIP]` ·
`/api/playlist/build/{token}.mp4|.zip` serves a cross-tape build ·
`/api/faces/status` (scan progress, scanned/total scenes) · `/api/persons` ·
`/api/persons/{id}` (faces + recordings with on-screen time ranges) ·
`/api/faces/thumb/{face_id}.jpg` · `/api/faces/suggestions` ·
`/api/media/status` · `/api/media/albums` · `/api/media/album?name=…` · `/api/media/{id}` ·
`/api/media/{id}/thumb.jpg|view|video|original`. `/api/timeline*` also takes `?source=dv|media` ·
`/api/memories` (workspace films) · `/api/persons/{id}/memories` (films about a person) · `/api/memories/{id}/file` (`?dl=1` downloads) ·
`/api/memories/{id}/poster` · `/api/music` (built-in, own and fetched tracks, by mood) ·
`/api/music/search?q=…` (free music on Openverse) · `/api/music/{id}/audio` (preview) ·
`/api/vision/status` · `/api/vision/tags` · `/api/vision/frame/{tape}/{scene}/{t}.jpg` ·
`/api/basket` · `/api/basket/export/{token}.zip`.

**`POST`**
`/api/capture/start` `{tape_id?, rewind?, duration?, manual_transport?, timezone?, workspace?}`:
`timezone` is an IANA zone for a tape filmed somewhere other than
`MINIDV_DEFAULT_RECORDING_TZ` ·
`/api/capture/stop` `{tape_id?}` ·
`/api/tape/{play,stop,rewind}` (409 unless `MINIDV_ALLOW_FCP=1`) ·
`/api/workspaces` `{name}` ·
`/api/tapes/{id}/scenes/{scene}/compress` `{restore?, stabilize?, upscale?}` ·
`/api/tapes/{id}/compress` `{scenes?, share?, restore?, stabilize?, upscale?, archive?}`:
no body means the whole tape; `archive: true` zips each selected scene separately ·
`/api/playlist/build` `{items: [{tape_id, scene_id}, …], title?, restore?, stabilize?, upscale?, archive?}`
joins scenes from several tapes, in order ·
`/api/tapes/{id}/rename` `{new_id}` ·
`/api/tapes/{id}/meta` `{label?, recording_date?}` ·
`/api/tapes/{id}/reprobe` `{force?}` (quality scan / fingerprint) ·
`/api/tapes/{id}/backfill-meta` `{force?}` (write `creation_time`/`date` onto MP4s) ·
`/api/tapes/{id}/scenes/delete` `{scenes: […]}` (runs in the background) ·
`/api/duplicates/dismiss` `{members: [{tape_id, scene_id}, …]}` ·
`/api/faces/scan` (409 if one is already running) · `/api/faces/scan/cancel` ·
`/api/persons/{id}` `{name?, hidden?}` (a name that already exists merges) ·
`/api/persons/{id}/merge` `{into}` ·
`/api/faces/tracks/{face_id}/move` `{person_id | null}` (`null` = "not this person") ·
`/api/persons/{id}` also takes `{group}` · `/api/persons/{id}/reject` `{other}` ("not <name>") ·
`/api/persons/dissolve` / `/api/persons/delete` `{ids: […]}` ·
`/api/tapes/{id}/scene-dates` `{dates: {scene_id: "YYYY-MM-DD" | "unknown" | ""}}` ·
`/api/media/rescan` · `/api/media/{id}/date` `{date, whole?}` · `/api/media/album/date` `{album, date}` ·
`/api/media/{id}/reencode` (a video's MP4 copy again with the current settings; parts and face times are kept) · `/api/media/reencode-all` ·
`/api/persons/{id}/memories` `{length: short|medium|long|5min|10min|15min, sources?, date_from?, date_to?, music?: <track id> | "auto:<mood>" | null}` ·
`/api/memories/{id}/music` `{music}` (same moments, other music) ·
`/api/vision/search` `{q?, speech?, people_groups?, people_mode?, tags?, not_tags?, kinds?: [dv|dvd|video|photo], date_from?, date_to?, with?: [person ids], without?, sort?: score|date}` ·
`/api/vision/pause` `{paused}` · `/api/basket` `{items: [{tape_id, scene_id, start, end}]}` ·
`/api/basket/remove` `{ids: […] | "all"}` · `/api/basket/export` (a ZIP of clips + `list.csv`).

**`DELETE`**
`/api/tapes/{id}` · `/api/memories/{id}` · `/api/jobs/{tape_id}` (clears a finished or errored job row; refuses
a running or already-archived one).

</details>

## Camera compatibility & FireWire notes

> **⚠ Cabling: a 6-pin ↔ 4-pin adapter can kill a port.** The 6-pin FireWire connector
> carries bus power (~8–30 V) and the 4-pin i.LINK one does not. A cheap or miswired
> adapter, or hot-plugging one, can push power into a port that was never meant to take
> it and **fry the camera's or the PC's FireWire connector**. That has happened to an old
> camcorder here.
>
> - **PC off** → plug the **6-pin** end into the PC first.
> - **Camera off** → plug the **4-pin** end into the camera.
> - Only then power both on. **Never hot-plug either end.**
> - Prefer a plain **4-pin ↔ 4-pin** cable when the PC card has a 4-pin port, or a
>   known-good adapter.

Most DV decks and camcorders work fine over AV/C. Some older i.LINK PHYs are marginal:
they drop off the bus, or reset it on FCP transactions. If you hit that:

- Set `MINIDV_ALLOW_FCP=0` and use manual PLAY/STOP.
- Power-cycle the camera (unplug its adapter for 30–60 s) to recover a stuck PHY. This
  can't be done in software.
- Keep the FireWire controller and any PCIe-to-PCI bridge out of runtime power
  management (`ATTR{power/control}="on"`). `systemd/99-minidv-firewire.rules` has an
  example for VIA VT6306 + ASMedia ASM1083.

The **Sony DCR-PC2E** is a worked example of all of the above; see
[`docs/FIREWIRE.md`](docs/FIREWIRE.md).

More docs: [architecture](docs/ARCHITECTURE.md) · [archive format](docs/ARCHIVE_FORMAT.md) ·
[DV metadata](docs/DV_METADATA.md) · [storage](docs/STORAGE.md).

## Development

```bash
python3 -m pip install -e ".[dev,faces]"
python3 -m pytest -q
```

The app drives `dvgrab`, `ffmpeg` and `zstd` as subprocesses. Face recognition is the
only part with Python dependencies (OpenCV, numpy, onnxruntime), and its tests skip
cleanly without them. After a code change, rebuild the image with
`docker compose up -d --build`.

The front end is plain JavaScript with no build step: `frontend/index.html`,
`frontend/app.js` and `frontend/i18n.js`, styled with vendored
TailAdmin CSS. After editing markup or classes, rebuild the CSS:

```bash
scripts/build-css.sh          # needs Node + npm; rewrites frontend/vendor/tailadmin.css
```

Third-party front-end assets and their licenses are listed in
[`frontend/vendor/README.md`](frontend/vendor/README.md).

## License

MIT; see [LICENSE](LICENSE).

Bundled and downloaded third-party pieces keep their own licenses:
- TailAdmin and Alpine.js: MIT;
- the OpenCV Zoo models YuNet and SFace: MIT / Apache-2.0;
- the ArcFace weights (insightface `buffalo_l`): **non-commercial research use only**.
  This is fine for a family archive; check it before any commercial use.
