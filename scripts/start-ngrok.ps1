param(
    [string]$BotToken = "",
    [string]$AdminId = "",
    [string]$NgrokConfig = "$PSScriptRoot\ngrok.yml"
)

$ErrorActionPreference = "Stop"

function Require-Command($Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "$Name was not found in PATH. Install it and run this script again."
    }
}

function Get-TunnelUrl($Tunnels, $Name) {
    $tunnel = $Tunnels | Where-Object { $_.name -eq $Name } | Select-Object -First 1
    if (-not $tunnel) {
        throw "ngrok tunnel '$Name' was not found."
    }
    return $tunnel.public_url.TrimEnd("/")
}

Require-Command "ngrok"

if (-not (Test-Path $NgrokConfig)) {
    Copy-Item "$PSScriptRoot\ngrok.yml.example" $NgrokConfig
    Write-Host "Created $NgrokConfig"
    Write-Host "If authtoken is not configured yet, run: ngrok config add-authtoken <TOKEN>"
}

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$backendEnv = Join-Path $repoRoot "backend\.env"
$webappEnv = Join-Path $repoRoot "webapp\.env"
$adminEnv = Join-Path $repoRoot "admin_webapp\.env"
$dbPath = Join-Path $repoRoot "backend\shop.db"
$defaultNgrokConfig = Join-Path $env:LOCALAPPDATA "ngrok\ngrok.yml"

$ngrokArgs = @("start", "--all")
if (Test-Path $defaultNgrokConfig) {
    $ngrokArgs += @("--config", $defaultNgrokConfig)
}
$ngrokArgs += @("--config", $NgrokConfig)

Write-Host "Starting ngrok tunnel: tgshop-api"
$process = Start-Process `
    -FilePath "ngrok" `
    -ArgumentList $ngrokArgs `
    -PassThru `
    -WindowStyle Normal

Start-Sleep -Seconds 3

$attempts = 20
$tunnels = $null
for ($i = 1; $i -le $attempts; $i++) {
    try {
        $response = Invoke-RestMethod "http://127.0.0.1:4040/api/tunnels"
        if ($response.tunnels.Count -ge 1) {
            $tunnels = $response.tunnels
            break
        }
    } catch {
        Start-Sleep -Seconds 1
    }
}

if (-not $tunnels) {
    throw "Could not read tunnel URLs from ngrok API at 127.0.0.1:4040."
}

$apiUrl = Get-TunnelUrl $tunnels "tgshop-api"
$webappUrl = $apiUrl
$adminUrl = "$apiUrl/admin/"

if (-not $BotToken -and (Test-Path $backendEnv)) {
    $existingBotToken = Select-String -Path $backendEnv -Pattern "^BOT_TOKEN=(.+)$" | Select-Object -First 1
    if ($existingBotToken) {
        $BotToken = $existingBotToken.Matches[0].Groups[1].Value
    }
}

if (-not $AdminId -and (Test-Path $backendEnv)) {
    $existingAdminId = Select-String -Path $backendEnv -Pattern "^ADMIN_ID=(.+)$" | Select-Object -First 1
    if ($existingAdminId) {
        $AdminId = $existingAdminId.Matches[0].Groups[1].Value
    }
}

if (-not $BotToken) {
    $BotToken = Read-Host "BOT_TOKEN"
}

if (-not $AdminId) {
    $AdminId = Read-Host "ADMIN_ID"
}

$backendLines = @(
    "BOT_TOKEN=$BotToken",
    "WEBAPP_URL=$webappUrl",
    "ADMIN_WEBAPP_URL=$adminUrl",
    "ADMIN_ID=$AdminId",
    "API_HOST=0.0.0.0",
    "API_PORT=8080",
    "TOP_UP_AMOUNT=1000",
    "DB_PATH=$dbPath"
)
[System.IO.File]::WriteAllLines($backendEnv, $backendLines, [System.Text.UTF8Encoding]::new($false))

$webappLines = @("VITE_API_BASE_URL=$apiUrl")
[System.IO.File]::WriteAllLines($webappEnv, $webappLines, [System.Text.UTF8Encoding]::new($false))

$adminLines = @("VITE_API_BASE_URL=$apiUrl")
[System.IO.File]::WriteAllLines($adminEnv, $adminLines, [System.Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "ngrok URLs are ready:"
Write-Host "API:     $apiUrl"
Write-Host "WebApp:  $webappUrl"
Write-Host "Admin:   $adminUrl"
Write-Host ""
Write-Host "Now run these commands in separate terminals:"
Write-Host "1) cd webapp; npm install; npm run build"
Write-Host "2) cd admin_webapp; npm install; npm run build"
Write-Host "3) cd backend; pip install -r requirements.txt; python main.py"
Write-Host ""
Write-Host "To stop tunnels, close the ngrok window or stop process PID $($process.Id)."
