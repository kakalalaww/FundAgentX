param(
    [Parameter(Mandatory = $true)]
    [string]$Board,
    [string]$FundCode,
    [switch]$Json
)

$args = @("-m", "fund_agent", "theme-board", "--board", $Board)
if ($FundCode) {
    $args += @("--fund-code", $FundCode)
}
if ($Json) {
    $args += "--json"
}

python @args
exit $LASTEXITCODE
