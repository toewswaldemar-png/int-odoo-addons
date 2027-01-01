# SessionStart: meldet kurz, was in diesem Checkout fuer die Pruefung fehlt. Nur ASCII im Skript.

. "$PSScriptRoot\lib.ps1"

try {
    $null = Read-HookInput
    $root = $script:ProjectRoot
    $lines = New-Object System.Collections.ArrayList

    if (-not (Test-Path -LiteralPath (Join-Path $root '.git\hooks\pre-commit'))) {
        [void]$lines.Add('Der pre-commit-Hook ist in diesem Checkout nicht installiert: Commits laufen ohne Ruff und ESLint (docs/pruefautomatik_2026-10-02.md, Abschnitte 2 und 5).')
    }
    if ($null -eq (Find-PreCommit)) {
        [void]$lines.Add('Weder pre-commit noch Python 3 sind von hier aus startbar: Der Lint-Hook (H10) wird uebersprungen, der Hook H11 ebenfalls.')
    }

    $core = Join-Path $root 'docs\odoo'
    if (-not (Test-Path -LiteralPath $core)) {
        [void]$lines.Add('docs/odoo fehlt: Schritt 2 des Pruefablaufs (Core abgleichen, CLAUDE.md) ist hier nicht moeglich; die Dokumentation gilt nur als Konvention, nicht als Laufzeitnachweis.')
    } else {
        $expected = '7a74539a4aedf93e0a9d51064680b343477447aa'
        $headFile = Join-Path $core '.git\HEAD'
        if (Test-Path -LiteralPath $headFile) {
            $head = (Get-Content -LiteralPath $headFile -TotalCount 1).Trim()
            $sha = $head
            if ($head -match '^ref:\s*(.+)$') {
                $refFile = Join-Path $core ('.git\' + ($Matches[1] -replace '/', '\'))
                if (Test-Path -LiteralPath $refFile) { $sha = (Get-Content -LiteralPath $refFile -TotalCount 1).Trim() }
            }
            if ($sha -match '^[0-9a-f]{40}$' -and $sha -ne $expected) {
                [void]$lines.Add('docs/odoo steht auf ' + $sha.Substring(0, 10) + ', docs/odoo19_abweichungen.md verglich ' + $expected.Substring(0, 10) + ': Fundstellen vor einer Uebernahme in Code neu pruefen.')
            }
        }
    }

    if ($lines.Count -eq 0) { exit 0 }
    Send-Context 'SessionStart' @('Hinweise der Projekt-Hooks (.claude/hooks):' + "`n- " + ($lines -join "`n- "))
} catch {
    Exit-Quietly 'session_start' $_
}
