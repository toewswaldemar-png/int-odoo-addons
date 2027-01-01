# Gemeinsame Helfer der Claude-Code-Hooks dieses Repos (Windows PowerShell 5.1).
#
# Grundsatz (CLAUDE.md): Das Repo definiert keine eigenen Odoo-Regeln. Die Hooks pruefen nur,
# was Odoo oder die Projektwerkzeuge selbst vorgeben (docs/odoo19_reference, docs/pruefautomatik_*,
# docs/int_filemanager_*), und verweisen auf die Originalquellen statt sie zusammenzufassen.
#
# Hooks laufen mit `powershell.exe`; die Skripte brauchen weder Python noch Git noch Bash.

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$script:Utf8 = New-Object System.Text.UTF8Encoding($false)
$script:ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# Das Muster-Schluesselwort der Dokumentation fuer den oeffentlichen Beispiel-Schluessel
# (docs/odoo19_reference/external_api.md); er ist kein Geheimnis.
$script:DocSampleKey = '6578616d706c65206a736f6e20617069206b6579'

function Read-HookInput {
    $reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $script:Utf8)
    $raw = $reader.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    return ($raw | ConvertFrom-Json)
}

function Write-Out([string]$Text) {
    $bytes = $script:Utf8.GetBytes($Text)
    $out = [Console]::OpenStandardOutput()
    $out.Write($bytes, 0, $bytes.Length)
    $out.Flush()
}

function Get-Prop($Object, [string]$Name) {
    if ($null -eq $Object) { return $null }
    $p = $Object.PSObject.Properties[$Name]
    if ($null -eq $p) { return $null }
    return $p.Value
}

# Pfad relativ zum Repo-Wurzelverzeichnis mit Schraegstrichen; ausserhalb des Repos bleibt er absolut.
function Get-RelPath([string]$Path) {
    if (-not $Path) { return '' }
    $n = $Path -replace '\\', '/'
    $root = ($script:ProjectRoot -replace '\\', '/').TrimEnd('/') + '/'
    if ($n.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { return $n.Substring($root.Length) }
    return $n
}

function Get-Hash([string]$Text) {
    $sha = New-Object System.Security.Cryptography.SHA1CryptoServiceProvider
    return ([BitConverter]::ToString($sha.ComputeHash($script:Utf8.GetBytes($Text))) -replace '-', '').ToLower()
}

function Get-SessionDir([string]$SessionId) {
    if (-not $SessionId) { $SessionId = 'ohne-sitzung' }
    $dir = Join-Path $env:TEMP ('claude-hooks-int-odoo\' + (Get-Hash $SessionId))
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    return $dir
}

# $true nur beim ersten Aufruf je Sitzung und Schluessel.
function Test-Once([string]$SessionId, [string]$Key) {
    $marker = Join-Path (Get-SessionDir $SessionId) ((Get-Hash $Key) + '.once')
    if (Test-Path -LiteralPath $marker) { return $false }
    Set-Content -LiteralPath $marker -Value $Key -Encoding UTF8
    return $true
}

# PreToolUse: Entscheidung "deny" oder "ask" mit Begruendung.
function Send-Decision([string]$Decision, [string]$Reason) {
    $o = @{ hookSpecificOutput = @{
        hookEventName            = 'PreToolUse'
        permissionDecision       = $Decision
        permissionDecisionReason = $Reason
    } }
    Write-Out ($o | ConvertTo-Json -Compress -Depth 6)
    exit 0
}

# Kontext fuer das Modell (PreToolUse, PostToolUse, SessionStart).
function Send-Context([string]$EventName, [string[]]$Texts) {
    $Texts = @($Texts | Where-Object { $_ })
    if ($Texts.Count -eq 0) { exit 0 }
    $o = @{ hookSpecificOutput = @{
        hookEventName     = $EventName
        additionalContext = ($Texts -join "`n`n")
    } }
    Write-Out ($o | ConvertTo-Json -Compress -Depth 6)
    exit 0
}

# Meldung nur fuer den Nutzer (Stop).
function Send-SystemMessage([string]$Text) {
    Write-Out (@{ systemMessage = $Text } | ConvertTo-Json -Compress -Depth 4)
    exit 0
}

# Fremdprogramm mit Zeitgrenze; liefert ExitCode, Output und TimedOut.
function Invoke-Native([string]$Exe, [string[]]$Arguments, [int]$TimeoutSec = 100) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (@($Arguments) | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' '
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $script:ProjectRoot
    $p = [System.Diagnostics.Process]::Start($psi)
    $so = $p.StandardOutput.ReadToEndAsync()
    $se = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($TimeoutSec * 1000)) {
        try { $p.Kill() } catch {}
        return @{ ExitCode = -1; Output = 'Zeitueberschreitung'; TimedOut = $true }
    }
    return @{ ExitCode = $p.ExitCode; Output = ($so.Result + $se.Result); TimedOut = $false }
}

# Echtes Python 3 (der Store-Platzhalter in WindowsApps liefert Exit-Code ungleich 0).
function Find-Python {
    foreach ($name in @('py', 'python', 'python3')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($null -eq $cmd) { continue }
        try {
            $r = Invoke-Native $cmd.Source @('--version') 10
            if ($r.ExitCode -eq 0 -and $r.Output -match 'Python 3') { return $cmd.Source }
        } catch {}
    }
    return $null
}

# pre-commit als Programm oder als Python-Modul; $null, wenn nicht vorhanden.
function Find-PreCommit {
    $cmd = Get-Command 'pre-commit' -ErrorAction SilentlyContinue
    if ($null -ne $cmd) { return @{ Exe = $cmd.Source; Prefix = @() } }
    $py = Find-Python
    if ($null -ne $py) {
        try {
            $r = Invoke-Native $py @('-m', 'pre_commit', '--version') 20
            if ($r.ExitCode -eq 0) { return @{ Exe = $py; Prefix = @('-m', 'pre_commit') } }
        } catch {}
    }
    return $null
}

# Liste der Dateien, die in dieser Sitzung unter int_filemanager/ geaendert wurden (fuer den Stop-Hook).
function Add-EditedFile([string]$SessionId, [string]$Rel) {
    $f = Join-Path (Get-SessionDir $SessionId) 'edited.txt'
    Add-Content -LiteralPath $f -Value $Rel -Encoding UTF8
}

function Get-EditedFiles([string]$SessionId) {
    $f = Join-Path (Get-SessionDir $SessionId) 'edited.txt'
    if (-not (Test-Path -LiteralPath $f)) { return @() }
    return @(Get-Content -LiteralPath $f -Encoding UTF8 | Where-Object { $_ } | Sort-Object -Unique)
}

# Letzte Verteidigungslinie: ein Fehler im Hook darf nie die Arbeit blockieren.
function Exit-Quietly([string]$Where, $ErrorRecord) {
    $msg = "Hook $Where ist selbst fehlgeschlagen und wurde uebersprungen: " + $ErrorRecord.Exception.Message
    Write-Out (@{ systemMessage = $msg } | ConvertTo-Json -Compress -Depth 4)
    exit 0
}
