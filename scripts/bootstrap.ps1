param(
    [ValidateSet("base", "xalpha", "akshare", "all")]
    [string]$Profile = "base"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Install-Profile {
    param(
        [string]$VenvDir,
        [string[]]$RequirementFiles
    )

    python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to create virtualenv: $VenvDir" }

    $python = Join-Path $VenvDir "Scripts\\python.exe"
    & $python -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip in $VenvDir" }

    foreach ($requirements in $RequirementFiles) {
        & $python -m pip install -r $requirements
        if ($LASTEXITCODE -ne 0) { throw "Failed to install $requirements in $VenvDir" }
    }
}

switch ($Profile) {
    "base" {
        Install-Profile -VenvDir ".venv" -RequirementFiles @("requirements.txt")
    }
    "xalpha" {
        Install-Profile -VenvDir ".venv-xalpha" -RequirementFiles @("requirements.txt", "requirements-xalpha.txt")
    }
    "akshare" {
        Install-Profile -VenvDir ".venv-akshare" -RequirementFiles @("requirements.txt", "requirements-akshare.txt")
    }
    "all" {
        Install-Profile -VenvDir ".venv" -RequirementFiles @("requirements.txt")
        Install-Profile -VenvDir ".venv-xalpha" -RequirementFiles @("requirements.txt", "requirements-xalpha.txt")
        Install-Profile -VenvDir ".venv-akshare" -RequirementFiles @("requirements.txt", "requirements-akshare.txt")
    }
}

Write-Host "Bootstrap complete for profile $Profile"
