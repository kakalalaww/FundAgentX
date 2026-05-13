param(
    [string]$Ledger = "",
    [string]$Db = "",
    [string]$PendingOrders = "",
    [switch]$AllowSell,
    [double]$MinTrade = 10,
    [string]$OutputDir = "reports"
)

$args = @("-m", "fund_agent", "advisor", "--min-trade", $MinTrade, "--output-dir", $OutputDir)

if ($Ledger) {
    $args += @("--ledger", $Ledger)
}
if ($Db) {
    $args += @("--db", $Db)
}
if ($PendingOrders) {
    $args += @("--pending-orders", $PendingOrders)
}
if ($AllowSell) {
    $args += "--allow-sell"
}

python @args
