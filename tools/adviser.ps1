param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]] $Arguments
)

$ErrorActionPreference = 'Stop'
$pythonCommand = Get-Command python -CommandType Application -ErrorAction SilentlyContinue
$bundledPython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'

if ($pythonCommand -and (Test-Path -LiteralPath $pythonCommand.Source -PathType Leaf)) {
    $pythonExecutable = $pythonCommand.Source
} elseif (Test-Path -LiteralPath $bundledPython -PathType Leaf) {
    $pythonExecutable = $bundledPython
} else {
    throw 'Python was not found. Install Python or open the project in Codex with the bundled workspace runtime.'
}

$entrypoint = Join-Path $PSScriptRoot 'adviser.py'
& $pythonExecutable -B $entrypoint @Arguments
exit $LASTEXITCODE
