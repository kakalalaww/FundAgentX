param(
    [switch]$Json
)

$args = @("-m", "fund_agent", "workspace-map")
if ($Json) {
    $args += "--json"
}
python @args
