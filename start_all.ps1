param(
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "[start_all] $Message" -ForegroundColor Cyan
}

function Write-WarnLine {
    param([string]$Message)
    Write-Host "[start_all] $Message" -ForegroundColor Yellow
}

function Escape-SingleQuotes {
    param([string]$Value)
    return $Value -replace "'", "''"
}

function Test-PortListening {
    param([int]$Port)

    try {
        $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
            Select-Object -First 1
        return $null -ne $listener
    }
    catch {
        return $false
    }
}

function Start-PowerShellWindow {
    param(
        [string]$Title,
        [string]$WorkingDirectory,
        [string]$Command
    )

    $escapedDirectory = Escape-SingleQuotes $WorkingDirectory
    $fullCommand = "& { " +
        "`$Host.UI.RawUI.WindowTitle = '$Title'; " +
        "Set-Location -LiteralPath '$escapedDirectory'; " +
        "$Command" +
        " }"

    Start-Process `
        -FilePath "powershell.exe" `
        -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $fullCommand) `
        -WorkingDirectory $WorkingDirectory `
        -WindowStyle Normal | Out-Null
}

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$frontendDir = Join-Path $projectRoot "fronted"
$apiEntry = Join-Path $projectRoot "run_api.py"
$packageJson = Join-Path $frontendDir "package.json"
$nodeModulesDir = Join-Path $frontendDir "node_modules"

Write-Step "Project root: $projectRoot"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Python virtual environment not found: $pythonExe"
}

if (-not (Test-Path -LiteralPath $apiEntry)) {
    throw "Backend entry file not found: $apiEntry"
}

if (-not (Test-Path -LiteralPath $packageJson)) {
    throw "Frontend package.json not found: $packageJson"
}

if (-not (Get-Command "npm.cmd" -ErrorAction SilentlyContinue)) {
    throw "npm is not available in PATH. Please install Node.js first."
}

if (-not (Test-Path -LiteralPath $nodeModulesDir)) {
    throw "Frontend dependencies are missing. Please run 'cd fronted; npm install' first."
}

if (Test-PortListening -Port 8000) {
    Write-WarnLine "Port 8000 is already in use. Skipping backend startup."
}
else {
    Write-Step "Starting FastAPI backend on http://127.0.0.1:8000 ..."
    $backendCommand = "& '$($pythonExe -replace "'", "''")' 'run_api.py'"
    Start-PowerShellWindow `
        -Title "Luojia Backend" `
        -WorkingDirectory $projectRoot `
        -Command $backendCommand
}

if (Test-PortListening -Port 3000) {
    Write-WarnLine "Port 3000 is already in use. Skipping frontend startup."
}
else {
    Write-Step "Starting Next.js frontend on http://127.0.0.1:3000 ..."
    Start-PowerShellWindow `
        -Title "Luojia Frontend" `
        -WorkingDirectory $frontendDir `
        -Command "npm run dev"
}

Write-Host ""
Write-Host "Services:" -ForegroundColor Green
Write-Host "  Frontend: http://127.0.0.1:3000"
Write-Host "  Backend : http://127.0.0.1:8000"
Write-Host "  Health  : http://127.0.0.1:8000/health"

if ($OpenBrowser) {
    Start-Sleep -Seconds 3
    Start-Process "http://127.0.0.1:3000" | Out-Null
}
