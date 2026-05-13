param(
    [string]$Ledger = "",
    [string]$Db = "",
    [string]$PendingOrders = "",
    [string]$Transactions = "",
    [string]$Targets = "",
    [string]$MarketState = "",
    [ValidateSet("aggressive", "balanced")]
    [string]$TargetStyle = "aggressive",
    [ValidateSet("midday", "close", "weekly")]
    [string]$Mode = "close",
    [switch]$AllowSell,
    [double]$MinTrade = 10,
    [string]$OutputDir = "reports"
)

$args = @("-m", "fund_agent", "session", "run", "--target-style", $TargetStyle, "--mode", $Mode, "--min-trade", $MinTrade, "--output-dir", $OutputDir)
if ($Ledger) { $args += @("--ledger", $Ledger) }
if ($Db) { $args += @("--db", $Db) }
if ($PendingOrders) { $args += @("--pending-orders", $PendingOrders) }
if ($Transactions) { $args += @("--transactions", $Transactions) }
if ($Targets) { $args += @("--targets", $Targets) }
if ($MarketState) { $args += @("--market-state", $MarketState) }
if ($AllowSell) { $args += "--allow-sell" }

python @args
