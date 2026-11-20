param(
    [ValidateRange(1024, 65535)][int]$WebPort = 3084,
    [ValidateRange(1024, 65535)][int]$ApiPort = 8064,
    [ValidateRange(1024, 65535)][int]$ModelPort = 8091,
    [string]$MiniLmDirectory,
    [string]$CivilEvidencePath,
    [switch]$WithoutModel,
    [switch]$NoOpenBrowser
)

$ErrorActionPreference = 'Stop'
if (@($WebPort, $ApiPort, $ModelPort | Select-Object -Unique).Count -ne 3) {
    throw 'Web, API and model ports must be different.'
}
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$civilFile = ''
if ($CivilEvidencePath) {
    if (!(Test-Path -LiteralPath $CivilEvidencePath -PathType Leaf)) { throw 'The saved B4B aggregate file is unavailable.' }
    $civilFile = (Get-Item -LiteralPath $CivilEvidencePath).FullName
    if ($civilFile.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Keep the saved B4B aggregate file outside the project checkout.'
    }
}
$python = Join-Path $backend '.venv\Scripts\python.exe'
$next = Join-Path $frontend 'node_modules\next\dist\bin\next'
$node = Get-Command node.exe -ErrorAction SilentlyContinue
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Backend virtual environment is missing. See README.md.' }
if (!$node -or !(Test-Path -LiteralPath $next -PathType Leaf)) { throw 'Node.js or local frontend dependencies are missing. See README.md.' }
$logs = Join-Path ([IO.Path]::GetTempPath()) ('hissiyat-workspace-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $logs | Out-Null

function Get-LocalJson([string]$uri, [hashtable]$headers = @{}) {
    try { Invoke-RestMethod -Uri $uri -Headers $headers -TimeoutSec 6 -MaximumRedirection 0 -ErrorAction Stop }
    catch { $null }
}

function Test-Listening([int]$port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners | Where-Object LocalAddress -ne '127.0.0.1') {
        throw "Port $port has a listener that is not bound solely to 127.0.0.1. Select another port."
    }
    $listeners.Count -gt 0
}

function Start-LocalProcess($name, $executable, $arguments, $directory) {
    Start-Process -FilePath $executable -ArgumentList $arguments -WorkingDirectory $directory -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.err.log")
}

function Wait-Local([string]$name, [scriptblock]$check, $process) {
    $deadline = [DateTime]::UtcNow.AddSeconds(75)
    do {
        if (& $check) { return }
        if ($process -and $process.HasExited) { break }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "$name did not become ready. Check the port, existing dependencies and logs under $logs."
}

if ($civilFile -and (Test-Listening $WebPort)) {
    throw 'The frontend is already running. Use a free web port to open the saved B4B aggregate.'
}

$modelOrigin = "http://127.0.0.1:$ModelPort"
$health = { (Get-LocalJson "$modelOrigin/health").status -eq 'ok' }
$approvedModel = { (& $health) -and ((Get-LocalJson "$modelOrigin/v1/models").data.id -contains 'hissiyat-qwen3-1.7b') }
$modelProcess = $null
if ($WithoutModel) {
    Write-Host 'Starting the research workspace with Qwen disabled.'
} elseif (Test-Listening $ModelPort) {
    if (!(& $approvedModel)) { throw "Port $ModelPort is in use but the approved Hissiyat model is not ready. Check the existing server or choose another model port." }
    Write-Host "Reusing Qwen at $modelOrigin"
} else {
    $modelScript = Join-Path $PSScriptRoot 'start-local-ai.ps1'
    $powershell = (Get-Command powershell.exe).Source
    $modelProcess = Start-LocalProcess 'model' $powershell @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $modelScript + '"'),'-Port',$ModelPort) $root
    Wait-Local 'Qwen' $approvedModel $modelProcess
}

$apiOrigin = "http://127.0.0.1:$ApiPort"
$expectedModelStatus = if ($WithoutModel) { 'model_disabled' } else { 'ready' }
$apiStatus = {
    $status = Get-LocalJson "$apiOrigin/api/v1/local/interpretation/status" @{'X-Hissiyat-Local-Research'='1'}
    $workspace = Get-LocalJson "$apiOrigin/api/v1/local/workspace/capabilities" @{'X-Hissiyat-Local-Research'='1'}
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        ($null -ne $workspace -and $workspace.PSObject.Properties.Name -contains 'minilm_configured')
}
if (Test-Listening $ApiPort) {
    if (!(& $apiStatus)) { throw "Port $ApiPort has a different workspace version or model mode. Restart that workspace or select free -ApiPort and -WebPort values." }
    Write-Host "Reusing local research backend at $apiOrigin"
} else {
    $apiArgs = @('-m','app.local_workspace','--port',$ApiPort,'--model-port',$ModelPort)
    if ($WithoutModel) { $apiArgs += '--without-model' }
    if ($MiniLmDirectory) {
        $miniLm = (Resolve-Path -LiteralPath $MiniLmDirectory).ProviderPath
        $apiArgs += @('--minilm', ('"' + $miniLm + '"'))
    }
    $apiProcess = Start-LocalProcess 'api' $python $apiArgs $backend
    Wait-Local 'Research API' $apiStatus $apiProcess
}

$webOrigin = "http://127.0.0.1:$WebPort"
$webStatus = {
    $status = Get-LocalJson "$webOrigin/api/research-interpretation/status"
    $workspace = Get-LocalJson "$webOrigin/api/research/capabilities"
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        ($null -ne $workspace -and $workspace.PSObject.Properties.Name -contains 'minilm_configured')
}
if (Test-Listening $WebPort) {
    if (!(& $webStatus)) { throw "Port $WebPort is in use without a working workspace. Choose a free -WebPort." }
    Write-Host "Reusing local workspace at $webOrigin"
} else {
    $env:NEXT_TELEMETRY_DISABLED = '1'
    $env:HISSIYAT_WORKSPACE_DEV = '1'
    $env:HISSIYAT_WORKSPACE_WEB_PORT = "$WebPort"
    $env:HISSIYAT_LOCAL_RESEARCH = '1'
    $env:HISSIYAT_LOCAL_RESEARCH_PORT = "$ApiPort"
    $env:HISSIYAT_LOCAL_ANALYSIS_PORT = "$ApiPort"
    $env:HISSIYAT_LOCAL_TEXT_ANALYSIS = '1'
    $env:HISSIYAT_RESEARCH_PREVIEW = '1'
    $env:HISSIYAT_DEMO_API_ORIGIN = $apiOrigin
    $previousCivilFile = $env:HISSIYAT_CIVIL_AGGREGATE_FILE
    try {
        $env:HISSIYAT_CIVIL_AGGREGATE_FILE = $civilFile
        $webProcess = Start-LocalProcess 'web' $node.Source @(('"' + $next + '"'),'dev','--hostname','127.0.0.1','--port',$WebPort) $frontend
    } finally {
        $env:HISSIYAT_CIVIL_AGGREGATE_FILE = $previousCivilFile
    }
    Wait-Local 'Workspace' $webStatus $webProcess
}

Write-Host "Hissiyat is ready: $webOrigin/tr"
Write-Host 'Trends CSV, verified cases and simulations are available. This launcher grants no live provider permits.'
Write-Host "Logs for services started now: $logs"
if (!$NoOpenBrowser) { Start-Process "$webOrigin/tr" }
