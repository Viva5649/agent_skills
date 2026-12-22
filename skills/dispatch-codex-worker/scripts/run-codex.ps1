[CmdletBinding()]
param(
    [string]$TaskFile = "",

    [string]$SpecFile = "",

    [string]$SummaryFile = "",

    [string]$Feature = "_adhoc",

    [string]$TaskId = "",

    [Nullable[int]]$Rework = $null,

    [string]$WorkspaceRoot = "",

    [switch]$AllowExternalPaths,

    # Let Codex edit .md/.html files (only when the user asks for it)
    [switch]$AllowDocEdits,

    [string]$WorkDir = (Get-Location).Path,

    [ValidateSet("read-only", "workspace-write", "danger-full-access")]
    [string]$Sandbox = "danger-full-access",

    [string]$Model = "gpt-6.2-sol",

    [ValidateSet("", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")]
    [string]$ReasoningEffort = "xhigh",

    [ValidateSet("auto", "default", "fast", "ultrafast")]
    [string]$SpeedTier = "default",

    [ValidateSet("auto", "workday", "offpeak")]
    [string]$WorkMode = "auto",

    [switch]$ResumeLast,

    [switch]$SkipGitCheck,

    [string[]]$Image = @()
)

$ErrorActionPreference = "Stop"

# Ensure clean UTF-8 (no BOM) for both stdin piping to native binaries and console output
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = $utf8NoBom
[Console]::InputEncoding  = $utf8NoBom
[Console]::OutputEncoding = $utf8NoBom

# ---------------------------------------------------------------------------
# Configurable Governance & Quota Constants
# ---------------------------------------------------------------------------
$QUOTA_HARD_STOP_REM = 2.0            # Hard block dispatch when remaining <= 2% before reset (no bypass)
$DEFAULT_MODEL       = "gpt-6.2-sol"

function Fail-Launcher {
    param([string]$Message, [int]$Code = 2)
    [Console]::Error.WriteLine("[CODEX-WORKER] $Message")
    exit $Code
}

function Normalize-PathValue {
    param([string]$PathValue)
    $full = [System.IO.Path]::GetFullPath($PathValue)
    $root = [System.IO.Path]::GetPathRoot($full)
    if ($full.Length -gt $root.Length) {
        return $full.TrimEnd([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)
    }
    return $full
}

function Test-IsUnderPath {
    param([string]$Child, [string]$Parent)
    $c = Normalize-PathValue $Child
    $p = Normalize-PathValue $Parent
    $cmp = if ($env:OS -eq "Windows_NT") { [System.StringComparison]::OrdinalIgnoreCase } else { [System.StringComparison]::Ordinal }
    if ([string]::Equals($c, $p, $cmp)) { return $true }
    $prefix = $p
    if (-not $prefix.EndsWith([System.IO.Path]::DirectorySeparatorChar.ToString())) {
        $prefix += [System.IO.Path]::DirectorySeparatorChar
    }
    return $c.StartsWith($prefix, $cmp)
}

function Invoke-GitCapture {
    param([string]$Dir, [string[]]$GitArgs)
    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & git -C $Dir @GitArgs 2>$null
        $code = $LASTEXITCODE
        return @{ Code = $code; Lines = @($out) }
    }
    finally {
        $ErrorActionPreference = $oldPref
    }
}

# 1. Validate inputs
if ([string]::IsNullOrWhiteSpace($Feature) -or $Feature.Contains("/") -or $Feature.Contains("\") -or $Feature.Contains("..")) {
    Fail-Launcher "Invalid -Feature slug: '$Feature'"
}
if ($TaskId -and ($TaskId.Contains("/") -or $TaskId.Contains("\") -or $TaskId.Contains(".."))) {
    Fail-Launcher "Invalid -TaskId: '$TaskId'"
}
if ($null -ne $Rework) {
    if (-not $TaskId) {
        Fail-Launcher "-Rework requires -TaskId."
    }
    if ($Rework -lt 1) {
        Fail-Launcher "-Rework must be an integer >= 1, got: $Rework"
    }
}
if ($TaskFile -and $SpecFile -and ($TaskFile -ne $SpecFile)) {
    Fail-Launcher "Conflicting -TaskFile and -SpecFile values."
}
if (-not $TaskFile) {
    $TaskFile = $SpecFile
}

if (-not (Test-Path -LiteralPath $WorkDir -PathType Container)) {
    Fail-Launcher "WorkDir does not exist: $WorkDir"
}
$WorkDir = Normalize-PathValue $WorkDir

# 2. Ascend to top-level WORKSPACE_ROOT
if ($WorkspaceRoot) {
    if (-not (Test-Path -LiteralPath $WorkspaceRoot -PathType Container)) {
        Fail-Launcher "-WorkspaceRoot directory does not exist: $WorkspaceRoot"
    }
    $WorkspaceRoot = Normalize-PathValue $WorkspaceRoot
}
else {
    $cur = $WorkDir
    $inGit = Invoke-GitCapture $cur @("rev-parse", "--is-inside-work-tree")
    if ($inGit.Code -eq 0) {
        $top = Invoke-GitCapture $cur @("rev-parse", "--show-toplevel")
        if ($top.Code -eq 0 -and $top.Lines.Count -gt 0 -and $top.Lines[0]) {
            $cur = Normalize-PathValue $top.Lines[0].Trim()
        }
        while ($true) {
            $super = Invoke-GitCapture $cur @("rev-parse", "--show-superproject-working-tree")
            if ($super.Code -ne 0 -or $super.Lines.Count -eq 0 -or [string]::IsNullOrWhiteSpace($super.Lines[0])) {
                break
            }
            $nextRoot = $super.Lines[0].Trim()
            if (-not (Test-Path -LiteralPath $nextRoot -PathType Container)) {
                break
            }
            $cur = Normalize-PathValue $nextRoot
        }
    }
    $WorkspaceRoot = $cur
}

$repoName = Split-Path -Leaf $WorkspaceRoot
$tempRoot = Normalize-PathValue ([System.IO.Path]::GetTempPath())
$scratchRoot = Normalize-PathValue (Join-Path $WorkspaceRoot ".scratch")

# 3. Assemble task paths
if ($TaskId) {
    $taskDir = Normalize-PathValue (Join-Path $WorkspaceRoot ".scratch/$Feature/codex/$TaskId")
    if (-not $TaskFile) {
        $taskFileName = if ($null -ne $Rework) { "rework-$Rework.md" } else { "task.md" }
        $TaskFile = Join-Path $taskDir $taskFileName
    }
    if (-not $SummaryFile) {
        $summaryFileName = if ($null -ne $Rework) { "rework-$Rework-summary.md" } else { "summary.md" }
        $SummaryFile = Join-Path $taskDir $summaryFileName
    }
    $artifactsDir = Normalize-PathValue (Join-Path $taskDir "artifacts")
    $buildDir = Normalize-PathValue (Join-Path $tempRoot "$repoName-build/$Feature/$TaskId")
}
else {
    if (-not $TaskFile -or -not $SummaryFile) {
        Fail-Launcher "Provide -TaskId, or both -TaskFile (or -SpecFile) and -SummaryFile."
    }
    $taskDir = Normalize-PathValue (Split-Path -Parent (Normalize-PathValue $TaskFile))
    $artifactsDir = Normalize-PathValue (Join-Path $taskDir "artifacts")
    $buildDir = Normalize-PathValue (Join-Path $tempRoot "$repoName-build/$Feature/$(Split-Path -Leaf $taskDir)")
}

$TaskFile = Normalize-PathValue $TaskFile
$SummaryFile = Normalize-PathValue $SummaryFile

# Infer Feature/TaskId when explicit paths point into .scratch/<feature>/codex/<task-id>/
if (-not $TaskId -and (Test-IsUnderPath $TaskFile $scratchRoot)) {
    $relTask = $TaskFile.Substring($scratchRoot.Length).TrimStart('\', '/')
    $parts = $relTask -split '[\\/]'
    if ($parts.Count -ge 4 -and $parts[1] -eq "codex") {
        $Feature = $parts[0]
        $TaskId = $parts[2]
        $taskDir = Normalize-PathValue (Join-Path $scratchRoot "$Feature/codex/$TaskId")
        $artifactsDir = Normalize-PathValue (Join-Path $taskDir "artifacts")
        $buildDir = Normalize-PathValue (Join-Path $tempRoot "$repoName-build/$Feature/$TaskId")
    }
}

# Collect submodule roots
$submoduleRoots = New-Object System.Collections.Generic.List[string]
$gitmodules = Join-Path $WorkspaceRoot ".gitmodules"
if (Test-Path -LiteralPath $gitmodules -PathType Leaf) {
    $smCfg = Invoke-GitCapture $WorkspaceRoot @("config", "-f", $gitmodules, "--get-regexp", "^submodule\..*\.path$")
    if ($smCfg.Code -eq 0) {
        foreach ($line in $smCfg.Lines) {
            if ($line -match '\s+(.+)$') {
                $submoduleRoots.Add((Normalize-PathValue (Join-Path $WorkspaceRoot $Matches[1].Trim())))
            }
        }
    }
}
$smStat = Invoke-GitCapture $WorkspaceRoot @("submodule", "status", "--recursive")
if ($smStat.Code -eq 0) {
    foreach ($line in $smStat.Lines) {
        if ($line -match '^\s*[-+U ]?[0-9a-f]+\s+(\S+)') {
            $smFull = Normalize-PathValue (Join-Path $WorkspaceRoot $Matches[1])
            if (-not $submoduleRoots.Contains($smFull)) {
                $submoduleRoots.Add($smFull)
            }
        }
    }
}

function Test-EntryPath {
    param([string]$Label, [string]$PathValue)
    $cmp = if ($env:OS -eq "Windows_NT") { [System.StringComparison]::OrdinalIgnoreCase } else { [System.StringComparison]::Ordinal }
    $segments = $PathValue -split '[\\/]'
    if ($segments -contains ".codex-tasks") {
        return "Forbidden '.codex-tasks' path for ${Label}: $PathValue"
    }
    if ((Test-IsUnderPath $PathValue $tempRoot) -or (Test-IsUnderPath $PathValue "/tmp") -or (Test-IsUnderPath $PathValue "/private/tmp")) {
        return "Forbidden temporary path for ${Label}: $PathValue"
    }
    foreach ($sm in $submoduleRoots) {
        if (Test-IsUnderPath $PathValue $sm) {
            return "Forbidden submodule path for $Label (inside '$sm'): $PathValue. Store task files under '$scratchRoot'."
        }
    }
    if ((Test-IsUnderPath $PathValue $WorkspaceRoot) -and -not [string]::Equals($PathValue, $WorkspaceRoot, $cmp)) {
        $rel = $PathValue.Substring($WorkspaceRoot.Length).TrimStart('\', '/')
        $relParts = $rel -split '[\\/]'
        $probe = $WorkspaceRoot
        for ($i = 0; $i -lt ($relParts.Count - 1); $i++) {
            $probe = Join-Path $probe $relParts[$i]
            if (Test-Path -LiteralPath (Join-Path $probe ".git")) {
                return "Forbidden nested Git repository path for $Label (inside '$probe'): $PathValue"
            }
        }
    }
    if (-not (Test-IsUnderPath $PathValue $scratchRoot) -or [string]::Equals($PathValue, $scratchRoot, $cmp)) {
        return "Path for $Label must reside inside '$scratchRoot': $PathValue"
    }
    return ""
}

# 4. Entry Path Guard (hard block before creating directories or launching Codex)
if (-not $AllowExternalPaths) {
    foreach ($pair in @(@("-TaskFile", $TaskFile), @("-SummaryFile", $SummaryFile))) {
        $err = Test-EntryPath -Label $pair[0] -PathValue $pair[1]
        if ($err) {
            Fail-Launcher "Entry path guard blocked launch: $err`n[CODEX-WORKER] Pass -AllowExternalPaths only when intentionally overriding governance rules."
        }
    }
}

# 5. Locate Codex CLI executable
$codexExe = $null
$cmd = Get-Command codex -ErrorAction SilentlyContinue
if ($cmd) {
    $codexExe = $cmd.Source
}
if (-not $codexExe) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\OpenAI\Codex\bin\codex.exe"),
        (Join-Path $HOME ".codex\packages\standalone\current\bin\codex.exe"),
        (Join-Path $HOME ".codex/packages/standalone/current/bin/codex"),
        (Join-Path $env:APPDATA "npm\codex.cmd")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) {
            $codexExe = $candidate
            break
        }
    }
}
if (-not $codexExe) {
    if ($env:CODEX_DRY_RUN -eq "1") {
        $codexExe = "(dry-run)"
    }
    else {
        Fail-Launcher "Could not locate codex executable. Ensure OpenAI Codex CLI is installed." 127
    }
}

if (-not (Test-Path -LiteralPath $TaskFile -PathType Leaf)) {
    Fail-Launcher "TaskFile does not exist: $TaskFile"
}
$specContent = Get-Content -LiteralPath $TaskFile -Raw -Encoding UTF8
if ([string]::IsNullOrWhiteSpace($specContent)) {
    Fail-Launcher "TaskFile is empty: $TaskFile"
}

# 6. Auto-register .scratch/ in host repo info/exclude when not already ignored
$wsInGit = Invoke-GitCapture $WorkspaceRoot @("rev-parse", "--is-inside-work-tree")
if ($wsInGit.Code -eq 0) {
    $ignored = Invoke-GitCapture $WorkspaceRoot @("check-ignore", "-q", ".scratch/")
    if ($ignored.Code -ne 0) {
        $exclRes = Invoke-GitCapture $WorkspaceRoot @("rev-parse", "--git-path", "info/exclude")
        if ($exclRes.Code -eq 0 -and $exclRes.Lines.Count -gt 0 -and $exclRes.Lines[0]) {
            $excludePath = $exclRes.Lines[0].Trim()
            if (-not [System.IO.Path]::IsPathRooted($excludePath)) {
                $excludePath = Join-Path $WorkspaceRoot $excludePath
            }
            $excludeParent = Split-Path -Parent $excludePath
            if ($excludeParent -and -not (Test-Path -LiteralPath $excludeParent)) {
                New-Item -ItemType Directory -Path $excludeParent -Force | Out-Null
            }
            $existing = if (Test-Path -LiteralPath $excludePath -PathType Leaf) {
                Get-Content -LiteralPath $excludePath -Encoding UTF8 -ErrorAction SilentlyContinue
            } else { @() }
            if ($existing -notcontains ".scratch/") {
                Add-Content -LiteralPath $excludePath -Value "`n# dispatch-codex-worker scratch artifacts`n.scratch/" -Encoding UTF8
            }
        }
    }
}

# 7. Resolve quota hard floor (<= 2%, no bypass), default model policy, and speed policy
function Resolve-DispatchPolicy {
    $nowEpoch = if ($env:CODEX_NOW_EPOCH) { [double]$env:CODEX_NOW_EPOCH } else { [double][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }

    $sessionsDir = if ($env:CODEX_SESSIONS_DIR) { $env:CODEX_SESSIONS_DIR } else { Join-Path $HOME ".codex\sessions" }
    $latestRl = $null
    $latestTs = -1.0
    $latestMtime = -1.0

    if (Test-Path -LiteralPath $sessionsDir -PathType Container) {
        $files = Get-ChildItem -LiteralPath $sessionsDir -Recurse -Filter "rollout-*.jsonl" -File -ErrorAction SilentlyContinue |
                 Sort-Object LastWriteTimeUtc -Descending |
                 Select-Object -First 40
        foreach ($f in $files) {
            $mtimeEpoch = [double]([DateTimeOffset]$f.LastWriteTimeUtc).ToUnixTimeSeconds()
            $fileRl = $null
            $fileTs = $null
            try {
                foreach ($line in [System.IO.File]::ReadLines($f.FullName)) {
                    if (-not ($line.Contains("rate_limits") -and $line.Contains("token_count"))) { continue }
                    try { $obj = $line | ConvertFrom-Json } catch { continue }
                    if ($obj.type -ne "event_msg") { continue }
                    if ($null -eq $obj.payload -or $obj.payload.type -ne "token_count") { continue }
                    $rl = $obj.payload.rate_limits
                    if ($null -ne $rl -and $null -ne $rl.primary) {
                        $ts = $mtimeEpoch
                        if ($obj.timestamp) {
                            try {
                                $parsed = [DateTimeOffset]::Parse([string]$obj.timestamp, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::RoundtripKind)
                                $ts = [double]$parsed.ToUnixTimeSeconds()
                            } catch { }
                        }
                        $fileRl = $rl
                        $fileTs = $ts
                    }
                }
            } catch { continue }
            if ($null -ne $fileRl -and $null -ne $fileTs) {
                if (($fileTs -gt $latestTs) -or (($fileTs -eq $latestTs) -and ($mtimeEpoch -gt $latestMtime))) {
                    $latestTs = $fileTs
                    $latestMtime = $mtimeEpoch
                    $latestRl = $fileRl
                }
            }
        }
    }

    # Hard quota floor check (applies to ALL -SpeedTier and -Model values, no bypass,
    # remains enforced even if snapshot is >6h old as long as now < resets_at).
    if ($null -ne $latestRl) {
        foreach ($winName in @("primary", "secondary")) {
            $win = $latestRl.$winName
            if ($null -eq $win) { continue }
            try {
                $used = [double]$win.used_percent
                $winMin = [double]$win.window_minutes
                $resetsAt = [double]$win.resets_at
            } catch { continue }
            if ($winMin -le 0 -or $nowEpoch -ge $resetsAt) { continue }
            $rem = [Math]::Max(0.0, [Math]::Min(100.0, 100.0 - $used))
            if ($rem -le $QUOTA_HARD_STOP_REM) {
                $resetLocal = [DateTimeOffset]::FromUnixTimeSeconds([long][Math]::Floor($resetsAt)).ToLocalTime().ToString("yyyy-MM-dd HH:mm")
                $leftH = ($resetsAt - $nowEpoch) / 3600.0
                $leftStr = if ($leftH -ge 24.0) { ("{0:F1}d" -f ($leftH / 24.0)) } else { ("{0:F1}h" -f $leftH) }
                Fail-Launcher ("Quota hard stop: {0} remaining quota is {1:F1}% (<= {2:F0}% floor; used={3:F1}%, resets at {4} local, in {5}). Dispatch blocked; the orchestrator agent should take over directly." -f $winName, $rem, $QUOTA_HARD_STOP_REM, $used, $resetLocal, $leftStr) 3
            }
        }
    }

    # Speed tier policy
    if ($SpeedTier -eq "default") {
        $resSpeed = "default"
        $speedLog = "default"
    }
    elseif ($SpeedTier -eq "auto") {
        $resSpeed = "default"
        $speedLog = "auto -> default (default-only policy)"
    }
    else {
        $resSpeed = $SpeedTier
        $speedLog = "$SpeedTier (override=user)"
    }

    # Model selection policy (fixed default gpt-6.2-sol; auto maps to default; explicit slug overrides)
    if ($Model -eq $DEFAULT_MODEL) {
        $resModel = $DEFAULT_MODEL
        $modelLog = $DEFAULT_MODEL
    }
    elseif ($Model -eq "auto") {
        $resModel = $DEFAULT_MODEL
        $modelLog = "auto -> $DEFAULT_MODEL (fixed-default policy)"
    }
    elseif ($Model) {
        $resModel = $Model
        $modelLog = "$Model (override=user)"
    }
    else {
        $resModel = ""
        $modelLog = "(codex default)"
    }

    return @{ Tier = $resSpeed; SpeedLog = $speedLog; Model = $resModel; ModelLog = $modelLog }
}

$policy = Resolve-DispatchPolicy
$resolvedSpeedTier = $policy.Tier
$speedLog = $policy.SpeedLog
$resolvedModel = $policy.Model
$modelLog = $policy.ModelLog

# Doc edit gate: Codex must not touch .md/.html files. The rule is appended to the
# prompt, and files are compared before/after the run (exit code 4).
$docGate = -not ($AllowDocEdits -or $Sandbox -eq "read-only")
$docRule = @'
## Launcher Rule: No Markdown or HTML Edits (overrides any conflicting scope above)
- Do NOT create, modify, or delete any `.md` or `.html` file. The launcher compares these files before and after your run and rejects changes.
- Only exception: summaries, reports, and evidence this contract asks for inside Git-ignored process directories such as `.scratch/`.
- If your code changes require `.md` or `.html` updates, list each file and the needed content under "Docs To Update" in your final response; the orchestrator agent makes those edits.
'@

# Workspace, -WorkDir repo, and initialized submodules, each with its base commit
function Get-DocGateRepos {
    $repos = [ordered]@{}
    $dirs = @($WorkspaceRoot, $WorkDir) + @($submoduleRoots | Where-Object { Test-Path -LiteralPath (Join-Path $_ ".git") })
    foreach ($dir in $dirs) {
        $top = Invoke-GitCapture $dir @("rev-parse", "--show-toplevel")
        if ($top.Code -ne 0 -or $top.Lines.Count -eq 0 -or -not $top.Lines[0]) { continue }
        $root = Normalize-PathValue $top.Lines[0].Trim()
        if ($repos.Contains($root)) { continue }
        $head = Invoke-GitCapture $root @("rev-parse", "--verify", "-q", "HEAD")
        # Repos without commits are compared against the empty tree
        $repos[$root] = if ($head.Code -eq 0) { $head.Lines[0].Trim() } else { "4b825dc642cb6eb9a060e54bf8d69288fbee4904" }
    }
    return $repos
}

# Path -> SHA-256 (or "absent") for each .md/.html file differing from the base commit
function Get-DocSnapshot {
    param($Repos)
    $snap = [System.Collections.Generic.Dictionary[string, string]]::new([System.StringComparer]::Ordinal)
    $spec = @("--", ":(icase)*.md", ":(icase)*.html")
    foreach ($root in $Repos.Keys) {
        $diff = Invoke-GitCapture $root (@("--no-optional-locks", "diff", "--name-only", "--no-renames", "--no-ext-diff", "-z", $Repos[$root]) + $spec)
        $new = Invoke-GitCapture $root (@("--no-optional-locks", "ls-files", "--others", "--exclude-standard", "-z") + $spec)
        if ($diff.Code -ne 0 -or $new.Code -ne 0) {
            Fail-Launcher "Doc edit gate could not read Git state in: $root"
        }
        $names = (($diff.Lines -join "`n") + [char]0 + ($new.Lines -join "`n")).Split([char]0)
        foreach ($name in $names) {
            if (-not $name) { continue }
            $path = Normalize-PathValue (Join-Path $root $name)
            if (Test-IsUnderPath $path $scratchRoot) { continue }
            $snap[$path] = if (Test-Path -LiteralPath $path -PathType Leaf) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash } else { "absent" }
        }
    }
    return $snap
}

# Create output and artifacts directories after guard and quota checks pass
$summaryDir = Split-Path -Parent $SummaryFile
if ($summaryDir -and -not (Test-Path -LiteralPath $summaryDir)) {
    New-Item -ItemType Directory -Path $summaryDir -Force | Out-Null
}
if ($artifactsDir -and -not (Test-Path -LiteralPath $artifactsDir)) {
    New-Item -ItemType Directory -Path $artifactsDir -Force | Out-Null
}
if (Test-Path -LiteralPath $SummaryFile) {
    Remove-Item -LiteralPath $SummaryFile -Force
}

# 8. Build codex exec argument list
$codexArgs = @(
    "exec",
    "--cd", $WorkDir,
    "--sandbox", $Sandbox,
    "--color", "never"
)

if ($ResumeLast) {
    $codexArgs += @("resume", "--last")
}
if ($SkipGitCheck) {
    $codexArgs += "--skip-git-repo-check"
}
if ($resolvedModel -ne "") {
    $codexArgs += @("--model", $resolvedModel)
}
if ($ReasoningEffort -ne "") {
    $codexArgs += @("-c", "model_reasoning_effort=`"$ReasoningEffort`"")
}
if ($resolvedSpeedTier -ne "") {
    $codexArgs += @("-c", "service_tier=`"$resolvedSpeedTier`"")
}
foreach ($img in $Image) {
    if ($img) {
        $codexArgs += @("--image", (Normalize-PathValue $img))
    }
}
$codexArgs += @("--output-last-message", $SummaryFile, "-")

Write-Host "[CODEX-WORKER] Binary  : $codexExe"
Write-Host "[CODEX-WORKER] RootDir : $WorkspaceRoot"
Write-Host "[CODEX-WORKER] WorkDir : $WorkDir"
Write-Host "[CODEX-WORKER] Sandbox : $Sandbox | ResumeLast: $ResumeLast | Effort: $(if ($ReasoningEffort) { $ReasoningEffort } else { '(default)' })"
Write-Host "[CODEX-WORKER] Model   : $modelLog"
Write-Host "[CODEX-WORKER] Speed   : $speedLog"
Write-Host "[CODEX-WORKER] Task    : $TaskFile"
Write-Host "[CODEX-WORKER] Summary : $SummaryFile"
Write-Host "[CODEX-WORKER] Artifact: $artifactsDir"
Write-Host "[CODEX-WORKER] BuildDir: $buildDir"
if ($AllowExternalPaths) {
    Write-Host "[CODEX-WORKER] Guard   : bypassed (-AllowExternalPaths)"
}
if ($docGate) {
    Write-Host "[CODEX-WORKER] DocGate : on (.md/.html edits rejected with exit code 4)"
}
elseif ($AllowDocEdits) {
    Write-Host "[CODEX-WORKER] DocGate : bypassed (-AllowDocEdits)"
}
else {
    Write-Host "[CODEX-WORKER] DocGate : off (read-only sandbox)"
}
Write-Host "------------------------------------------------------------"

$env:CODEX_WORKSPACE_ROOT = $WorkspaceRoot
$env:CODEX_TASK_DIR = $taskDir
$env:CODEX_ARTIFACTS_DIR = $artifactsDir
$env:CODEX_BUILD_DIR = $buildDir

if ($env:CODEX_DRY_RUN -eq "1") {
    Write-Host "[CODEX-WORKER] DRY RUN : $codexExe $($codexArgs -join ' ')"
    exit 0
}

$docRepos = [ordered]@{}
$docBefore = $null
if ($docGate) {
    $specContent = $specContent + "`n`n" + $docRule + "`n"
    $docRepos = Get-DocGateRepos
    if ($docRepos.Count -gt 0) {
        $docBefore = Get-DocSnapshot $docRepos
    }
    else {
        [Console]::Error.WriteLine("[CODEX-WORKER] WARNING: Not a Git repository; .md/.html changes cannot be checked after the run.")
    }
}

Push-Location -LiteralPath $WorkDir
try {
    $specContent | & $codexExe @codexArgs
    $exitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}

Write-Host "------------------------------------------------------------"
$docChanged = @()
if ($docRepos.Count -gt 0) {
    $docAfter = Get-DocSnapshot $docRepos
    $docChanged = @(@($docBefore.Keys) + @($docAfter.Keys) | Sort-Object -Unique -CaseSensitive | Where-Object {
        -not ($docBefore.ContainsKey($_) -and $docAfter.ContainsKey($_) -and $docBefore[$_] -eq $docAfter[$_])
    })
    if ($docChanged.Count -gt 0) {
        [Console]::Error.WriteLine("[CODEX-WORKER] Doc edit gate: .md/.html files changed during this run:")
        foreach ($p in $docChanged) { [Console]::Error.WriteLine("  - $p") }
        [Console]::Error.WriteLine("[CODEX-WORKER] The orchestrator agent must review these files; edits made by the user meanwhile are listed too.")
    }
}
if ($exitCode -ne 0) {
    Write-Error "[CODEX-WORKER] Codex exited with non-zero code: $exitCode"
    exit $exitCode
}

if (-not (Test-Path -LiteralPath $SummaryFile -PathType Leaf)) {
    Write-Warning "[CODEX-WORKER] Codex exited 0, but SummaryFile was not created at: $SummaryFile"
}
else {
    Write-Host "[CODEX-WORKER] Codex run finished. Final summary saved to: $SummaryFile"
    $tmpMatches = Select-String -LiteralPath $SummaryFile -Pattern '(/tmp/|/private/tmp/|\\AppData\\Local\\Temp\\)' -ErrorAction SilentlyContinue | Select-Object -First 5
    if ($tmpMatches) {
        [Console]::Error.WriteLine("[CODEX-WORKER] WARNING: Summary references /tmp/ paths! Verify all retained evidence is saved in '$artifactsDir' and update links:")
        foreach ($m in $tmpMatches) {
            [Console]::Error.WriteLine("$($m.LineNumber):$($m.Line)")
        }
    }
}
if ($docChanged.Count -gt 0) {
    exit 4
}
exit 0
