<#
.SYNOPSIS
  One-command production deploy of feature 004 from the owner's Windows machine (decision R-3).

.DESCRIPTION
  Sends scripts/deploy/vm_deploy.sh to the VM over ssh stdin (`bash -s`, the runbook section 16 pattern) and then runs
  backend/scripts/post_deploy_check.py. The VM script performs the existing runbook procedure as ten numbered steps and
  stops at the first failed step; this wrapper only supplies the secrets and starts it.

  Secrets: every secret is read with Read-Host -MaskInput on a line of its own (so a multi-line paste can never run it
  together with the next line), only the LENGTH of the owner URL is shown, the owner URL travels on ssh stdin as an
  `export` line (never in an ssh argument), and the post-deploy check receives its secrets as process environment
  variables that are removed at the end. Nothing secret is written to a file or to the console.

.PARAMETER SshTarget
  user@host of the VM, for example opc@<public ip>.

.PARAMETER RepoDir
  The repository directory on the VM, relative to the ssh user's home (default scholarship-ai-assistant).

.PARAMETER SiteUrl
  Public address of the site for the post-deploy check, for example https://<ip>.

.PARAMETER DryRun
  Print the ten steps on the VM and run none of them. Asks for no secret and runs no post-deploy check.

.PARAMETER NoPostCheck
  Skip post_deploy_check.py (not recommended).

.PARAMETER InsecureTls
  Sets SITE_VERIFY_TLS=0 for the post-deploy check (Caddy `tls internal`, runbook section 4).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SshTarget,
    [string]$RepoDir = 'scholarship-ai-assistant',
    [string]$SiteUrl,
    [string]$BackendDir = (Join-Path $PSScriptRoot '..\..\backend'),
    [switch]$DryRun,
    [switch]$NoPostCheck,
    [switch]$InsecureTls
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$vmScriptPath = Join-Path $PSScriptRoot 'vm_deploy.sh'
$vmScript = (Get-Content -LiteralPath $vmScriptPath -Raw) -replace "`r`n", "`n"
$remote = if ($DryRun) { "cd '$RepoDir' && bash -s -- --dry-run" } else { "cd '$RepoDir' && bash -s" }

if ($DryRun) {
    Write-Host "DRY RUN: sending vm_deploy.sh to $SshTarget; no secret is read."
    $vmScript | ssh $SshTarget $remote
    if ($LASTEXITCODE -ne 0) { throw "the dry run failed (exit status $LASTEXITCODE)" }
    return
}

if (-not $NoPostCheck -and -not $SiteUrl) {
    throw 'SiteUrl is required for the post-deploy check (or pass -NoPostCheck).'
}

$ownerUrl = $null
$appUrl = $null
$operatorToken = $null
$checkEmail = $null
$checkPassword = $null
$exportLine = $null
try {
    $ownerUrl = Read-Host -Prompt 'Owner direct database URL (not echoed)' -MaskInput
    if ([string]::IsNullOrWhiteSpace($ownerUrl)) { throw "empty input for 'Owner direct database URL (not echoed)': nothing was run" }
    Write-Host "Owner URL length: $($ownerUrl.Length) characters"
    if (-not $NoPostCheck) {
        $appUrl = Read-Host -Prompt 'scholarship_app database URL (not echoed)' -MaskInput
        if ([string]::IsNullOrWhiteSpace($appUrl)) { throw "empty input for 'scholarship_app database URL (not echoed)': nothing was run" }
        $operatorToken = Read-Host -Prompt 'Operator access token (not echoed)' -MaskInput
        if ([string]::IsNullOrWhiteSpace($operatorToken)) { throw "empty input for 'Operator access token (not echoed)': nothing was run" }
        $checkEmail = Read-Host -Prompt 'Check account e-mail (not echoed)' -MaskInput
        if ([string]::IsNullOrWhiteSpace($checkEmail)) { throw "empty input for 'Check account e-mail (not echoed)': nothing was run" }
        $checkPassword = Read-Host -Prompt 'Check account password (not echoed)' -MaskInput
        if ([string]::IsNullOrWhiteSpace($checkPassword)) { throw "empty input for 'Check account password (not echoed)': nothing was run" }
    }

    # The export line goes first on stdin, then the script: bash -s runs both. Single quotes inside the URL are escaped.
    $exportLine = "export OWNER_DATABASE_URL='" + ($ownerUrl -replace "'", "'\''") + "'`n"
    Write-Host "Starting the deploy on $SshTarget (ten steps; it stops at the first failure)."
    ($exportLine + $vmScript) | ssh $SshTarget $remote
    $deployStatus = $LASTEXITCODE
    if ($deployStatus -ne 0) {
        Write-Host "DEPLOY STOPPED: the VM script failed (exit status $deployStatus). Its rollback instructions are above. The post-deploy check was NOT run."
        exit $deployStatus
    }

    if ($NoPostCheck) {
        Write-Host 'Post-deploy check skipped (-NoPostCheck).'
        return
    }

    $env:SITE_URL = $SiteUrl
    $env:OPERATOR_TOKEN = $operatorToken
    $env:CHECK_ACCOUNT_EMAIL = $checkEmail
    $env:CHECK_ACCOUNT_PASSWORD = $checkPassword
    $env:APP_DATABASE_URL = $appUrl
    $env:OWNER_DATABASE_URL = $ownerUrl
    if ($InsecureTls) { $env:SITE_VERIFY_TLS = '0' }
    Write-Host 'Running post_deploy_check.py (checks 7, 13 and 19 are manual, 18 when no listed record exists; see runbook section 18).'
    Push-Location -LiteralPath $BackendDir
    try {
        & uv run python scripts/post_deploy_check.py
        $checkStatus = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
    if ($checkStatus -ne 0) {
        Write-Host "POST-DEPLOY CHECK FAILED (exit status $checkStatus): roll back as printed by the runbook section 18."
        exit $checkStatus
    }
    Write-Host 'Deploy and post-deploy checks finished. Record the deployment in the runbook section 13.'
}
finally {
    Remove-Item Env:SITE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:OPERATOR_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:CHECK_ACCOUNT_EMAIL -ErrorAction SilentlyContinue
    Remove-Item Env:CHECK_ACCOUNT_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:APP_DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:OWNER_DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:SITE_VERIFY_TLS -ErrorAction SilentlyContinue
    Remove-Variable -Name ownerUrl, appUrl, operatorToken, checkEmail, checkPassword, exportLine -ErrorAction SilentlyContinue
}
