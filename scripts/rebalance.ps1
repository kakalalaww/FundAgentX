param(
    [string]$Ledger = "",
    [string]$Db = "",
    [double]$NewCash = 1000,
    [switch]$AllowSell,
    [double]$MinTrade = 10,
    [string]$OutputDir = "reports"
)

$args = @("-m", "fund_agent", "rebalance", "--new-cash", $NewCash, "--min-trade", $MinTrade, "--output-dir", $OutputDir)
if ($Ledger) {
    $args += @("--ledger", $Ledger)
}
if ($Db) {
    $args += @("--db", $Db)
}
if ($AllowSell) {
    $args += "--allow-sell"
}
python @args
