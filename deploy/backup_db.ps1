# Automated Database Backup Script (PostgreSQL via Docker OR local SQLite dev DB)
param(
    [string]$BackupDir = ".\backups",
    [int]$RetentionDays = 14,
    [string]$PostgresContainer = "deploy-postgres-1",
    [string]$DbUser = "smartprinter",
    [string]$DbName = "smartprinter"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")

$DockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if ($DockerCmd) {
    $Running = docker ps --format "{{.Names}}" | Where-Object { $_ -eq $PostgresContainer }
    if ($Running) {
        $OutFile = Join-Path $BackupDir "smartprinter_${Stamp}.sql"
        Write-Host "Backing up PostgreSQL container $PostgresContainer -> $OutFile"
        docker exec $PostgresContainer pg_dump -U $DbUser -d $DbName | Out-File -Encoding utf8 $OutFile
        Compress-Archive -Path $OutFile -DestinationPath "${OutFile}.zip" -Force
        Remove-Item $OutFile -Force
    }
}

$DevSqlite = ".\backend\smartprinter_dev.db"
if (Test-Path $DevSqlite) {
    $SqliteOut = Join-Path $BackupDir "smartprinter_dev_${Stamp}.db"
    Copy-Item $DevSqlite $SqliteOut
    Write-Host "Backed up SQLite database -> $SqliteOut"
}

Get-ChildItem $BackupDir | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays) } | Remove-Item -Force
Write-Host "Backup complete."
