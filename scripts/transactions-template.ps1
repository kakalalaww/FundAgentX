param(
    [string]$Output = "data/transactions.template.csv"
)

python -m fund_agent transactions template --output $Output
