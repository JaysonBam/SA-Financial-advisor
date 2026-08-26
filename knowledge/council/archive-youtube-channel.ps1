<#
.SYNOPSIS
    Compatibility wrapper for the JSON-native council updater.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$MemberId,
    [ValidateSet('codex', 'api')][string]$Mode = 'codex',
    [int]$MaximumVideos = 5,
    [string]$OpenAIModel
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$adviser = Join-Path $repositoryRoot 'tools\adviser.ps1'
$arguments = @('council', 'update', '--member-id', $MemberId, '--mode', $Mode, '--max-new', $MaximumVideos)
if ($OpenAIModel) { $arguments += @('--model', $OpenAIModel) }
& $adviser @arguments
exit $LASTEXITCODE
