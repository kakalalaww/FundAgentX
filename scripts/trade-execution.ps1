param(
    [string]$Ledger = "",
    [string]$Db = "",
    [string]$PendingOrders = "",
    [string]$Targets = "",
    [string]$Transactions = "",
    [ValidateSet("aggressive", "balanced")]
    [string]$TargetStyle = "aggressive",
    [double]$NewCash = 2000,
    [switch]$AllowSell,
    [double]$MinTrade = 10,
    [string]$SimulateTime = "",
    [string]$FocusFunds = "",
    [string]$FocusBoards = "",
    [string]$MarketSnapshot = "",
    [switch]$Fast
)

$args = @(
    "-m", "fund_agent", "trade-execution",
    "--target-style", $TargetStyle,
    "--new-cash", $NewCash,
    "--min-trade", $MinTrade
)

if ($Ledger) { $args += @("--ledger", $Ledger) }
if ($Db) { $args += @("--db", $Db) }
if ($PendingOrders) { $args += @("--pending-orders", $PendingOrders) }
if ($Targets) { $args += @("--targets", $Targets) }
if ($Transactions) { $args += @("--transactions", $Transactions) }
if ($SimulateTime) { $args += @("--simulate-time", $SimulateTime) }
if ($FocusFunds) { $args += @("--focus-funds", $FocusFunds) }
if ($FocusBoards) { $args += @("--focus-boards", $FocusBoards) }
if ($MarketSnapshot) { $args += @("--market-snapshot", $MarketSnapshot) }
if ($AllowSell) { $args += "--allow-sell" }
if ($Fast) { $args += "--fast" }

python @args
