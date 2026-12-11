param(
    [ValidateRange(1024, 65535)][int]$WebPort = 3086,
    [ValidateRange(1024, 65535)][int]$ApiPort = 8066,
    [ValidateRange(1024, 65535)][int]$ModelPort = 8091,
    [string]$MiniLmDirectory,
    [string]$CivilEvidencePath,
    [switch]$WithoutModel = $true,
    [switch]$EnableGpuNlp,
    [switch]$PersistentHistory,
    [switch]$RestartBackend,
    [switch]$RestartWeb,
    [switch]$NoOpenBrowser
)

$ErrorActionPreference = 'Stop'
$protocol = 'research-workspace-v15'
$nlpEngine = if ($EnableGpuNlp) {
    'hybrid_gpu'
} elseif ($PSBoundParameters.ContainsKey('WithoutModel') -and $WithoutModel) {
    'lexical'
} elseif (!$WithoutModel) {
    'hybrid_gpu'
} else {
    'lexical'
}
$buildVersion = $protocol.Split('-')[-1]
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

function Get-LocalListener([int]$port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners | Where-Object LocalAddress -ne '127.0.0.1') {
        throw "Port $port has a listener that is not bound solely to 127.0.0.1. Select another port."
    }
    $listeners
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

$apiHeaders = @{'X-Hissiyat-Local-Research'='1'}
$apiOrigin = "http://127.0.0.1:$ApiPort"
$webOrigin = "http://127.0.0.1:$WebPort"
$apiListener = @(Get-LocalListener $ApiPort)
$webListener = @(Get-LocalListener $WebPort)
if ($webListener.Count -and $RestartWeb) {
    $webOwners = @($webListener.OwningProcess | Sort-Object -Unique)
    if ($webOwners.Count -ne 1) { throw 'Cannot verify the owner of the requested web port.' }
    $webOwner = Get-Process -Id $webOwners[0] -ErrorAction Stop
    $webDetails = Get-CimInstance Win32_Process -Filter "ProcessId=$($webOwner.Id)"
    $escapedFrontend = [regex]::Escape($frontend)
    if ($webDetails.Name -ne 'node.exe' -or $webDetails.CommandLine -notmatch ($escapedFrontend + '\\node_modules\\next\\dist\\')) {
        throw 'The web listener was not started by this checkout launcher. No process was stopped.'
    }
    $parentId = $webDetails.ParentProcessId
    Stop-Process -InputObject $webOwner -Force -ErrorAction Stop
    $webOwner.WaitForExit(6000) | Out-Null
    if ($parentId) {
        $parentDetails = Get-CimInstance Win32_Process -Filter "ProcessId=$parentId" -ErrorAction SilentlyContinue
        if ($parentDetails -and $parentDetails.Name -eq 'node.exe' -and $parentDetails.CommandLine -match ($escapedFrontend + '\\node_modules\\next\\dist\\bin\\next')) {
            Stop-Process -Id $parentId -Force -ErrorAction SilentlyContinue
        }
    }
    $webListener = @(Get-LocalListener $WebPort)
    if ($webListener.Count) { throw 'The web port is still occupied after the requested restart.' }
}
if ($webListener.Count) {
    $web = Get-LocalJson "$webOrigin/api/research/launcher"
    if ($web.build_version -ne $buildVersion -or $web.api_port -ne $ApiPort -or $web.web_port -ne $WebPort -or
        $civilFile -or $web.civil_archive_configured) {
        throw "The requested Hissiyat URL $webOrigin/tr is occupied by another application or an incompatible workspace. Close the previous Hissiyat workspace if it owns this address, then rerun the same command. The launcher did not stop a process or switch ports."
    }
}

$modelOrigin = "http://127.0.0.1:$ModelPort"
$health = { (Get-LocalJson "$modelOrigin/health").status -eq 'ok' }
$approvedModel = { (& $health) -and ((Get-LocalJson "$modelOrigin/v1/models").data.id -contains 'hissiyat-qwen3-1.7b') }
$modelProcess = $null
if ($WithoutModel) {
    Write-Host 'Starting the research workspace with Qwen disabled.'
} elseif (@(Get-LocalListener $ModelPort).Count) {
    if (!(& $approvedModel)) { throw "Port $ModelPort is in use but the approved Hissiyat model is not ready. Check the existing server or choose another model port." }
    Write-Host "Reusing Qwen at $modelOrigin"
} else {
    $modelScript = Join-Path $PSScriptRoot 'start-local-ai.ps1'
    $powershell = (Get-Process -Id $PID).Path
    $modelProcess = Start-LocalProcess 'model' $powershell @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $modelScript + '"'),'-Port',$ModelPort) $root
    Wait-Local 'Qwen' $approvedModel $modelProcess
}

$expectedModelStatus = if ($WithoutModel) { 'model_disabled' } else { 'ready' }
$getApiWorkspace = { Get-LocalJson "$apiOrigin/api/v1/local/workspace/capabilities" $apiHeaders }
$apiStatus = {
    $status = Get-LocalJson "$apiOrigin/api/v1/local/interpretation/status" $apiHeaders
    $workspace = & $getApiWorkspace
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        $workspace.workspace_protocol -eq $protocol -and $workspace.workspace_instance -cmatch '^[a-f0-9]{32}$' -and
        $workspace.durable_history_configured -eq [bool]$PersistentHistory -and
        ($workspace.nlp.configured_mode -eq $nlpEngine) -and
        (!$MiniLmDirectory -or $workspace.minilm_configured)
}
$webStatus = {
    $status = Get-LocalJson "$webOrigin/api/research-interpretation/status"
    $workspace = Get-LocalJson "$webOrigin/api/research/capabilities"
    $apiWorkspace = & $getApiWorkspace
    $runs = Get-LocalJson "$webOrigin/api/research/runs"
    $status.status -eq $expectedModelStatus -and $status.prompt_version -eq 'research_interpretation_v2' -and
        $workspace.workspace_proxy_protocol -eq $protocol -and $workspace.workspace_instance -cmatch '^[a-f0-9]{32}$' -and
        $workspace.workspace_instance -ceq $apiWorkspace.workspace_instance -and
        $null -ne $runs -and $null -ne $runs.PSObject.Properties['runs']
}

if ($RestartBackend -and $apiListener.Count) {
    # Restart only a listener this checkout's launcher created. Never infer
    # process ownership from a port or a successful health check alone.
    $owners = @($apiListener.OwningProcess | Sort-Object -Unique)
    if ($owners.Count -ne 1) { throw 'Cannot verify the owner of the requested backend port.' }
    $ownerProcess = Get-Process -Id $owners[0] -ErrorAction Stop
    $details = Get-CimInstance Win32_Process -Filter "ProcessId=$($ownerProcess.Id)"
    $escapedRoot = [regex]::Escape($root)
    $rootFlag = '(?:^|\s)--workspace-root\s+(?:"' + $escapedRoot + '"|' + $escapedRoot + ')(?:\s|$)'
    $currentOwners = @((Get-LocalListener $ApiPort).OwningProcess | Sort-Object -Unique)
    if ($details.Name -ne 'python.exe' -or $details.CommandLine -notmatch ('(?:^|\s)-m\s+app\.local_workspace\s+--port\s+' + $ApiPort + '(?:\s|$)') -or
        $details.CommandLine -notmatch $rootFlag -or $ownerProcess.HasExited -or
        $currentOwners.Count -ne 1 -or $currentOwners[0] -ne $ownerProcess.Id) {
        throw 'The backend listener was not started by this checkout launcher. No process was stopped.'
    }
    Stop-Process -InputObject $ownerProcess -ErrorAction Stop
    $ownerProcess.WaitForExit(6000) | Out-Null
    $apiListener = @(Get-LocalListener $ApiPort)
    if ($apiListener.Count) { throw 'The backend port is still occupied after the requested restart.' }
}

if ($apiListener.Count) {
    if (!(& $apiStatus)) { throw "Port $ApiPort has a different workspace version or configuration. Use -RestartBackend if this launcher owns it, or explicitly select free ports. No process was stopped." }
    Write-Host "Reusing local research backend at $apiOrigin"
} else {
    $apiArgs = @('-u','-m','app.local_workspace','--port',$ApiPort,'--model-port',$ModelPort,'--nlp-engine',$nlpEngine)
    if ($WithoutModel) { $apiArgs += '--without-model' }
    if ($PersistentHistory) { $apiArgs += '--persistent-history' }
    if ($MiniLmDirectory) {
        $miniLm = (Resolve-Path -LiteralPath $MiniLmDirectory).ProviderPath
        $apiArgs += @('--minilm', ('"' + $miniLm + '"'))
    }
    $apiArgs += @('--workspace-root', ('"' + $root + '"'))
    $prevUnbuf = [Environment]::GetEnvironmentVariable('PYTHONUNBUFFERED')
    $prevNlp = [Environment]::GetEnvironmentVariable('HISSIYAT_NLP_ENGINE')
    try {
        [Environment]::SetEnvironmentVariable('PYTHONUNBUFFERED', '1')
        [Environment]::SetEnvironmentVariable('HISSIYAT_NLP_ENGINE', $nlpEngine)
        $apiProcess = Start-LocalProcess 'api' $python $apiArgs $backend
    } finally {
        [Environment]::SetEnvironmentVariable('PYTHONUNBUFFERED', $prevUnbuf)
        [Environment]::SetEnvironmentVariable('HISSIYAT_NLP_ENGINE', $prevNlp)
    }
    Wait-Local 'Research API' $apiStatus $apiProcess
}

if ($webListener.Count) {
    if (!(& $webStatus)) { throw "Port $WebPort is in use without a working workspace. Choose a free -WebPort." }
    Write-Host "Reusing local workspace at $webOrigin"
} else {
    # Clear any leftover stale Turbopack dev cache for this port/version before starting next dev
    # so Next.js 16 never restores an out-of-sync HMR graph that causes full-page reload loops.
    $workspaceDistDir = Join-Path $frontend (".next-workspaces\$WebPort-$buildVersion")
    if (Test-Path -LiteralPath $workspaceDistDir) {
        Remove-Item -LiteralPath $workspaceDistDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    $webEnvironment = @{
        NEXT_TELEMETRY_DISABLED = '1'; HISSIYAT_WORKSPACE_DEV = '1'; HISSIYAT_WORKSPACE_WEB_PORT = "$WebPort"
        HISSIYAT_WORKSPACE_BUILD_VERSION = $buildVersion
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
$caps = & $getApiWorkspace
$trendsFlag = if ($caps.trends_api_configured) { 'ready' } else { 'not configured' }
$geminiFlag = if ($caps.gemini_api_configured) { "ready ($($caps.gemini_model))" } else { 'not configured' }
$nlpFlag = if ($caps.nlp.active_engine -like 'hybrid_gpu*') {
    "$($caps.nlp.active_engine) ($($caps.nlp.gpu_name) · $($caps.nlp.model_id))"
} else {
    "lexical_v1 (CPU — pass -EnableGpuNlp for local RTX GPU hybrid NLP)"
}
Write-Host "Live API status: Google Trends API = $trendsFlag | Gemini AI Event Analyst = $geminiFlag"
Write-Host "Local NLP engine: $nlpFlag"
Write-Host 'Wikimedia pageviews & edit bursts, Live Google Trends API (HISSIYAT_GOOGLE_TRENDS_API_KEY), AI Event Analyst (HISSIYAT_GEMINI_API_KEY), Live Public Discourse, Global Attention Map, and Text & Article Pattern Lab are available.'
if ($PersistentHistory) {
    # Probe an empty, random history owner with a read-only request. The runs
    # route checks the actual history table even if generic readiness is green.
    $probeOwner = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $history = Get-LocalJson "$apiOrigin/api/v1/local/workspace/runs" ($apiHeaders + @{'X-Hissiyat-History-Owner'=$probeOwner})
    if (!$history -or $history.history_error -or $null -eq $history.PSObject.Properties['runs']) {
        Write-Warning 'Saved history is unavailable. Research can run, but results remain temporary until the local PostgreSQL history store is available.'
    } else {
        Write-Host 'Saved research history is available. Use the same browser profile to reopen results.'
    }
} else {
    Write-Host 'Saved history is disabled. Start with -PersistentHistory to save results to the local PostgreSQL store.'
}
Write-Host "Logs for services started now: $logs"
if (!$NoOpenBrowser) { Start-Process "$webOrigin/tr" }
