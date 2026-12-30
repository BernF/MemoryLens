# Portable release workspace

Use a fresh, private output directory outside the checkout. Nothing here
uploads artifacts or grants redistribution clearance. Do not publish the
development services built with third-party FFmpeg downloads.

## External media programs

The standalone app exchanges paths, ordinary media files and raw samples
with separate FFmpeg and FFprobe processes. The app source retains its
MIT notice. The tools assembled here are GPL-2.0-or-later builds. Include
their own license, attribution and corresponding source with each release.
See [FFmpeg licensing](https://ffmpeg.org/legal.html) and
[the FFmpeg component list](https://ffmpeg.org/doxygen/trunk/md_LICENSE.html).

From an Apple Silicon Mac use Xcode command line tools, Bash, GNU Make,
pkgconf 2.3.0, Meson 1.8.5 and Ninja 1.13.0 on PATH. Windows targets also
use LLVM-MinGW 20261215 UCRT for macOS and NASM 2.16.03. Supply a new path
without spaces. Build each desired target separately.

```sh
bash desktop/release/media-tools.sh macos-arm64 ../tools-mac
bash desktop/release/media-tools.sh windows-arm64 ../tools-arm
bash desktop/release/media-tools.sh windows-x64 ../tools-x64
```

The script verifies the source archives before extraction. Each result
contains the standalone programs in `tools`, the build script, exact source
archives and licenses in `source`, and a SHA-256 inventory. The script in
the source directory can rebuild from the included archives without a
download. Keep the source ZIP as accessible as the application ZIP. Keep
the corresponding files available for every version still distributed.

The build includes x264 for encoding, dav1d for AV1 decoding and zlib for
PNG titles and captions. Network protocols are disabled. SMB originals
are reached through filesystem paths provided by the OS. Do not assume
all formats or optional filters from other FFmpeg builds are present.

## Service and models

The frozen speech worker uses predecoded arrays and word timestamps.
The separate tools decode audio. The worker needs neither PyAV nor the
Silero voice activity model. The build environment may still install PyAV
to satisfy faster-whisper package metadata. Review the adapter and packaging
exclusions whenever changing faster-whisper.

Keep analysis weights out of the ZIPs. The user chooses downloads from the
model hosts. Check the terms of each artifact before any future mirroring.

| Feature | Download and upstream reference |
| --- | --- |
| Face detection | [YuNet, MIT](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE) |
| Face recognition | [SFace, Apache 2.0](https://github.com/opencv/opencv_zoo/blob/main/models/face_recognition_sface/LICENSE) |
| Speech | [Converted Whisper Large v3 Turbo, MIT model card](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo/blob/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/README.md) |
| Visual search | [SigLIP2 conversion](https://huggingface.co/immich-app/ViT-B-16-SigLIP2__webli/tree/5f3fc29104ebcf51e9d893af57604badd51a3ea6). The conversion card does not declare a license. Keep external. |

The optional Docker refinement weights are excluded from desktop analysis.
Review actual binaries, native libraries, Python distribution metadata,
Rust crates and [frontend notices](../../frontend/vendor/README.md) for each
platform. Check that paths, logs, private data and development configuration
are absent. Archive the notices, build inputs and artifact hashes together.

To create the matching offline source ZIP run
`python3 desktop/release/media_source.py ../tools-mac macos-arm64 ../macos-arm64-source.zip`
using Python 3.11 or newer. Extract and run the command in BUILD.txt in the
extracted directory with the prerequisites above. BUILD-SHA256SUMS describes
the original build tree, with the source files under source/ and the two
executables under tools/. Recompilation with different toolchains can change
binary hashes.

## OpenCV and runtime review

Build the Apple Silicon image-only module with Python 3.13 from a new
`/private/tmp` directory. Run `bash /path/to/desktop/release/mac-opencv.sh`
there. Keep the resulting directory until packaging completes. Run
`desktop/service/package.py` with `PYTHONPATH` pointing to its `install`
subdirectory, using the regular packaging environment. The custom build
uses the OpenCV Python 5.1.0.95 source package, disables video I/O and
retains face inference and image operations. Collect OpenCV and bundled
third-party license files from the source tree, including codec and
numerical dependencies. The Windows packager excludes the optional OpenCV
FFmpeg plugin from the frozen output. No installed wheel is modified.

Run `python desktop/release/inventory.py desktop/dist/personal aarch64-apple-darwin ../review-mac`
with the packaging interpreter. For Windows use the corresponding Rust target
`aarch64-pc-windows-msvc` or `x86_64-pc-windows-msvc`. Use separate output
folders for each build. The inventory hashes the staged files and collects
notices from the Python environment and Cargo dependency graph. These are
supersets that include build dependencies. In particular, the presence of
PyAV in the build environment does not mean its code ships in the service.

## Dependency notices

Use `python3 desktop/release/notices.py /build/notice-cache --fetch` to
cache the versioned supplements, [covered sources](covered-sources.json)
and the Microsoft WebView2 SDK package. This is a build
step. Packaging works offline and verifies each required text by SHA-256.
Copy the private platform inventories to the packaging Mac alongside the
matching service trees. Never distribute the raw inventory or cache.

The packager checks every service file against inventory.json and compares
package names, versions and notice contents to notices.lock. Each lock row
has a three-bit platform mask (Mac ARM64, Windows ARM64, Windows x64), a
package ID and the SHA-256 of its sorted, unique notice digests concatenated
as lowercase hex. To review an update, use
`python3 desktop/release/notices.py /build/notice-cache --candidate /build/review-mac`.
Compare with the appropriate platform rows, inspect actual changes and
update the affected rows after review. Never blindly accept a new baseline.
Collect new inventories after changing any service files.

THIRD-PARTY-NOTICES/INDEX.txt maps packages to deduplicated notice files.
The list deliberately includes build dependencies. The lock is an input
change detector, not legal clearance. Check the objc2 workspace licensing
note and Apple SDK terms, source availability for MPL components, the
PyInstaller bootloader exception, and native runtimes separately. Track
changes to the vendored frontend versions in frontend/vendor/README.md
and notices.py together.

### Native dependency review

The private preview inventory maps the following binaries to build inputs.
Repeat the inventory for each candidate. Keep the hashes private.

| Files | Source and review boundary |
| --- | --- |
| Desktop executable and personal service | Cargo dependency graph, Tauri and PyInstaller bootloader. Check SDK terms and the bootloader exception separately. |
| Python, standard extensions, SQLite, decimal and TLS libraries | CPython 3.13.11 on Mac and 3.13.18 on Windows. The packaged crypto binaries identify OpenSSL 3.6.2 and 3.5.10 respectively. Windows [CPython build inputs](https://github.com/python/cpython/blob/v3.13.18/PCbuild/get_externals.bat) specify libffi 3.4.4. Recheck these versions against actual files when rebuilding. |
| Image processing and codecs | Pillow and its bundled libraries, image-only OpenCV on Mac and the Windows headless wheel without its video plugin. Check statically linked code against the build configuration and bundled notices. |
| Inference and other extensions | ONNX Runtime, tokenizers, hf-xet, PyYAML and psutil from the packaging environment. Mac also includes NumPy and CTranslate2. Review embedded dependencies separately from wheel metadata. |
| FFmpeg and FFprobe | Target-specific media build and matching source archive above. Keep their license and corresponding source available together. |

Keep public binaries blocked pending review of static dependencies, SDK
terms, third-party notices and source availability. A successful archive
check verifies the recorded inputs only. It does not grant distribution rights.

### Source availability and SDK notices

Each preview includes a Dependency-Sources directory. Keep it beside the
application and point recipients there for [MPL 2.0 section 3.2](https://www.mozilla.org/en-US/MPL/2.0/)
source access. Match the five Rust archives to Cargo.lock and the certifi
and tqdm source distributions to the Python inventory and PyPI digests.
For ONNX Runtime 1.32.0 check the [Eigen revision](https://github.com/microsoft/onnxruntime/blob/v1.32.0/cmake/deps.txt)
and [patch order](https://github.com/microsoft/onnxruntime/blob/v1.32.0/cmake/external/eigen.cmake).
Reapply both patches to a clean copy when updating. Review transitive
dependencies and modified files again whenever changing any build input.

On Windows the Rust wrapper uses a static loader. Compare the ARM64 and
x64 WebView2LoaderStatic.lib files in the locked webview2-com-sys 0.39.1
crate with build/native in [Microsoft.Web.WebView2 1.0.3800.47](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3800.47).
The packager copies only LICENSE.txt and NOTICE.txt from the pinned NuGet
package. Preserve these alongside the wrapper notices.

Keep the compiled [PyInstaller bootloader](https://pyinstaller.org/en/stable/license.html)
embedded in the service. Review modifications or standalone redistribution
separately. Check the [Xcode agreement](https://www.apple.com/legal/sla/docs/xcode.pdf)
section 2.4 for direct macOS distribution and the objc2 license note for
generated bindings. Do not include Apple's SDK in the archive.

Keep public downloads blocked until the owner has resolved the
[codec patent question](https://ffmpeg.org/legal.html) for the intended
distribution and confirmed the build tool licenses. Matching GPL source
archives addresses a separate obligation. Keep private evaluation language
out of any public release where it would restrict recipients' license rights.

## Private ZIPs

Use a clean personal build per platform. Keep the source tree and tool
caches under neutral paths. Remap Rust source paths and avoid a home
directory for the Windows build root because generated code can embed it.
Build the Tauri shell from desktop with the personal feature. For example,
use `cargo tauri build --features personal --bundles app --no-sign` on Mac
and `cargo build --release --locked --features personal,tauri/custom-protocol --target aarch64-pc-windows-msvc`
on Windows. Substitute x86_64 for a Windows x64 shell. Build the matching
frozen service on each platform and place the two pinned programs under
its tools directory before staging.

Gather only the native shell and personal service tree from each build
on the packaging Mac. Preserve symlinks for the Mac. Use Python 3.11+.

```sh
cd desktop/release
python3 portable.py --native /build/mac-opencv --cache /build/notice-cache --audit /build/review-mac macos-arm64 ../target/release/bundle/macos/MemoryLens.app ../dist/personal /build/tools-mac /build/previews
python3 portable.py --native /build/llvm-mingw --cache /build/notice-cache --audit /build/review-arm windows-arm64 /build/arm/MemoryLens.exe /build/arm/personal /build/tools-arm /build/previews --profile 'C:\Users\Builder'
python3 portable.py --native /build/llvm-mingw --cache /build/notice-cache --audit /build/review-x64 windows-x64 /build/x64/MemoryLens.exe /build/x64/personal /build/tools-x64 /build/previews --profile 'C:\Users\Builder'
```

The Mac native root contains the extracted OpenCV sources and the
`install/share/licenses/opencv5` directory produced by mac-opencv.sh.
The Windows native root is the extracted LLVM-MinGW UCRT toolchain with
both architecture directories. Their MinGW notices match byte for byte.

### Windows analysis dependencies

Package with CPython 3.13. The Windows service excludes NumPy and CTranslate2
even when installed in the build environment. Keep these packages out of
the Windows notices and payload. macOS continues to bundle both.
[Component pins](../service/component_pins.py) specify the upstream PyPI
wheel URL, byte count and SHA-256 for each architecture. Review changes
against [NumPy 2.6.0](https://pypi.org/project/numpy/2.6.0/#files) and
[CTranslate2 4.9.5](https://pypi.org/project/ctranslate2/4.9.5/#files).
Retain the complete downloaded wheels, including license files, locally.
Never mirror them or include the download cache in a preview.

The Windows NumPy wheels include a renamed Microsoft runtime and OpenBLAS.
CTranslate2 for ARM64 includes OpenBLAS 0.3.34. On x64 its Intel OpenMP DLL
matched the [Intel 2025.3.0 wheel](https://pypi.org/project/intel-openmp/2025.3.0/#files).
Review [Intel's terms](https://cdrdv2-public.intel.com/777700/intel-end-user-license-agreement-for-developer-tools-version-august-2024.pdf)
and NVIDIA cuDNN terms before considering any bundled alternative.
Consent to download does not establish redistribution rights.

Supply actual private profile prefixes including alternate slash forms.
These checks catch common staging mistakes. Review the payload and nested
archives manually too. The ZIPs include the project license, media notices and
the dependency index. Keep them private pending the remaining notice review.

Extract the complete ZIP locally. On Apple Silicon open MemoryLens.app
from the extracted folder. On Windows 11 with WebView2 open MemoryLens.exe
beside personal. Keep all files together. These builds lack publisher
signatures and Mac notarization. If the OS blocks launch, stop and record
the warning. Never disable platform protections.

## Prepare a GitHub prerelease

1. Work from a reviewed revision and a new version. Run
   `python3 desktop/release/prepare.py /build/previews v0.1.0` with the
   proposed tag. Repeat the packaging `--profile` arguments for every build
   account. Start with only the six freshly built ZIPs. The command
   checks the version, archive integrity, notices, privacy markers, Windows
   binaries, platform notes and media pairings before writing
   SHA256SUMS and a private RELEASE.md draft. No tag or upload occurs.
2. Run `shasum -a 256 -c SHA256SUMS` in the output folder. On Windows,
   compare `Get-FileHash -Algorithm SHA256` for the downloaded file with
   its line in SHA256SUMS. Record the reviewed Git commit and build logs
   privately. Record the OS, CPU and any emulation for each launch.
3. On each platform extract to an empty local folder and use a disposable
   user profile. Run `desktop/tests/outputs.py NEW_SERVICE` and
   `desktop/tests/standalone.py NEW_SERVICE [OLD_SERVICE]` with Python
   and Pillow. Use paths to the extracted personal directories. Also open
   the actual GUI, preview synthetic local and SMB media, join a temporary
   shared library as Viewer and verify manual replacement with saved names
   and settings. Record blocked cases separately.
4. Stop until distribution review covers notices, licenses, corresponding
   source, privacy and runtime requirements, and the owner approves release.
   Remove private-only labeling only after clearance, rebuild, rerun the
   checks and review the draft against actual platform results. Document
   known limitations and unsupported configurations.
5. After approval, create a GitHub draft prerelease at the reviewed commit
   with the exact tag, reviewed notes, three application ZIPs, matching
   media-source ZIPs, required notices and SHA256SUMS. Check the draft
   downloads against the local sums before publishing as a prerelease.
   Keep earlier assets and source available. Use a new version for fixes.

### Mac bundle integrity

Keep the service tree under Contents/Resources with a relative link from
Contents/MacOS. The packaging step applies an ad hoc signature to the
outer app only. This supplies a local integrity seal without publisher
identity or notarization. After extraction run
`codesign --verify --deep --strict MemoryLens.app` and confirm the relative
link still resolves before opening the application.

## Windows native review

Keep Visual C++ runtime DLLs and redistributable installers out of the
download. Point users to [Microsoft's runtime download](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
as a separate prerequisite. An installed compiler does not establish
[redistribution rights](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution).

Put the LLVM-MinGW bin directory on PATH. Run this against each private ZIP
with the matching target. Keep the JSON inventory outside the release folder.

```sh
python desktop/release/native_review.py windows-x64 preview.zip > inventory.json
```

Preparation rejects known runtime filenames (including wheel-specific
names) and incompatible PE formats. An ARM64 machine can run hybrid DLLs
in an emulated x64 process, so a successful launch there is insufficient.
Review remaining file hashes, provenance, embedded libraries and license
terms separately. Filename checks cannot establish distribution rights.

Verify a fresh start without cached packages, declined setup, reuse of
verified downloads, offline analysis and media operations. Native x64
validation remains deferred. Check static OpenCV components on macOS
and review remaining third-party terms before any public release.

## Offline and privacy checks

Run the packaging script with the matching PyInstaller and Python versions.
It reads the frozen service modules and compressed standard library, checks
for supplied profile paths and private key markers, and rejects external
CSS imports and common automatically loaded HTML resources. These checks
do not cover arbitrary JavaScript or every possible secret. Inspect the
final archive contents, exercise a fresh offline launch with networking
monitored, and review outbound traffic before sharing. The About page
contains links users can choose to open.

See the [isolated Windows NumPy experiment](windows-numpy.md) for the
independent toolchain trial and its remaining limitations.
