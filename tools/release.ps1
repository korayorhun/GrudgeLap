# Release helper: stamps the version, packages the game (tools\package.ps1: the tests, the native libraries, the
# engine's build, cook and stage, one hidden start of what ships), builds the installer and the portable zip, commits,
# tags, pushes and publishes the GitHub release; then keeps the Scoop bucket and winget current.
# Since 0.78 the game is the Unreal Engine version (unreal\); until 0.77 this script exported the Godot game
# (tools\build.ps1), whose copies update themselves to this one through the same update.json and package names.
# Usage: .\tools\release.ps1 -Version 0.78.0 [-NotesFile notes.md | -Notes "..."] [-NoPush] [-NoStores] [-Packaged] [-Built] [-SkipTests] [-EditorAsBuilt] [-GameAsBuilt] [-ContentAsCooked]
# -NoStores publishes the GitHub release only (the game's updater reads that) and leaves Scoop and winget alone:
# until 1.0 the stores stay at the last version they were given.
# -NoPush builds everything in dist\ and stops: nothing is committed, tagged or published.
# -Packaged makes the installer and the zips from the game that package.ps1 left in build\unreal, without packaging it again.
# -Built publishes what such a run left in dist\, after the packaged game has been looked at: nothing is built again, the packages are compared with the
# sizes and checksums of the update.json made with them.
# GitHub takes at most 2 GiB for one file of a release, and since 0.90 the game's content is larger: the engine writes it in two files (DefaultGame.ini,
# MaxIoStorePartitionSizeMB). The second one is published by itself, GrudgeLap-Data-<version>.ucas, and the installer fetches it; the portable game comes in two zips.
# -EditorAsBuilt, -GameAsBuilt, -ContentAsCooked: package.ps1's switches, the editor's module, the game's executable and the cooked content are taken as they stand.
# Run with PowerShell 7 (pwsh): the installer script is written back with its byte-order mark.
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$Notes = "",
    [string]$NotesFile = "",
    [switch]$NoPush,
    [switch]$Packaged,
    [switch]$Built,
    [switch]$NoStores,
    [switch]$SkipTests,
    [switch]$EditorAsBuilt,
    [switch]$GameAsBuilt,
    [switch]$ContentAsCooked
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "The version must be three numbers, like 0.78.0 (the tag is v$Version)." }
if ($NotesFile -and -not (Test-Path $NotesFile)) { throw "The notes file is not there: $NotesFile" }
# What this script writes itself: a run with -NoPush has left them changed, and the run with -Built after it commits them.
$stamped = 'unreal/Config/DefaultGame.ini', 'installer/GrudgeLap.iss', 'winget'
$changed = @(git status --porcelain | Where-Object { $path = $_.Substring(3).Trim('"'); -not ($Built -and @($stamped | Where-Object { $path -eq $_ -or $path.StartsWith("$_/") }).Count) })
if (-not $NoPush -and $changed.Count) { throw "Working tree not clean - commit or stash first:`n  $($changed -join "`n  ")" }

# ---- version stamps -------------------------------------------------------------------------------
# The game reads its version from the project's settings (GlpGame: ProjectVersion), the updater compares that with
# the release's, and the installer registers it.
$gameIni = Join-Path $root 'unreal\Config\DefaultGame.ini'
$text = Get-Content $gameIni -Raw
if ($text -notmatch '(?m)^ProjectVersion=[\d\.]+') { throw "$gameIni has no ProjectVersion line" }
$text -replace '(?m)^ProjectVersion=[\d\.]+', "ProjectVersion=$Version" | Set-Content $gameIni -Encoding utf8NoBOM -NoNewline
$iss = Join-Path $root 'installer\GrudgeLap.iss'
# UTF-8 with a BOM: Inno Setup reads a script without one in the system's ANSI code page, and the Turkish strings broke.
(Get-Content $iss -Raw) -replace '#define MyAppVersion "[\d\.]+"', ('#define MyAppVersion "' + $Version + '"') | Set-Content $iss -Encoding utf8BOM -NoNewline

# ---- tests, package, installer, portable zip -------------------------------------------------------
$dist = Join-Path $root 'dist'
$setup = Join-Path $dist "GrudgeLap-Setup-$Version.exe"
$portable = Join-Path $dist "GrudgeLap-Portable-$Version.zip"
# There only when the content came in two files.
$data = Join-Path $dist "GrudgeLap-Data-$Version.ucas"
$portable1 = Join-Path $dist "GrudgeLap-Portable-$Version-part1.zip"
$portable2 = Join-Path $dist "GrudgeLap-Portable-$Version-part2.zip"
$manifest = Join-Path $dist 'update.json'
# One package as update.json names it.
function Get-Told([string]$Path) {
    [ordered]@{ name = (Split-Path -Leaf $Path); size = (Get-Item $Path).Length; sha256 = (Get-FileHash $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
}
if ($Built) {
    if ($NoPush) { throw "-NoPush builds and -Built publishes what was built: one or the other" }
    if (-not (Test-Path $manifest)) { throw "not built yet (run with -NoPush first): $manifest" }
    $made = Get-Content $manifest -Raw | ConvertFrom-Json
    if ($made.version -ne $Version) { throw "dist\update.json is of $($made.version), not of $Version" }
    foreach ($told in @($made.setup, $made.setup.data, $made.portable) + @($made.portableParts) | Where-Object { $_ }) {
        $file = Join-Path $dist $told.name
        if (-not (Test-Path $file)) { throw "not built yet (run with -NoPush first): $file" }
        $is = Get-Told $file
        if ($is.size -ne $told.size -or $is.sha256 -ne $told.sha256) { throw "$($told.name) is not the package that update.json describes" }
    }
} else {
    $stage = Join-Path $root 'build\unreal'
    if (-not $Packaged) {
        $packageArgs = @{}
        if ($SkipTests) { $packageArgs.SkipTests = $true }
        if ($EditorAsBuilt) { $packageArgs.EditorAsBuilt = $true }
        if ($GameAsBuilt) { $packageArgs.GameAsBuilt = $true }
        if ($ContentAsCooked) { $packageArgs.ContentAsCooked = $true }
        & (Join-Path $PSScriptRoot 'package.ps1') @packageArgs
    }
    if (-not (Test-Path (Join-Path $stage 'GrudgeLap.exe'))) { throw "the packaged game is not in $stage" }

    $iscc = Get-ChildItem "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup not found (winget install JRSoftware.InnoSetup)" }
    New-Item -ItemType Directory -Force $dist | Out-Null
    foreach ($old in $setup, $data, $portable, $portable1, $portable2) { foreach ($file in $old, "$old.sha256") { if (Test-Path $file) { Remove-Item $file -Force } } }
    # The content's second file, if the engine made one. A third would need this script, the installer and the updater to know more names.
    $more = @(Get-ChildItem (Join-Path $stage 'GrudgeLapUE\Content\Paks') -Filter 'GrudgeLapUE-Windows_s*.ucas')
    if ($more.Count -gt 1) { throw "the content came in $($more.Count + 1) files: raise MaxIoStorePartitionSizeMB in unreal\Config\DefaultGame.ini" }
    $issArgs = @()
    if ($more.Count) {
        Copy-Item $more[0].FullName $data
        $told = Get-Told $data
        $issArgs = "/DMyDataName=$($more[0].Name)", "/DMyDataFile=$($told.name)", "/DMyDataBytes=$($told.size)", "/DMyDataSha=$($told.sha256)"
    }
    # The megabytes the game takes on disk, for the installer's own question about room: it asks before it removes an
    # older version (an update takes no folder page, and so none of Setup's questions about free space).
    $stageMB = [int][math]::Ceiling((Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
    Write-Host "building the installer (a few minutes: $stageMB MB through LZMA2)"
    & $iscc.FullName /Q "/DMyAppDiskMB=$stageMB" @issArgs $iss
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed" }
    if (-not (Test-Path $setup)) { throw "Installer not produced: $setup" }

    python (Join-Path $PSScriptRoot 'portable_zip.py') $stage $portable
    $zips = if ($more.Count) { $portable1, $portable2 } else { , $portable }
    foreach ($zip in $zips) { if ($LASTEXITCODE -ne 0 -or -not (Test-Path $zip)) { throw "the portable zip was not produced: $zip" } }
}
# Everything the release holds, as update.json tells it.
$parts = @($portable1, $portable2 | Where-Object { Test-Path $_ })
if ($parts.Count -ne $(if (Test-Path $data) { 2 } else { 0 })) { throw "a file of the game in two parts is missing in $dist" }
$packages = [ordered]@{ setup = (Get-Told $setup) }
if ($parts.Count) {
    $packages.data = Get-Told $data
    $packages.portable1 = Get-Told $portable1
    $packages.portable2 = Get-Told $portable2
} else { $packages.portable = Get-Told $portable }
$uploads = @()
foreach ($kind in $packages.Keys) {
    $told = $packages[$kind]
    $file = Join-Path $dist $told.name
    # A package over GitHub's limit could not be published at all.
    if ($told.size -ge 2GB) { throw "$file is over GitHub's 2 GiB for a release file" }
    Write-Host ("{0,-10} {1}  {2:N0} MB  SHA256={3}" -f $kind, $file, ($told.size / 1MB), $told.sha256)
    $uploads += $file
    # Not for the zips of a game in two parts: a portable copy up to 0.76 takes any GrudgeLap-Portable zip that has such a file, and one part alone does not start.
    if ($kind -notmatch '^portable\d') {
        "$($told.sha256.ToUpperInvariant())  $($told.name)" | Set-Content "$file.sha256" -Encoding ASCII -NoNewline
        $uploads += "$file.sha256"
    }
}
$setupSha = $packages.setup.sha256.ToUpperInvariant()
$zips = @($packages.portable, $packages.portable1, $packages.portable2 | Where-Object { $_ })

# ---- update.json: what the game's updater reads first ---------------------------------------------------
# Read through github.com's releases/latest/download/ route, outside the REST API's 60 calls an hour per address
# (a home connection behind a carrier's shared address can find them used up), with the packages' exact names,
# sizes and SHA-256. The Godot game's copies (0.77) read the same file and take the same two packages: the installer
# for an installed copy, the zip for a portable one. Games up to 0.76 read the API and ignore this asset.
# A game in two files: "data" beside the setup's own numbers (the updaters up to 0.81 pass over it, and the installer fetches the file itself), and the zips under
# "portableParts" in the place of "portable", or those updaters would unpack the first zip alone and leave a copy that does not start. For the same reason the first
# zip is not called by the whole one's name: without update.json they ask GitHub for exactly GrudgeLap-Portable-<version>.zip.
$setupTold = [ordered]@{} + $packages.setup
if ($packages.data) { $setupTold.data = $packages.data }
$told = [ordered]@{
    version   = $Version
    tag       = "v$Version"
    published = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    setup     = $setupTold
}
if ($zips.Count -gt 1) { $told.portableParts = $zips } else { $told.portable = $packages.portable }
$manifestText = $told | ConvertTo-Json -Depth 5
# Without a byte-order mark, whatever PowerShell runs this (Windows PowerShell's UTF8 writes one; the game reads either).
[System.IO.File]::WriteAllText($manifest, $manifestText, [System.Text.UTF8Encoding]::new($false))
Write-Host "update.json  $manifest"

# ---- winget manifests kept in the repo, regenerated for this version ---------------------------------
$wingetDir = Join-Path $root 'winget'
$releaseDate = (Get-Date).ToString('yyyy-MM-dd')
$setupUrl = "https://github.com/korayorhun/GrudgeLap/releases/download/v$Version/GrudgeLap-Setup-$Version.exe"
@"
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.version.1.12.0.schema.json
PackageIdentifier: KorayOrhun.GrudgeLap
PackageVersion: $Version
DefaultLocale: en-US
ManifestType: version
ManifestVersion: 1.12.0
"@ | Set-Content (Join-Path $wingetDir 'KorayOrhun.GrudgeLap.yaml') -Encoding UTF8
@"
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.installer.1.12.0.schema.json
PackageIdentifier: KorayOrhun.GrudgeLap
PackageVersion: $Version
InstallerType: inno
Scope: user
InstallModes:
- interactive
- silent
- silentWithProgress
UpgradeBehavior: install
ReleaseDate: $releaseDate
Installers:
- Architecture: x64
  InstallerUrl: $setupUrl
  InstallerSha256: $setupSha
ManifestType: installer
ManifestVersion: 1.12.0
"@ | Set-Content (Join-Path $wingetDir 'KorayOrhun.GrudgeLap.installer.yaml') -Encoding UTF8
foreach ($locale in @('en-US', 'tr-TR')) {
    $path = Join-Path $wingetDir "KorayOrhun.GrudgeLap.locale.$locale.yaml"
    (Get-Content $path -Raw) -replace 'PackageVersion: [\d\.]+', "PackageVersion: $Version" -replace 'releases/tag/v[\d\.]+', "releases/tag/v$Version" | Set-Content $path -Encoding UTF8 -NoNewline
}

if ($NoPush) { Write-Host "NoPush: artefacts built, nothing committed or published."; exit 0 }

# ---- commit, tag, push, release ------------------------------------------------------------------
# Only what this script wrote: the two version stamps and the winget manifests. The tree was clean when the script
# began, and the build takes long enough for something else to be edited meanwhile: that is not this release's and
# stays uncommitted. A commit that fails (a hook, a signing key) stops the release here: read as "nothing new", it
# would have put the tag on the commit before and published that.
git add -- @stamped
if ($LASTEXITCODE -ne 0) { throw "git add failed: nothing is committed, tagged or published" }
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git commit -q -m "release: v$Version" -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
    if ($LASTEXITCODE -ne 0) { throw "git commit failed: nothing is tagged or published" }
} else {
    Write-Host "nothing new to commit for v$Version (the stamps and the manifests were in place)"
}
$stray = @(git status --porcelain)
if ($stray.Count -gt 0) { Write-Host ("left uncommitted (changed while the release was built, not a part of it):`n  " + ($stray -join "`n  ")) }
git tag "v$Version"
if ($LASTEXITCODE -ne 0) { throw "the tag v$Version could not be made (does it exist already?)" }
# To main by name: a release can be made in a second working tree, whose branch has another name.
git push -q origin HEAD:main
if ($LASTEXITCODE -ne 0) { throw "git push failed" }
git push -q --tags
if ($LASTEXITCODE -ne 0) { throw "git push --tags failed" }
# --latest said outright: the updater follows "latest", and a car model release (created with --latest=false) must
# never take that place from a game version.
$releaseArgs = @("v$Version") + $uploads + @($manifest, '--title', "GrudgeLap $Version", '--latest')
if ($NotesFile) { $releaseArgs += @('--notes-file', $NotesFile) } else { $releaseArgs += @('--notes', $(if ($Notes) { $Notes } else { "GrudgeLap $Version" })) }
Write-Host "publishing the release (packages of over a gigabyte: this takes as long as the line needs)"
gh release create @releaseArgs
if ($LASTEXITCODE -ne 0) { throw "gh release create failed" }
Write-Host "Released v$Version"

# The route the games read first must give this version before they ask; GitHub can take a few seconds to switch.
$latestManifest = 'https://github.com/korayorhun/GrudgeLap/releases/latest/download/update.json'
$seen = $null
for ($attempt = 1; $attempt -le 24 -and $seen -ne $Version; $attempt++) {
    try {
        $response = Invoke-WebRequest -Uri $latestManifest -UseBasicParsing -TimeoutSec 20
        $text = if ($response.Content -is [byte[]]) { [System.Text.Encoding]::UTF8.GetString($response.Content) } else { [string]$response.Content }
        $seen = ($text.TrimStart([char]0xFEFF) | ConvertFrom-Json).version
    } catch { $seen = $null }
    if ($seen -ne $Version) { Start-Sleep -Seconds 5 }
}
if ($seen -ne $Version) { throw "$latestManifest gives '$seen', not ${Version}: the games' updaters would not see this release first (they fall back to the API)" }
Write-Host "update.json check: $latestManifest gives $seen"
if ($NoStores) { Write-Host "NoStores: Scoop and winget left as they were."; exit 0 }

# ---- scoop: personal bucket (korayorhun/scoop-bucket) ---------------------------------------------
try {
    # Scoop unpacks every address of a list into the same folder.
    $urls = ConvertTo-Json -Compress @($zips | ForEach-Object { "https://github.com/korayorhun/GrudgeLap/releases/download/v$Version/$($_.name)" })
    $hashes = ConvertTo-Json -Compress @($zips | ForEach-Object { $_.sha256 })
    $later = $urls.Replace($Version, '$version')
    $json = @"
{
    "version": "$Version",
    "description": "GrudgeLap - a photorealistic homage to the 1989 arcade driving simulators: stunt track with loop and drawbridge, traffic, ghost lap, real cars with real engine recordings.",
    "homepage": "https://github.com/korayorhun/GrudgeLap",
    "license": "MIT",
    "url": $urls,
    "hash": $hashes,
    "shortcuts": [
        [
            "GrudgeLap.exe",
            "GrudgeLap"
        ]
    ],
    "checkver": "github",
    "autoupdate": {
        "url": $later
    }
}
"@
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
    $previous = gh api repos/korayorhun/scoop-bucket/contents/bucket/grudgelap.json --jq .sha 2>$null
    $apiArgs = @('-X', 'PUT', 'repos/korayorhun/scoop-bucket/contents/bucket/grudgelap.json',
        '-f', "message=grudgelap: Update to version $Version`n`nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>", '-f', "content=$b64")
    if ($previous) { $apiArgs += @('-f', "sha=$previous") }
    gh api @apiArgs --jq .commit.sha | Out-Null
    Write-Host "scoop bucket updated to $Version"
} catch { Write-Host "scoop bucket update failed: $_" }

# ---- winget: first version is a new-package PR from the manifests, later ones an update PR ----------
if (Get-Command wingetcreate -ErrorAction SilentlyContinue) {
    $env:WINGET_CREATE_GITHUB_TOKEN = (gh auth token)
    $known = winget show --id KorayOrhun.GrudgeLap --exact --source winget 2>$null
    if ($LASTEXITCODE -eq 0 -and $known) {
        wingetcreate update KorayOrhun.GrudgeLap --version $Version --urls "$setupUrl|x64|user" --out (Join-Path $env:TEMP "grudgelap-winget-$Version") --prtitle "Update version: KorayOrhun.GrudgeLap version $Version" --submit
    } else {
        wingetcreate submit --prtitle "New package: KorayOrhun.GrudgeLap version $Version" $wingetDir
    }
    Remove-Item Env:WINGET_CREATE_GITHUB_TOKEN
} else { Write-Host "winget: wingetcreate not found - submit the manifests in winget/ manually" }
