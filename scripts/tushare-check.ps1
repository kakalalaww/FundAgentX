param(
    [string]$TsCode = "000001.SZ",
    [int]$IndexLimit = 5,
    [int]$BarLimit = 3,
    [switch]$Json
)

$args = @("-m", "fund_agent", "tushare-check", "--ts-code", $TsCode, "--index-limit", $IndexLimit, "--bar-limit", $BarLimit)
if ($Json) {
    $args += "--json"
}
python @args
