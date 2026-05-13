param(
  [string]$Ledger = "",
  [string]$Db = "",
  [double]$NewCash = 0,
  [switch]$AllowSell,
  [string]$Python = ".venv/Scripts/python.exe"
)

$args = @("-m", "fund_agent", "rebalance", "--new-cash", $NewCash, "--output-dir", "reports")
if ($Ledger) {
  $args += @("--ledger", $Ledger)
}
if ($Db) {
  $args += @("--db", $Db)
}
if ($AllowSell) {
  $args += "--allow-sell"
}

& $Python @args
