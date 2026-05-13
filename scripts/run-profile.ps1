param(
    [ValidateSet("base", "xalpha", "akshare")]
    [string]$Profile = "base",
    [string]$Command,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Args
)

if ((-not $Command) -and (-not $Args -or $Args.Count -eq 0)) {
    throw "Provide -Command or Python arguments you want to run inside the selected profile."
}

$venvDir = switch ($Profile) {
    "base" { ".venv" }
    "xalpha" { ".venv-xalpha" }
    "akshare" { ".venv-akshare" }
}

$python = Join-Path $venvDir "Scripts\\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtualenv for profile '$Profile' is missing. Run .\\scripts\\bootstrap.ps1 -Profile $Profile first."
}

if ($Command) {
    & $python -c $Command
    exit $LASTEXITCODE
}

& $python @Args
