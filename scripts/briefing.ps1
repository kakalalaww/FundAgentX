param(
    [string]$Ledger = "",
    [string]$Db = "",
    [string]$OutputDir = "reports"
)

$args = @("-m", "fund_agent", "briefing", "--output-dir", $OutputDir)
if ($Ledger) {
    $args += @("--ledger", $Ledger)
}
if ($Db) {
    $args += @("--db", $Db)
}
python @args
