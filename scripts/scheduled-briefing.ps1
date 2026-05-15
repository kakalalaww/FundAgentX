param(
  [string]$Ledger = "",
  [string]$Db = "",
  [string]$PendingOrders = "",
  [string]$Transactions = "",
  [string]$Targets = "",
  [ValidateSet("aggressive", "balanced")]
  [string]$TargetStyle = "aggressive",
  [switch]$Fast,
  [string]$Python = ".venv/Scripts/python.exe"
)

$args = @("-m", "fund_agent", "briefing", "--target-style", $TargetStyle, "--output-dir", "reports")
if ($Ledger) {
  $args += @("--ledger", $Ledger)
}
if ($Db) {
  $args += @("--db", $Db)
}
if ($PendingOrders) {
  $args += @("--pending-orders", $PendingOrders)
}
if ($Transactions) {
  $args += @("--transactions", $Transactions)
}
if ($Targets) {
  $args += @("--targets", $Targets)
}
if ($Fast) {
  $args += "--fast"
}

& $Python @args
