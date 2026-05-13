param(
    [string]$Ledger = "data/holdings.sample.csv",
    [ValidateSet("aggressive", "balanced")]
    [string]$Style = "aggressive",
    [string]$Output = "data/targets.generated.csv"
)

python -m fund_agent targets init --ledger $Ledger --style $Style --output $Output
