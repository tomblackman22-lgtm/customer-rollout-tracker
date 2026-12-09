# Windows equivalent of the Makefile. Usage: powershell -File make.ps1 <target>
# Targets: check (default), lint, test, scan, emails, numbers, data, models, evaluate, heldout,
#          actions, reproduce, preflight, costs, review-trial, review-full
param([string]$Target = "check")
$ErrorActionPreference = "Stop"

function Invoke-Step([string[]]$Cmd) {
    & $Cmd[0] $Cmd[1..($Cmd.Length - 1)]
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}

$targets = @{
    lint      = { Invoke-Step uv, run, --locked, ruff, check, .
                  Invoke-Step uv, run, --locked, ruff, format, --check, . }
    test      = { Invoke-Step uv, run, --locked, pytest }
    scan      = { Invoke-Step uv, run, --locked, python, scripts/scan_personal.py, --history }
    emails    = { Invoke-Step uv, run, --locked, python, scripts/check_commit_emails.py }
    numbers   = { Invoke-Step uv, run, --locked, python, scripts/check_numbers.py }
    data      = { Invoke-Step uv, run, --locked, rollout, generate }
    models    = { Invoke-Step uv, run, --locked, rollout, models }
    evaluate  = { Invoke-Step uv, run, --locked, rollout, evaluate-dev, --all }
    heldout   = { Invoke-Step uv, run, --locked, rollout, evaluate-heldout }
    actions   = { Invoke-Step uv, run, --locked, rollout, evaluate-actions }
    reproduce = { foreach ($t in "data", "models", "evaluate", "heldout", "actions") { & $targets[$t] }
                  Invoke-Step git, diff, --exit-code, '--', results/ }
    preflight = { Invoke-Step uv, run, --locked, rollout, preflight }
    costs     = { Invoke-Step uv, run, --locked, rollout, costs }
    'review-trial' = { Invoke-Step uv, run, --locked, rollout, evaluate-review, trial }
    'review-full'  = { Invoke-Step uv, run, --locked, rollout, evaluate-review, full }
}

if ($Target -eq "check") {
    foreach ($t in "lint", "test", "scan", "emails", "numbers") { & $targets[$t] }
} elseif ($targets.ContainsKey($Target)) {
    & $targets[$Target]
} else {
    Write-Error "Unknown target '$Target'. Use: check, $($targets.Keys -join ', ')"
}
