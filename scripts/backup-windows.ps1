<#
.SYNOPSIS
    Performs an atomic backup of the Qwen Collective database and Markdown vault on Windows.
.DESCRIPTION
    Creates a consistent SQLite snapshot using the SQLite online backup API,
    bundles the persistent Markdown knowledge vault, and produces a timestamped ZIP archive.
#>

[CmdletBinding()]
param (
    [string]$DataDir = "$env:USERPROFILE\.qwen-collective\data",
    [string]$BackupDir = "$env:USERPROFILE\.qwen-collective\backups",
    [int]$RetentionDays = 14
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Qwen Collective - Windows Atomic Backup Job" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Verify Data Directory
$DbPath = Join-Path $DataDir "qwen_collective.db"
$KnowledgePath = Join-Path $DataDir "knowledge"

if (-not (Test-Path $DbPath)) {
    Write-Error "Database not found at: $DbPath"
    exit 1
}

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment Python not found at: $VenvPython"
    exit 1
}

# 2. Ensure Backup Directory
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
}

Push-Location $ProjectRoot
try {
    # 3. Delegate to canonical Stage 8A backup engine (online SQLite snapshot + CAS blobs + artifacts + SHA-256 manifest)
    Write-Host "[1/2] Running canonical verified backup engine (app.services.backup)..." -ForegroundColor Yellow
    $env:QC_DATA_DIR = $DataDir
    $env:QC_BACKUP_DIR = $BackupDir
    & $VenvPython -m app.services.backup create --destination $BackupDir --created-by "windows-scheduled-backup"
    if ($LASTEXITCODE -ne 0) {
        throw "Canonical backup engine exited with code $LASTEXITCODE."
    }

    # 4. Apply Retention Policy across both canonical (.tar.gz) and legacy (.zip) archives
    Write-Host "[2/2] Applying $RetentionDays-day retention policy..." -ForegroundColor Yellow
    $CutoffDate = (Get-Date).AddDays(-$RetentionDays)
    Get-ChildItem -Path $BackupDir -File | Where-Object {
        ($_.Name -like "qwen_collective_backup_*" -or $_.Name -like "qc_backup_*") -and $_.CreationTime -lt $CutoffDate
    } | ForEach-Object {
        Write-Host "Pruning expired backup: $($_.Name)" -ForegroundColor DarkGray
        Remove-Item $_.FullName -Force
    }
} finally {
    Pop-Location
}

Write-Host "==========================================================" -ForegroundColor Green
Write-Host "   Backup Completed Cleanly" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
