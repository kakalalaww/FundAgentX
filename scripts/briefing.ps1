param(
    [string]$Ledger = "",
    [string]$Db = "",
    [string]$PendingOrders = "",
    [string]$Transactions = "",
    [string]$Targets = "",
    [ValidateSet("aggressive", "balanced")]
    [string]$TargetStyle = "aggressive",
    [switch]$Fast,
    [string]$OutputDir = "reports"
)

$args = @("-m", "fund_agent", "briefing", "--target-style", $TargetStyle, "--output-dir", $OutputDir)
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
python @args
