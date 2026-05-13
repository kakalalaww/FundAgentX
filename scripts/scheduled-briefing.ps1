param(
  [string]$Ledger = "",
  [string]$Db = "",
  [string]$Python = ".venv/Scripts/python.exe"
)

$args = @("-m", "fund_agent", "briefing", "--output-dir", "reports")
if ($Ledger) {
  $args += @("--ledger", $Ledger)
}
if ($Db) {
  $args += @("--db", $Db)
}

& $Python @args
