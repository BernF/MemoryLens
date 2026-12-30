# Build the local client with the native MSVC toolchain in a Windows checkout.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $hostLine = rustc -vV | Select-String '^host: '
    if ($LASTEXITCODE -ne 0 -or "$hostLine" -notmatch '(aarch64|x86_64)-pc-windows-msvc$') {
        throw 'Select a Windows MSVC Rust toolchain.'
    }
    cargo build --locked
    if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    $target = (cargo metadata --locked --no-deps --format-version 1 | ConvertFrom-Json).target_directory
    $app = Join-Path $target 'debug\memorylens-desktop.exe'
    if (!(Test-Path -LiteralPath $app -PathType Leaf)) { throw 'Missing desktop executable.' }
    Write-Output $app
} finally {
    Pop-Location
}
