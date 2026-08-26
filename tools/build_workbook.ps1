param(
    [string] $OutputPath = (Join-Path (Split-Path $PSScriptRoot -Parent) 'reports\financial-workbook.xlsx'),
    [string] $AsOf = (Get-Date -Format 'yyyy-MM-dd')
)

$ErrorActionPreference = 'Stop'
$runtimeRoot = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies'
$bundledNode = Join-Path $runtimeRoot 'node\bin\node.exe'
$bundledModules = Join-Path $runtimeRoot 'node\node_modules'

$nodeCommand = Get-Command node -CommandType Application -ErrorAction SilentlyContinue
if ($nodeCommand -and (Test-Path -LiteralPath $nodeCommand.Source -PathType Leaf)) {
    $nodeExecutable = $nodeCommand.Source
} elseif (Test-Path -LiteralPath $bundledNode -PathType Leaf) {
    $nodeExecutable = $bundledNode
} else {
    throw 'Node.js was not found. Open the project in Codex with the bundled workspace runtime.'
}
if (-not (Test-Path -LiteralPath $bundledModules -PathType Container)) {
    throw 'The bundled spreadsheet dependencies were not found.'
}

$env:CODEX_NODE_MODULES = $bundledModules
$builder = Join-Path $PSScriptRoot 'build_master_workbook.mjs'
& $nodeExecutable $builder $OutputPath $AsOf
exit $LASTEXITCODE
