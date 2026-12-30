# Windows NumPy experiment

**Blocked for distribution.** The ARM64 trial failed complex math precision
checks. The x64 trial under emulation produced incorrect remainder results
and crashed twice in NumPy's `TestExp.test_exp_values`. Short application
workflows did not expose these defects. Require a replacement build and
compare against the upstream wheel before reconsidering this approach.

For isolated development only. NumPy 2.6.0 warns that MinGW-w64 builds
are experimental and may crash. Keep this experiment outside the release
workflow, including its generated wheels. It does not authorize distribution
of any component.

## Inputs

Use a fresh Windows scratch directory per architecture, CPython 3.13.18
matching the target, and LLVM-MinGW 20261215 UCRT. The ARM64 host archive
`llvm-mingw-20261215-ucrt-aarch64.zip` from the
[LLVM-MinGW release](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215)
has SHA-256 `229e7ee3a76c1a8a1814691508bbd1671976262f7b63b9c260aeac3bad047bc6`.
Use the [NumPy 2.6.0 source archive](https://pypi.org/project/numpy/2.6.0/#files)
`numpy-2.6.0.tar.gz` with SHA-256
`6fcc9ec1756182441386a98badcdda90f3f4146b80732bbb8dd0f46e2e5ac42f`.
Verify both before extracting. In a fresh virtual environment install
build 1.6.1, Cython 3.3.2, meson 1.13.1, meson-python 0.22.1 and ninja
1.13.2. Keep the environment and toolchain off the global PATH.

## Build

In the extracted source, replace the single C-only
`add_project_arguments('-mlong-double-64', language: 'c')` in
`numpy/meson.build` with the following block at the same indentation.

```meson
if host_machine.cpu_family() != 'aarch64'
  add_project_arguments('-mlong-double-64', language: ['c', 'cpp'])
endif
```

ARM64 already uses eight bytes and rejects the flag. For x64 both languages
must agree on the size of the complex long double storage in
`PyArrayMethodObject`. A C-only flag left reductions and comparisons broken.

Only when using an emulated x64 Python on ARM64 with the x64 compiler,
set `os_arch = 'amd64'` in place of `os_arch = mesonlib.windows_detect_native_arch()`
in the source copy of `vendored-meson/meson/mesonbuild/envconfig.py`.
Verify the interpreter reports `win-amd64` first. Still require native
x64 verification before considering a release.

From the scratch directory in a disposable PowerShell session, with the
environment named `venv` and extracted compiler bin path in `$llvm`, run
the following. Use `x86_64` for the x64 compiler prefix.

```powershell
$arch = 'aarch64'
$env:Path = "$PWD\venv\Scripts;$llvm;$env:SystemRoot\System32;$env:SystemRoot"
$env:CC = "$arch-w64-mingw32-clang"
$env:CXX = "$arch-w64-mingw32-clang++"
$env:AR = "llvm-ar"
$env:LDFLAGS = "-static"
$env:CC_LD = "lld"
$env:CXX_LD = "lld"
$env:PYTHONUTF8 = "1"
python -m build --wheel --no-isolation -Csetup-args=-Dcpu-dispatch=none -Csetup-args=-Dallow-noblas=true -Ccompile-args=-j4 -o wheels numpy-2.6.0
```

This uses internal linear algebra routines without an external BLAS
installation. Quantify the performance impact before adoption. Check every
wheel extension with `llvm-readobj --coff-imports`. Expect Python, Kernel32
and system UCRT imports. Reject bundled DLLs and renamed runtime dependencies.
Install the wheel only into a disposable environment, run
`python -I desktop/tests/numpy_trial.py`, then build a fresh frozen service.
Repeat synthetic analysis with all model packs, conversion and playback.
Review static LLVM runtime notices and regenerate the dependency inventory.
Keep the standard Visual C++ runtime as a separate prerequisite for the
other native modules. Do not copy Microsoft files from the build machine.


## Private staging

In the private build source use a neutral `"python.exe"` value for the
Python Information path in `numpy/__config__.py.in`. The generated module
otherwise exposes the build interpreter path even inside a compressed
executable. Install the wheel by package name with `--no-index --find-links`
in a fresh packaging environment. Direct wheel paths can persist in
`direct_url.json`. Run `desktop/service/package.py --private-windows-trial TOOLS`
to leave out the optional cuDNN DLL and Microsoft runtime DLLs in the fresh
output. This flag is never enabled by default. Keep the trial private.
