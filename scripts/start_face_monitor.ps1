[CmdletBinding()]
param(
    [int]$Camera = 1,
    [string]$ServoPort = "",
    [string]$DisplayPort = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

trap {
    Write-Host "Face monitor startup failed: $($_.Exception.Message)" -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

$publishRoot = Split-Path -Parent $PSScriptRoot
$workspaceRoot = Split-Path -Parent (Split-Path -Parent $publishRoot)
$localTrackingScript = Join-Path $workspaceRoot "hardware\person-tracking-monitor\pc\live_face_tracking.py"
$localFixedMonitorScript = Join-Path $workspaceRoot "face_monitor\face_monitor.py"

if ((Test-Path -LiteralPath $localTrackingScript) -and (Test-Path -LiteralPath $localFixedMonitorScript)) {
    $trackingScript = $localTrackingScript
    $fixedMonitorScript = $localFixedMonitorScript
    $source = "local-private-profile"
} else {
    $trackingScript = Join-Path $publishRoot "hardware\person-tracking-monitor\pc\live_face_tracking.py"
    $fixedMonitorScript = Join-Path $publishRoot "face_monitor.py"
    $source = "published-copy"
}

$pythonPath = if (Test-Path -LiteralPath "D:\pycharm\python.exe") {
    "D:\pycharm\python.exe"
} else {
    (Get-Command python -ErrorAction Stop).Source
}

$serialPorts = @()
try {
    $portProbe = "from serial.tools import list_ports; [print(p.device, p.vid or 0, p.pid or 0, p.description, sep='|') for p in list_ports.comports()]"
    $portLines = @(& $pythonPath -c $portProbe)
    if ($LASTEXITCODE -ne 0) {
        throw "PySerial port probe failed with exit code $LASTEXITCODE"
    }
    $serialPorts = @($portLines | ForEach-Object {
        $parts = $_ -split "\|", 4
        [pscustomobject]@{
            device = $parts[0]
            vid = [int]$parts[1]
            pid = [int]$parts[2]
            description = $parts[3]
        }
    })
} catch {
    Write-Warning "Serial-port enumeration failed; using external-camera-only mode."
}

if (-not $DisplayPort) {
    $displayDevice = $serialPorts | Where-Object {
        ($_.vid -eq 0x2341 -and $_.pid -eq 0x0043) -or $_.description -match "Arduino.*UNO"
    } | Select-Object -First 1
    if ($displayDevice) {
        $DisplayPort = $displayDevice.device
    }
}

if (-not $ServoPort) {
    $servoVids = @(0x1A86, 0x303A, 0x10C4, 0x0403)
    $servoDevice = $serialPorts | Where-Object {
        $_.device -ne $DisplayPort -and
        ($_.vid -in $servoVids -or $_.description -match "CH340|CP210|USB-SERIAL")
    } | Select-Object -First 1
    if ($servoDevice) {
        $ServoPort = $servoDevice.device
    }
}

if ($ServoPort) {
    $mode = "integrated-ptz"
    $scriptPath = $trackingScript
    $arguments = @(
        $trackingScript,
        "--camera", "$Camera",
        "--port", $ServoPort,
        "--invert-pan",
        "--rotate", "none"
    )
    if ($DisplayPort) {
        $arguments += @("--display-port", $DisplayPort)
    }
} else {
    $mode = "external-camera-only"
    $scriptPath = $fixedMonitorScript
    $arguments = @($fixedMonitorScript, "monitor", "--camera", "$Camera")
}

$launch = [ordered]@{
    mode = $mode
    source = $source
    camera = $Camera
    servo_port = $ServoPort
    display_port = $DisplayPort
    python = $pythonPath
    script = $scriptPath
    arguments = $arguments
}

if ($DryRun) {
    $launch | ConvertTo-Json -Depth 4
    exit 0
}

if ($mode -eq "integrated-ptz") {
    Write-Host "Starting integrated PTZ tracking: external camera $Camera, servo $ServoPort, display $DisplayPort"
} else {
    Write-Host "ESP32 servo port not detected; starting stranger monitor with external camera $Camera."
    Write-Host "The launcher will not fall back to the built-in camera 0."
}

& $pythonPath @arguments
$monitorExit = $LASTEXITCODE
if ($monitorExit -ne 0) {
    Write-Host "Face monitor exited with code $monitorExit." -ForegroundColor Red
    Read-Host "Press Enter to close"
}
exit $monitorExit
