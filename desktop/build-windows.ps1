# Build the local client with the native MSVC toolchain in a Windows checkout.
param([switch]$Personal)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $hostLine = rustc -vV | Select-String '^host: '
    if ($LASTEXITCODE -ne 0 -or "$hostLine" -notmatch '(aarch64|x86_64)-pc-windows-msvc$') {
        throw 'Select a Windows MSVC Rust toolchain.'
    }
    if ($Personal) {
        if (!(Test-Path 'dist/personal/personal.exe')) { throw 'Package the local service first.' }
        cargo build --locked --features personal
    } else {
        cargo build --locked
    }
    if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    $target = (cargo metadata --locked --no-deps --format-version 1 | ConvertFrom-Json).target_directory
    $app = Join-Path $target 'debug\memorylens-desktop.exe'
    if (!(Test-Path -LiteralPath $app -PathType Leaf)) { throw 'Missing desktop executable.' }
    if ($Personal) {
        $output = Join-Path $PSScriptRoot 'dist'
        Copy-Item -LiteralPath $app -Destination $output -Force
        $app = Join-Path $output 'memorylens-desktop.exe'
    }
    Write-Output $app
} finally {
    Pop-Location
}
