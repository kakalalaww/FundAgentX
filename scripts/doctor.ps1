param(
    [switch]$Live,
    [switch]$Json
)

$args = @("-m", "fund_agent", "doctor")
if ($Live) {
    $args += "--live"
}
if ($Json) {
    $args += "--json"
}
python @args
