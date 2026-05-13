param(
    [string]$Ledger = "data/holdings.template.csv"
)

python -m fund_agent validate-ledger --ledger $Ledger
