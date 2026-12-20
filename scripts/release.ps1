#Requires -Version 5.1
<#
.SYNOPSIS
    overte-mcp release: mcpb bundle + Tauri NSIS installer + GitHub release (triple-play).

.DESCRIPTION
    Adapted from the fleet release template (winrar-mcp scripts/release.ps1). Differences
    that matter for this repo:

    - The mcpb bundle is built by the repo's existing fleet shim (scripts/mcpb-pack.ps1,
      which stages src/ into mcpb/ via mcp-central-docs), then checked with
      `mcpb info` and an unpack. `mcpb validate` only reads manifest JSON, so it is run on
      mcpb/manifest.json before packing, never on the .mcpb.
    - native/build.ps1 builds both the PyInstaller sidecar and the installer, so it runs
      once (Phase 2) and the smoke test (Phase 3) exercises the sidecar that was just built.
    - Pushing a v* tag runs .github/workflows/publish-mcp-registry.yml, which publishes
      server.json and needs its .mcpb URL to resolve already. So this script points
      server.json at the new bundle (URL + sha256), commits and pushes that, creates the
      release as a draft, uploads the assets, and only then publishes the release, which
      creates the tag.
    - Assets: overte-mcp-vX.mcpb (server.json), overte-mcp.mcpb and install.ps1 (the README
      one-liner fetches releases/latest/download/install.ps1, which downloads
      overte-mcp.mcpb), and overte-mcp-vX-x64-setup.exe.

    Exits at the first failed phase; nothing is uploaded from a failed build.

.PARAMETER DryRun
    Run the preflight checks, then print what each later phase would do.

.PARAMETER SkipSidecar
    Skip the sidecar smoke test (Phase 3).

.PARAMETER SkipMcpb
    Skip the mcpb bundle. Only together with -SkipUpload (see above).

.PARAMETER SkipNsis
    Skip the Tauri NSIS build (and the smoke test, which needs the freshly built sidecar).

.PARAMETER SkipUpload
    Build and check everything, but do not touch server.json, git or GitHub.

.EXAMPLE
    just release
    just release-dry
    powershell.exe -NoProfile -File scripts/release.ps1 -SkipUpload
#>
param(
    [switch]$DryRun,
    [switch]$SkipSidecar,
    [switch]$SkipMcpb,
    [switch]$SkipNsis,
    [switch]$SkipUpload
)

$ErrorActionPreference = 'Stop'

# ==============================================================================
# PER-REPO CONFIG
# ==============================================================================
$RepoName        = 'overte-mcp'
$GitHubRepo      = 'sandraschi/overte-mcp'
$ReleaseBranch   = 'main'
$Port            = 11110                         # backend port (WEBAPP_PORTS.md)
$SmokeRoute      = '/api/overte/props'           # needs no domain or bridge; proves shipped data is in the exe
$McpbPackScript  = 'scripts\mcpb-pack.ps1'       # fleet shim -> mcp-central-docs
$McpbManifest    = 'mcpb\manifest.json'
$NativeBuildScript = 'native\build.ps1'
$NativeDir       = 'native'
$BackendExeName  = 'overte-mcp-backend.exe'      # PyInstaller output (overte-mcp-backend.spec)
$NativeExeName   = 'overte_mcp-native.exe'       # Cargo package name in native/Cargo.toml
$ChangelogLatest = 'CHANGELOG_LATEST.md'
$ServerJson      = 'server.json'

# ==============================================================================
# HELPERS
# ==============================================================================
$RepoRoot    = Split-Path -Parent $PSScriptRoot
$ScriptStart = [datetime]::Now
$PhaseTimes  = [ordered]@{}
# Child scripts run under the same PowerShell that runs this one (powershell.exe from just).
$PsExe = (Get-Process -Id $PID).Path

function Write-Phase { param([string]$Msg) Write-Host ''; Write-Host "=== $Msg ===" -ForegroundColor Cyan }
function Write-Ok    { param([string]$Msg) Write-Host "  [ok] $Msg" -ForegroundColor Green }
function Write-Info  { param([string]$Msg) Write-Host "  [..] $Msg" -ForegroundColor Gray }
function Write-Warn  { param([string]$Msg) Write-Host "  [!!] $Msg" -ForegroundColor Yellow }

function Write-Fail {
    param([string]$Msg, [string]$Hint = '', [string]$Fix = '')
    Write-Host ''
    Write-Host '  +---------------------------------------------------------+' -ForegroundColor Red
    Write-Host "  | FAIL: $Msg" -ForegroundColor Red
    if ($Hint) { Write-Host "  | WHY:  $Hint" -ForegroundColor Yellow }
    if ($Fix)  { Write-Host "  | FIX:  $Fix"  -ForegroundColor Yellow }
    Write-Host '  +---------------------------------------------------------+' -ForegroundColor Red
    Write-Host ''
    throw $Msg
}

function Assert-Exit {
    param([int]$Code, [string]$Step, [string]$Hint = '', [string]$Fix = '')
    if ($Code -ne 0) { Write-Fail "$Step exited with code $Code" $Hint $Fix }
}

# Run a native command for its exit code only. Under Windows PowerShell 5.1 with
# $ErrorActionPreference = 'Stop', redirecting a native command's stderr (*> $null) turns its
# first stderr line into a terminating NativeCommandError, so "gh release view" of a free tag
# killed the preflight instead of setting $LASTEXITCODE. 'Continue' here is function-local.
function Invoke-Quiet {
    param([scriptblock]$Command)
    $ErrorActionPreference = 'Continue'
    & $Command *> $null
}

function Start-Phase { param([string]$Name) $script:_phaseStart = [datetime]::Now }
function End-Phase {
    param([string]$Name)
    $elapsed = [math]::Round(([datetime]::Now - $script:_phaseStart).TotalSeconds, 1)
    $script:PhaseTimes[$Name] = $elapsed
    Write-Ok "$Name complete (${elapsed}s)"
}

function Get-JsonVersion {
    param([string]$RelPath)
    $p = Join-Path $RepoRoot $RelPath
    if (-not (Test-Path $p)) { return $null }
    return (Get-Content $p -Raw | ConvertFrom-Json).version
}

# Invoke-WebRequest throws on non-2xx; PS 5.1 and 7 use different exception types.
function Get-HttpStatus {
    param($ErrorRecord)
    $resp = $ErrorRecord.Exception.Response
    if ($resp -and $resp.StatusCode) { return [int]$resp.StatusCode }
    return 0
}

function Test-PortAnswers {
    param([int]$P)
    try {
        $null = Invoke-WebRequest "http://127.0.0.1:$P/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        return $true
    } catch {
        return ((Get-HttpStatus $_) -ne 0)
    }
}

# ------------------------------------------------------------------------------
# Phase 0 -- Preflight
# ------------------------------------------------------------------------------
Write-Phase 'Phase 0 -- Preflight'
Start-Phase 'Preflight'
Set-Location $RepoRoot

$pyproject = Get-Content (Join-Path $RepoRoot 'pyproject.toml') -Raw
if ($pyproject -match '(?m)^version = "([^"]+)"') { $Version = $Matches[1] }
else { Write-Fail 'version not found in pyproject.toml' 'Expected: version = "x.y.z" under [project]' 'Fix pyproject.toml' }
$TagName = "v$Version"
Write-Ok "Version: $Version  Tag: $TagName"
if ($DryRun) { Write-Warn 'DRY RUN -- checks run, nothing is built, committed or uploaded' }

# Every place that carries the version must agree, or the registry/installer/bundle disagree.
$mismatch = @()
foreach ($f in @($McpbManifest, 'native\tauri.conf.json', $ServerJson)) {
    $v = Get-JsonVersion $f
    if ($v -ne $Version) { $mismatch += "$f has '$v'" }
}
if ($mismatch) {
    Write-Fail "Version mismatch with pyproject.toml ($Version)" ($mismatch -join '; ') `
        'Set the same version in pyproject.toml, mcpb/manifest.json, native/tauri.conf.json and server.json'
}
Write-Ok 'pyproject, mcpb manifest, tauri.conf.json and server.json agree'

$notesPath = Join-Path $RepoRoot $ChangelogLatest
if (-not (Test-Path $notesPath)) {
    Write-Fail "$ChangelogLatest not found" 'It is the release body.' "Write this release's notes to $ChangelogLatest"
}
if ((Get-Content $notesPath -Raw) -notmatch [regex]::Escape("[$Version]")) {
    Write-Fail "$ChangelogLatest has no [$Version] section" 'It still holds an older release''s notes.' `
        "Copy the [$Version] section of CHANGELOG.md into $ChangelogLatest"
}
Write-Ok "$ChangelogLatest is for $Version"

if ($SkipMcpb -and -not $SkipUpload) {
    Write-Fail '-SkipMcpb needs -SkipUpload' `
        'Publishing the release creates the tag, and the tag publishes server.json to the MCP registry; without a new bundle server.json still names the previous one.' `
        'Add -SkipUpload, or drop -SkipMcpb'
}

if (-not $SkipUpload) {
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
        Write-Fail 'gh CLI not found' 'Needed to create the release.' 'winget install --id GitHub.cli; gh auth login'
    }
    Invoke-Quiet { gh auth status }
    Assert-Exit $LASTEXITCODE 'gh auth status' 'gh is not logged in.' 'gh auth login'
    Write-Ok 'gh authenticated'
}

$gitStatus = git -C $RepoRoot status --porcelain
if ($gitStatus) {
    Write-Fail 'Git working tree is dirty' "Uncommitted changes:`n$($gitStatus -join "`n")" 'Commit or stash first'
}
Write-Ok 'Git tree clean'

if (-not $SkipUpload) {
    $branch = (git -C $RepoRoot rev-parse --abbrev-ref HEAD).Trim()
    if ($branch -ne $ReleaseBranch) {
        Write-Fail "On branch '$branch', not '$ReleaseBranch'" 'Releases are cut from main (the server.json commit is pushed there).' "git checkout $ReleaseBranch; git pull"
    }
    git -C $RepoRoot fetch origin $ReleaseBranch --quiet
    Assert-Exit $LASTEXITCODE 'git fetch' 'Could not reach origin.' 'Check network and git remote -v'
    $local  = (git -C $RepoRoot rev-parse HEAD).Trim()
    $remote = (git -C $RepoRoot rev-parse "origin/$ReleaseBranch").Trim()
    if ($local -ne $remote) {
        Write-Fail "$ReleaseBranch is not in sync with origin/$ReleaseBranch" "local $local, origin $remote" 'git pull (and push any local commits through a PR first)'
    }
    Write-Ok "$ReleaseBranch in sync with origin"

    if (git -C $RepoRoot tag --list $TagName) {
        Write-Fail "Tag $TagName exists locally" 'Possibly left by a failed release.' "Bump the version, or: git tag -d $TagName"
    }
    if (git -C $RepoRoot ls-remote --tags origin "refs/tags/$TagName") {
        Write-Fail "Tag $TagName exists on origin" 'This version was already released.' 'Bump the version in all four files'
    }
    Invoke-Quiet { gh release view $TagName --repo $GitHubRepo }
    if ($LASTEXITCODE -eq 0) {
        Write-Fail "A GitHub release $TagName already exists (maybe a draft from a failed run)" '' `
            "Delete it if it is a leftover draft: gh release delete $TagName --repo $GitHubRepo"
    }
    Write-Ok "Tag and release $TagName are free"
}

$orphanNames = @(($BackendExeName -replace '\.exe$', ''), ($NativeExeName -replace '\.exe$', ''))
$orphans = Get-Process -Name $orphanNames -ErrorAction SilentlyContinue
if ($orphans) {
    Write-Fail "Running: $($orphans.Name -join ', ')" 'They lock the exe files the build overwrites.' `
        "Stop-Process -Name $($orphanNames -join ',') -Force"
}
Write-Ok 'No orphan backend/native processes'

New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot 'dist') | Out-Null
End-Phase 'Preflight'

$McpbOut      = Join-Path $RepoRoot "dist\$RepoName-v$Version.mcpb"
$McpbLatest   = Join-Path $RepoRoot "dist\$RepoName.mcpb"     # what install.ps1 downloads
$InstallPs1   = Join-Path $RepoRoot 'dist\install.ps1'
$InstallerOut = Join-Path $RepoRoot "dist\$RepoName-v$Version-x64-setup.exe"
$Stats = [ordered]@{ McpbSize = 'skipped'; NsisSize = 'skipped'; ReleaseUrl = ''; Assets = @() }

# ------------------------------------------------------------------------------
# Phase 1 -- mcpb bundle
# ------------------------------------------------------------------------------
if (-not $SkipMcpb) {
    Write-Phase 'Phase 1 -- mcpb bundle'
    Start-Phase 'mcpb'
    if (-not $DryRun) {
        bunx @anthropic-ai/mcpb validate (Join-Path $RepoRoot $McpbManifest)
        Assert-Exit $LASTEXITCODE 'mcpb validate' 'mcpb/manifest.json fails the schema.' 'Fix the manifest fields the validator names'

        $packStart = [datetime]::Now.AddSeconds(-2)
        & $PsExe -NoProfile -File (Join-Path $RepoRoot $McpbPackScript) -OutputDir dist
        Assert-Exit $LASTEXITCODE 'mcpb pack' "$McpbPackScript failed." 'Run just mcpb-pack and read its output'

        $built = Get-ChildItem -Path (Join-Path $RepoRoot 'dist'), (Join-Path $RepoRoot 'mcpb') -Filter '*.mcpb' -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -ge $packStart } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $built) {
            Write-Fail 'No new .mcpb in dist/ or mcpb/ after packing' 'The pack script reported success but wrote no bundle where expected.' `
                'Check where mcp-central-docs\scripts\fleet-mcpb-pack.ps1 writes its output'
        }
        if ($built.FullName -ne $McpbOut) { Copy-Item $built.FullName $McpbOut -Force }
        if ($built.FullName -ne $McpbLatest) { Copy-Item $built.FullName $McpbLatest -Force }
        Write-Ok "Bundle: dist\$(Split-Path -Leaf $McpbOut) and dist\$(Split-Path -Leaf $McpbLatest) (from $($built.Name))"

        # The README one-liner (releases/latest/download/install.ps1) needs the installer the
        # pack script generates, and that installer downloads releases/latest/.../overte-mcp.mcpb.
        # No freshness filter: a generator that copies a template keeps the template's mtime.
        # The content check below is what proves it is the right file.
        $inst = @((Join-Path $RepoRoot 'dist\install.ps1'), (Join-Path $RepoRoot 'mcpb\install.ps1'), (Join-Path $RepoRoot 'install.ps1')) |
            Where-Object { Test-Path $_ } | Select-Object -First 1 | ForEach-Object { Get-Item $_ }
        if (-not $inst) {
            Write-Fail 'The pack script wrote no install.ps1' 'README promises: irm .../releases/latest/download/install.ps1 | iex' `
                'Check where mcp-central-docs\scripts\fleet-mcpb-pack.ps1 writes install.ps1'
        }
        if ($inst.FullName -ne $InstallPs1) { Copy-Item $inst.FullName $InstallPs1 -Force }
        if ((Get-Content $InstallPs1 -Raw) -notmatch [regex]::Escape("$GitHubRepo/releases/latest/download/$(Split-Path -Leaf $McpbLatest)")) {
            Write-Fail "install.ps1 does not download $(Split-Path -Leaf $McpbLatest) from $GitHubRepo" 'The one-liner would install the wrong thing.' `
                'Check the -Source default the pack script writes into install.ps1'
        }
        Write-Ok 'install.ps1 found and points at releases/latest/download/overte-mcp.mcpb'

        bunx @anthropic-ai/mcpb info $McpbOut
        Assert-Exit $LASTEXITCODE 'mcpb info' 'The bundle could not be read as an MCPB file.' 'Rebuild with just mcpb-pack'

        # Unpack and check what Claude Desktop will actually run.
        $unpack = Join-Path ([System.IO.Path]::GetTempPath()) "overte-mcpb-check-$PID"
        Remove-Item $unpack -Recurse -Force -ErrorAction SilentlyContinue
        bunx @anthropic-ai/mcpb unpack $McpbOut $unpack | Out-Null
        Assert-Exit $LASTEXITCODE 'mcpb unpack' 'The bundle could not be unpacked.' 'Rebuild with just mcpb-pack'
        try {
            $bundledVersion = (Get-Content (Join-Path $unpack 'manifest.json') -Raw | ConvertFrom-Json).version
            if ($bundledVersion -ne $Version) {
                Write-Fail "Bundle manifest says $bundledVersion, expected $Version" 'A stale bundle was picked up.' 'Delete dist\*.mcpb and rerun'
            }
            if (-not (Test-Path (Join-Path $unpack 'src\overte_mcp\server.py'))) {
                Write-Fail 'Bundle has no src/overte_mcp/server.py' 'The manifest entry point is missing, so the bundle cannot start.' `
                    'Check that the pack script stages src/ into mcpb/'
            }
        } finally {
            Remove-Item $unpack -Recurse -Force -ErrorAction SilentlyContinue
        }
        Write-Ok "Bundle manifest $Version, entry point present"

        $sizeMb = (Get-Item $McpbOut).Length / 1MB
        if ($sizeMb -gt 100) {
            Write-Fail "Bundle is $([math]::Round($sizeMb,1)) MB" 'It has almost certainly packed .venv or node_modules.' 'Fix mcpb/.mcpbignore'
        }
        if ($sizeMb -gt 5) { Write-Warn "Bundle is $([math]::Round($sizeMb,1)) MB (expected < 5 MB); review mcpb/.mcpbignore" }
        $Stats.McpbSize = "$([math]::Round($sizeMb,2)) MB"
        $Stats.Assets  += "$(Split-Path -Leaf $McpbOut) ($($Stats.McpbSize))"
    } else {
        Write-Warn "[DRY RUN] Would: mcpb validate $McpbManifest; run $McpbPackScript; copy to dist\$(Split-Path -Leaf $McpbOut) + dist\$(Split-Path -Leaf $McpbLatest); check install.ps1; mcpb info + unpack check"
    }
    End-Phase 'mcpb'
} else {
    Write-Warn 'Phase 1 (mcpb) skipped'
}

# ------------------------------------------------------------------------------
# Phase 2 -- Tauri NSIS build (also builds the PyInstaller sidecar)
# ------------------------------------------------------------------------------
if (-not $SkipNsis) {
    Write-Phase 'Phase 2 -- Tauri NSIS build'
    Start-Phase 'NSIS'
    if (-not $DryRun) {
        $buildStart = [datetime]::Now.AddSeconds(-2)
        $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
        Push-Location (Join-Path $RepoRoot $NativeDir)
        try {
            & $PsExe -NoProfile -File (Join-Path $RepoRoot $NativeBuildScript)
            Assert-Exit $LASTEXITCODE 'native build' "$NativeBuildScript failed." `
                'Read the output above: tsc, PyInstaller and Rust errors all stop it. Run just build-native to iterate.'
        } finally {
            Pop-Location
        }

        $installer = Get-ChildItem (Join-Path $RepoRoot "$NativeDir\target\release\bundle\nsis") -Filter '*-setup.exe' -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -ge $buildStart } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $installer) {
            Write-Fail 'No new *-setup.exe under native\target\release\bundle\nsis' 'Tauri reported success but no installer was written.' `
                'Check the bundle section of native\tauri.conf.json'
        }
        if ($installer.Name -notmatch [regex]::Escape("_$($Version)_")) {
            Write-Fail "Installer $($installer.Name) does not carry version $Version" 'tauri.conf.json and pyproject.toml disagree.' 'Align the versions'
        }
        Copy-Item $installer.FullName $InstallerOut -Force
        $sizeMb = [math]::Round((Get-Item $InstallerOut).Length / 1MB, 1)
        Write-Ok "Installer: dist\$(Split-Path -Leaf $InstallerOut) ($sizeMb MB, from '$($installer.Name)')"
        $Stats.NsisSize = "$sizeMb MB"
        $Stats.Assets  += "$(Split-Path -Leaf $InstallerOut) ($sizeMb MB)"
    } else {
        Write-Warn "[DRY RUN] Would: run $NativeBuildScript; copy bundle\nsis\*-setup.exe to dist\$(Split-Path -Leaf $InstallerOut)"
    }
    End-Phase 'NSIS'
} else {
    Write-Warn 'Phase 2 (NSIS) skipped'
}

# ------------------------------------------------------------------------------
# Phase 3 -- Sidecar smoke test [HARD GATE] on the exe Phase 2 just built
# ------------------------------------------------------------------------------
if (-not $SkipSidecar -and -not $SkipNsis) {
    Write-Phase 'Phase 3 -- Sidecar smoke test [HARD GATE]'
    Start-Phase 'Smoke'
    $sidecarExe = Join-Path $RepoRoot "dist\$BackendExeName"
    if (-not $DryRun) {
        if (-not (Test-Path $sidecarExe)) {
            Write-Fail "Sidecar missing: dist\$BackendExeName" 'native\build.ps1 should have left it there.' 'Check the PyInstaller step of native\build.ps1'
        }
        if (Test-PortAnswers $Port) {
            Write-Fail "Something already answers on port $Port" 'The smoke test would test that process instead of the new exe.' `
                'Stop the running overte-mcp backend (start.ps1 / just dev) and rerun'
        }

        $env:MCP_PORT = "$Port"
        $spawnTime = [datetime]::Now.AddSeconds(-1)
        # Run from an empty directory, as the installed app does. run_server.py puts "src" on
        # sys.path, so from the repo root the exe would import the checkout's src/ and read the
        # checkout's data/, and pass even when the frozen data is missing.
        $smokeCwd = Join-Path ([System.IO.Path]::GetTempPath()) "overte-smoke-$PID"
        New-Item -ItemType Directory -Force -Path $smokeCwd | Out-Null
        $proc = Start-Process $sidecarExe -PassThru -WindowStyle Hidden -WorkingDirectory $smokeCwd
        try {
            $healthy = $false
            for ($i = 0; $i -lt 30 -and -not $healthy; $i++) {
                Start-Sleep -Seconds 1
                if ($proc.HasExited) {
                    Write-Fail "Sidecar exited with code $($proc.ExitCode) during startup" '' `
                        "Run dist\$BackendExeName in a terminal and read the traceback (often a missing hiddenimport in overte-mcp-backend.spec)"
                }
                try {
                    $health = Invoke-WebRequest "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
                    $healthy = ($health.StatusCode -eq 200)
                } catch { }
            }
            if (-not $healthy) {
                Write-Fail "/health did not answer 200 within 30 s" '' "Run dist\$BackendExeName in a terminal and read its output"
            }
            Write-Ok '/health -> 200'

            try {
                $feature = Invoke-WebRequest "http://127.0.0.1:$Port$SmokeRoute" -UseBasicParsing -TimeoutSec 10 -ErrorAction Stop
            } catch {
                Write-Fail "$SmokeRoute failed (HTTP $(Get-HttpStatus $_))" $_.Exception.Message 'Check the route in the frozen build'
            }
            try { $body = $feature.Content | ConvertFrom-Json -ErrorAction Stop }
            catch { Write-Fail "$SmokeRoute did not return JSON" '' 'Check the route in the frozen build' }
            $propCount = @($body.props).Count
            if ($propCount -lt 1 -or @($body.errors).Count -gt 0) {
                Write-Fail "$SmokeRoute returned $propCount props, errors: $(@($body.errors) -join '; ')" `
                    'The frozen exe cannot see data/props (shipped as overte_mcp/_data/props).' `
                    'Check the _ship datas in overte-mcp-backend.spec'
            }
            Write-Ok "$SmokeRoute -> $propCount props, no catalogue errors"
        } finally {
            # A PyInstaller one-file exe is a bootloader parent plus the real server as its child,
            # so stopping only $proc can leave the server holding the port. Kill the tree, then
            # sweep anything of that name this run started.
            if ($env:OS -eq 'Windows_NT') { Invoke-Quiet { taskkill /PID $proc.Id /T /F } }
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            # Names compared without .exe (pwsh on Linux, used to test this, keeps it).
            $sweepName = $BackendExeName -replace '\.exe$', ''
            Get-Process -ErrorAction SilentlyContinue |
                Where-Object { ($_.ProcessName -replace '\.exe$', '') -eq $sweepName -and $_.StartTime -ge $spawnTime } |
                Stop-Process -Force -ErrorAction SilentlyContinue
            Remove-Item Env:MCP_PORT -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 1
            Remove-Item $smokeCwd -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-PortAnswers $Port) { Write-Warn "Port $Port still answers after the smoke test; check for a leftover $BackendExeName" }
            else { Write-Ok 'Sidecar stopped' }
        }
    } else {
        Write-Warn "[DRY RUN] Would: start dist\$BackendExeName on port $Port, wait for /health, check $SmokeRoute has props"
    }
    End-Phase 'Smoke'
} else {
    Write-Warn 'Phase 3 (smoke) skipped'
}

# ------------------------------------------------------------------------------
# Phase 4 -- server.json, draft release, upload, publish (tag last)
# ------------------------------------------------------------------------------
if (-not $SkipUpload) {
    Write-Phase "Phase 4 -- GitHub release $TagName"
    Start-Phase 'Release'

    $assets = @()
    if (-not $SkipMcpb) { $assets += $McpbOut, $McpbLatest, $InstallPs1 }
    if (-not $SkipNsis) { $assets += $InstallerOut }
    if (-not $DryRun) {
        $missing = @($assets | Where-Object { -not (Test-Path $_) })
        if ($missing) { Write-Fail "Asset missing: $($missing -join ', ')" 'A build phase did not produce it.' 'Rerun without -Skip switches' }
    }
    if ($assets.Count -eq 0) { Write-Fail 'No release assets' 'Both -SkipMcpb and -SkipNsis were given.' 'Drop one of them' }

    $mcpbUrl = "https://github.com/$GitHubRepo/releases/download/$TagName/$RepoName-v$Version.mcpb"
    if (-not $DryRun) {
        # 1. Point server.json at this bundle, commit and push, so the tag's server.json is right
        #    for publish-mcp-registry.yml.
        if (-not $SkipMcpb) {
            # .NET, not Get-FileHash: when just is started from a PowerShell 7 shell, powershell.exe
            # inherits PS 7's PSModulePath and Get-FileHash (a script function in 5.1) is not found.
            $hasher = [System.Security.Cryptography.SHA256]::Create()
            $stream = [System.IO.File]::OpenRead($McpbOut)
            try { $sha = (-join ($hasher.ComputeHash($stream) | ForEach-Object { $_.ToString('x2') })) }
            finally { $stream.Dispose(); $hasher.Dispose() }
            $sjPath = Join-Path $RepoRoot $ServerJson
            $sj = Get-Content $sjPath -Raw
            $sj2 = $sj -replace '("identifier"\s*:\s*")[^"]*(")', "`${1}$mcpbUrl`${2}"
            $sj2 = $sj2 -replace '("fileSha256"\s*:\s*")[^"]*(")', "`${1}$sha`${2}"
            if ($sj2 -ne $sj) {
                [System.IO.File]::WriteAllText($sjPath, $sj2, (New-Object System.Text.UTF8Encoding($false)))
                git -C $RepoRoot add -- $ServerJson
                git -C $RepoRoot commit -m "chore(release): point server.json at the $TagName bundle" | Out-Null
                Assert-Exit $LASTEXITCODE 'git commit server.json'
                git -C $RepoRoot push origin "HEAD:$ReleaseBranch"
                Assert-Exit $LASTEXITCODE 'git push' "Could not push the server.json commit to $ReleaseBranch (branch protection?)." `
                    "Push it through a PR, then run: gh release create $TagName --target $ReleaseBranch ... by hand, or rerun after merging"
                Write-Ok "server.json -> $TagName bundle (sha256 $($sha.Substring(0,12))...), pushed"
            } else {
                Write-Info 'server.json already points at this bundle'
            }
        }
        $target = (git -C $RepoRoot rev-parse HEAD).Trim()

        # 2. Draft release: no tag yet, so the registry workflow cannot run before the assets exist.
        gh release create $TagName --repo $GitHubRepo --draft --target $target --title "$RepoName $TagName" --notes-file $notesPath
        Assert-Exit $LASTEXITCODE 'gh release create --draft'
        foreach ($a in $assets) {
            gh release upload $TagName $a --repo $GitHubRepo --clobber
            Assert-Exit $LASTEXITCODE "gh release upload $(Split-Path -Leaf $a)" 'The draft release is left in place.' `
                "Fix and rerun the upload, or delete the draft: gh release delete $TagName --repo $GitHubRepo"
            Write-Ok "Uploaded $(Split-Path -Leaf $a)"
        }

        # 3. Publish: GitHub creates the tag on $target, which starts publish-mcp-registry.yml.
        gh release edit $TagName --repo $GitHubRepo --draft=false
        Assert-Exit $LASTEXITCODE 'gh release edit --draft=false' 'Assets are uploaded but the release is still a draft.' `
            "Publish it on GitHub, or: gh release edit $TagName --repo $GitHubRepo --draft=false"
        git -C $RepoRoot fetch origin --tags --quiet
        $Stats.ReleaseUrl = (gh release view $TagName --repo $GitHubRepo --json url --jq .url).Trim()
        Write-Ok "Published $($Stats.ReleaseUrl)"
        Write-Info 'publish-mcp-registry.yml now runs on the tag: gh run list --workflow publish-mcp-registry.yml'
    } else {
        if (-not $SkipMcpb) {
            Write-Warn "[DRY RUN] Would: set server.json identifier to $mcpbUrl and fileSha256 to the bundle's sha256; commit; push to $ReleaseBranch"
        }
        Write-Warn "[DRY RUN] Would: gh release create $TagName --draft (notes: $ChangelogLatest); upload $($assets.Count) asset(s):"
        foreach ($a in $assets) { Write-Warn "            $(Split-Path -Leaf $a)" }
        Write-Warn '[DRY RUN] Would: publish the draft (creates the tag, runs publish-mcp-registry.yml)'
        $Stats.ReleaseUrl = "https://github.com/$GitHubRepo/releases/tag/$TagName (dry run)"
    }
    End-Phase 'Release'
} else {
    Write-Warn 'Phase 4 (server.json, release, upload) skipped'
}

# ------------------------------------------------------------------------------
# Summary page
# ------------------------------------------------------------------------------
$TotalSecs = [math]::Round(([datetime]::Now - $ScriptStart).TotalSeconds, 1)
$phaseRows = ''
foreach ($k in $PhaseTimes.Keys) {
    $secs = $PhaseTimes[$k]
    $bar  = [math]::Min([math]::Round($secs / 2), 60)
    $phaseRows += "<tr><td>$k</td><td>${secs}s</td><td><div class='bar' style='width:${bar}px'></div></td></tr>`n"
}
$assetRows = ''
foreach ($a in $Stats.Assets) { $assetRows += "<tr><td>$a</td></tr>`n" }
if (-not $assetRows) { $assetRows = '<tr><td style="color:#666">No assets (skipped or dry run)</td></tr>' }
$releaseLink = if ($Stats.ReleaseUrl) { "<a href='$($Stats.ReleaseUrl)' target='_blank'>$($Stats.ReleaseUrl)</a>" } else { '<span style="color:#666">Not uploaded</span>' }
$dryBanner = if ($DryRun) { '<div class="dry">DRY RUN -- nothing was built or uploaded</div>' } else { '' }

$html = @"
<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>$RepoName $TagName</title>
<style>
 body{background:#09090b;color:#e4e4e7;font-family:'Segoe UI',sans-serif;display:flex;flex-direction:column;align-items:center;padding:48px 24px}
 .card{background:#18181b;border:1px solid #27272a;border-radius:16px;max-width:680px;width:100%;padding:32px;margin-bottom:24px}
 h1{color:#fbbf24;font-size:1.8rem;margin:0 0 8px} h2{font-size:.75rem;text-transform:uppercase;letter-spacing:.1em;color:#71717a}
 table{width:100%;border-collapse:collapse} td{padding:8px 0;border-bottom:1px solid #27272a;font-size:.9rem}
 td:first-child{color:#a1a1aa;width:120px} .bar{height:8px;background:#f59e0b;border-radius:4px;min-width:4px}
 a{color:#fbbf24} .dry{background:#78350f;color:#fde68a;border-radius:8px;padding:12px;margin-bottom:16px;font-weight:600}
</style></head><body>
<div class="card">$dryBanner<h1>$RepoName $TagName</h1><div>$($ScriptStart.ToString('yyyy-MM-dd HH:mm')) | ${TotalSecs}s</div></div>
<div class="card"><h2>Release</h2><table>
 <tr><td>Version</td><td>$Version</td></tr><tr><td>URL</td><td>$releaseLink</td></tr>
 <tr><td>mcpb</td><td>$($Stats.McpbSize)</td></tr><tr><td>NSIS</td><td>$($Stats.NsisSize)</td></tr></table></div>
<div class="card"><h2>Assets</h2><table>$assetRows</table></div>
<div class="card"><h2>Phase timings</h2><table>$phaseRows</table></div>
</body></html>
"@
$htmlPath = Join-Path ([System.IO.Path]::GetTempPath()) "release-$RepoName-$Version.html"
$html | Set-Content $htmlPath -Encoding utf8
try { Start-Process $htmlPath } catch { Write-Info "Summary page: $htmlPath" }

Write-Host ''
Write-Host "=== $RepoName $TagName done in ${TotalSecs}s ===" -ForegroundColor Green
if ($Stats.ReleaseUrl) { Write-Host "    $($Stats.ReleaseUrl)" -ForegroundColor Cyan }
Write-Host ''
