param(
    [ValidateRange(1024, 65535)][int]$WebPort = 3084,
    [ValidateRange(1024, 65535)][int]$ApiPort = 8064,
    [ValidateRange(1024, 65535)][int]$ModelPort = 8091,
    [string]$MiniLmDirectory,
    [string]$CivilEvidencePath,
    [switch]$WithoutModel,
    [switch]$PersistentHistory,
    [switch]$NoOpenBrowser
)

$ErrorActionPreference = 'Stop'
$protocol = 'research-workspace-v5'
$useDefaultPorts = !$PSBoundParameters.ContainsKey('WebPort') -and !$PSBoundParameters.ContainsKey('ApiPort')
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
    $powershell = (Get-Process -Id $PID).Path
    $modelProcess = Start-LocalProcess 'model' $powershell @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $modelScript + '"'),'-Port',$ModelPort) $root
    Wait-Local 'Qwen' $approvedModel $modelProcess
}

$expectedModelStatus = if ($WithoutModel) { 'model_disabled' } else { 'ready' }
$apiHeaders = @{'X-Hissiyat-Local-Research'='1'}
$apiOrigin = "http://127.0.0.1:$ApiPort"
$webOrigin = "http://127.0.0.1:$WebPort"
$getApiWorkspace = { Get-LocalJson "$apiOrigin/api/v1/local/workspace/capabilities" $apiHeaders }
$apiStatus = {
    $status = Get-LocalJson "$apiOrigin/api/v1/local/interpretation/status" $apiHeaders
    $workspace = & $getApiWorkspace
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        $workspace.workspace_protocol -eq $protocol -and $workspace.workspace_instance -cmatch '^[a-f0-9]{32}$' -and
        $workspace.durable_history_configured -eq [bool]$PersistentHistory
}
$webStatus = {
    $status = Get-LocalJson "$webOrigin/api/research-interpretation/status"
    $workspace = Get-LocalJson "$webOrigin/api/research/capabilities"
    $apiWorkspace = & $getApiWorkspace
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        $workspace.workspace_proxy_protocol -eq $protocol -and $workspace.workspace_instance -cmatch '^[a-f0-9]{32}$' -and
        $workspace.workspace_instance -ceq $apiWorkspace.workspace_instance
}
$apiInUse = Test-Listening $ApiPort
$webInUse = Test-Listening $WebPort
if (($apiInUse -and !(& $apiStatus)) -or ($webInUse -and ($civilFile -or !$apiInUse -or !(& $webStatus)))) {
    if (!$useDefaultPorts) { throw 'The requested ports belong to a different workspace, API version, or model mode. Select free -WebPort and -ApiPort values.' }
    # Leave the old process and its in-memory research history available.
    $found = $false
    $baseWebPort = $WebPort
    $baseApiPort = $ApiPort
    $freePair = $null
    for ($offset = 1; $offset -le 20; $offset++) {
        $candidateWeb = $baseWebPort + $offset
        $candidateApi = $baseApiPort + $offset
        if ($ModelPort -in @($candidateWeb, $candidateApi)) { continue }
        $listeners = @(Get-NetTCPConnection -LocalPort $candidateWeb,$candidateApi -State Listen -ErrorAction SilentlyContinue)
        if (!$listeners.Count -and !$freePair) { $freePair = @($candidateWeb, $candidateApi) }
        if ($civilFile -or @($listeners.LocalPort | Sort-Object -Unique).Count -ne 2 -or
            ($listeners | Where-Object LocalAddress -ne '127.0.0.1')) { continue }
        $apiOrigin = "http://127.0.0.1:$candidateApi"
        $webOrigin = "http://127.0.0.1:$candidateWeb"
        if ((& $apiStatus) -and (& $webStatus)) {
            $WebPort, $ApiPort = $candidateWeb, $candidateApi
            $found = $true
            break
        }
    }
    if (!$found) {
        if (!$freePair) { throw 'No free default workspace port pair was found. Select free -WebPort and -ApiPort values.' }
        $WebPort, $ApiPort = $freePair
        $apiOrigin = "http://127.0.0.1:$ApiPort"
        $webOrigin = "http://127.0.0.1:$WebPort"
    }
    Write-Host "The existing workspace was preserved. Using a compatible workspace at $webOrigin"
}

if (Test-Listening $ApiPort) {
    if (!(& $apiStatus)) { throw "Port $ApiPort has a different workspace version or model mode. Restart that workspace or select free -ApiPort and -WebPort values." }
    Write-Host "Reusing local research backend at $apiOrigin"
} else {
    $apiArgs = @('-m','app.local_workspace','--port',$ApiPort,'--model-port',$ModelPort)
    if ($WithoutModel) { $apiArgs += '--without-model' }
    if ($PersistentHistory) { $apiArgs += '--persistent-history' }
    if ($MiniLmDirectory) {
        $miniLm = (Resolve-Path -LiteralPath $MiniLmDirectory).ProviderPath
        $apiArgs += @('--minilm', ('"' + $miniLm + '"'))
    }
    $apiProcess = Start-LocalProcess 'api' $python $apiArgs $backend
    Wait-Local 'Research API' $apiStatus $apiProcess
}

if (Test-Listening $WebPort) {
    if (!(& $webStatus)) { throw "Port $WebPort is in use without a working workspace. Choose a free -WebPort." }
    Write-Host "Reusing local workspace at $webOrigin"
} else {
    $webEnvironment = @{
        NEXT_TELEMETRY_DISABLED = '1'; HISSIYAT_WORKSPACE_DEV = '1'; HISSIYAT_WORKSPACE_WEB_PORT = "$WebPort"
        HISSIYAT_WORKSPACE_BUILD_VERSION = $protocol.Split('-')[-1]
        HISSIYAT_LOCAL_RESEARCH = '1'; HISSIYAT_LOCAL_RESEARCH_PORT = "$ApiPort"; HISSIYAT_LOCAL_ANALYSIS_PORT = "$ApiPort"
        HISSIYAT_LOCAL_TEXT_ANALYSIS = '1'; HISSIYAT_RESEARCH_PREVIEW = '1'; HISSIYAT_DEMO_API_ORIGIN = $apiOrigin
        HISSIYAT_CIVIL_AGGREGATE_FILE = $civilFile
    }
    $previousEnvironment = @{}
    try {
        foreach ($name in $webEnvironment.Keys) {
            $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
            [Environment]::SetEnvironmentVariable($name, $webEnvironment[$name])
        }
        $webProcess = Start-LocalProcess 'web' $node.Source @(('"' + $next + '"'),'dev','--hostname','127.0.0.1','--port',$WebPort) $frontend
    } finally {
        foreach ($name in $previousEnvironment.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name])
        }
    }
    Wait-Local 'Workspace' $webStatus $webProcess
}

Write-Host "Hissiyat is ready: $webOrigin/tr"
Write-Host 'Wikimedia pageviews, Trends CSV and cross-source research are available. No Google Trends live permit is granted.'
if ($PersistentHistory) { Write-Host 'Saved history is configured. Saving requires a reachable, migrated local PostgreSQL database.' }
Write-Host "Logs for services started now: $logs"
if (!$NoOpenBrowser) { Start-Process "$webOrigin/tr" }
