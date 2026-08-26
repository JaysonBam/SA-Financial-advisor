<#
.SYNOPSIS
    Compatibility wrapper that rebuilds the JSON council indexes.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$adviser = Join-Path $repositoryRoot 'tools\adviser.ps1'
& $adviser council rebuild
exit $LASTEXITCODE
