# PostToolUse-Dispatcher (Matcher: Edit|Write): prueft die gerade geaenderte Datei auf das, was
# Odoo oder die Projektwerkzeuge selbst vorgeben, und meldet Befunde als Kontext zurueck.
# Es wird nichts blockiert und nichts umgeschrieben: Reihenfolgen wie "Modell zuerst, ACL danach"
# sind legitim, und Odoo verbietet das Umformatieren bestehender Dateien (docs/pruefautomatik_2026-10-02.md).
# Jeder Befund erscheint je Sitzung nur einmal. Nur ASCII im Skript.

. "$PSScriptRoot\lib.ps1"

try {
    $in = Read-HookInput
    if ($null -eq $in) { exit 0 }
    $ti = Get-Prop $in 'tool_input'
    $sid = [string](Get-Prop $in 'session_id')
    $rel = Get-RelPath ([string](Get-Prop $ti 'file_path'))
    if (-not $rel -or $rel -match '^([A-Za-z]:|/)') { exit 0 }   # ausserhalb des Repos

    $root = $script:ProjectRoot
    $abs = Join-Path $root ($rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $abs)) { exit 0 }

    if ($rel -match '^int_filemanager/') { Add-EditedFile $sid $rel }

    $notes = New-Object System.Collections.ArrayList
    function Add-Note([string]$Code, [string]$Text) {
        if (Test-Once $sid ('note:' + $Code + ':' + (Get-Hash $Text))) {
            [void]$notes.Add('Hook-Pruefung ' + $Code + ' (' + $rel + '): ' + $Text)
        }
    }
    function Read-Text([string]$Path) { return [System.IO.File]::ReadAllText($Path, $script:Utf8) }

    # ---- H6: Testdatei muss in tests/__init__.py importiert sein, sonst laufen null Tests.
    if ($rel -match '^([^/]+)/tests/(test_[^/]+)\.py$') {
        $mod = $Matches[1]; $name = $Matches[2]
        $init = Join-Path $root "$mod\tests\__init__.py"
        if (-not (Test-Path -LiteralPath $init)) {
            Add-Note 'H6' "$mod/tests/__init__.py fehlt; ohne Import laufen die Tests nicht (docs/odoo19_reference/backend/testing.md)."
        } else {
            $it = Read-Text $init
            $found = $false
            foreach ($m in [regex]::Matches($it, '(?ms)^\s*from\s+\.\s+import\s+(\([^)]*\)|[^\r\n]*)')) {
                if ($m.Groups[1].Value -match ('\b' + [regex]::Escape($name) + '\b')) { $found = $true }
            }
            if (-not $found) {
                Add-Note 'H6' "$name ist in $mod/tests/__init__.py nicht importiert; Odoo fuehrt sie dann nicht aus (testing.md; docs/int_filemanager_erkenntnisse.md, Abschnitt 7)."
            }
        }
    }

    # ---- H7: Manifest (docs/pruefautomatik_2026-10-02.md Abschnitt 3: test_manifests; backend/module.md).
    if ($rel -match '^([^/]+)/__manifest__\.py$') {
        $mod = $Matches[1]
        $text = Read-Text $abs
        $code = (($text -split "`r?`n") | ForEach-Object { $_ -replace '\s#.*$', '' -replace '^\s*#.*$', '' }) -join "`n"
        $allowed = @('name', 'version', 'description', 'summary', 'author', 'website', 'license', 'category',
            'depends', 'data', 'demo', 'auto_install', 'external_dependencies', 'application', 'assets',
            'installable', 'maintainer', 'pre_init_hook', 'post_init_hook', 'uninstall_hook', 'sequence',
            'active', 'icon', 'cloc_exclude', 'test')
        $keys = @([regex]::Matches($code, '(?m)^    ["'']([A-Za-z_]+)["'']\s*:') | ForEach-Object { $_.Groups[1].Value })
        $unknown = @($keys | Where-Object { $allowed -notcontains $_ })
        if ($unknown.Count -gt 0) {
            Add-Note 'H7' ('Schluessel nicht in der lokalen Dokumentationsliste: ' + ($unknown -join ', ') + '. Ein unbekannter Schluessel laesst test_manifests fehlschlagen; die Liste ist moeglicherweise unvollstaendig, gegen odoo/modules/module.py pruefen.')
        }
        $defaults = @()
        if ($code -match '(?m)^    ["'']application["'']\s*:\s*False\b') { $defaults += 'application' }
        if ($code -match '(?m)^    ["'']auto_install["'']\s*:\s*False\b') { $defaults += 'auto_install' }
        if ($code -match '(?m)^    ["'']demo["'']\s*:\s*\[\s*\]') { $defaults += 'demo' }
        if ($code -match '(?m)^    ["'']data["'']\s*:\s*\[\s*\]') { $defaults += 'data' }
        foreach ($k in @('summary', 'description', 'author')) {
            if ($code -match ('(?m)^    ["'']' + $k + '["'']\s*:\s*(""|'''')')) { $defaults += $k }
        }
        if ($defaults.Count -gt 0) {
            Add-Note 'H7' ('Diese Schluessel stehen auf dem Standardwert und muessen entfernt werden (test_manifests): ' + ($defaults -join ', ') + '.')
        }
        $dm = [regex]::Match($code, '(?s)["'']data["'']\s*:\s*\[(.*?)\]')
        if ($dm.Success) {
            $missing = @()
            foreach ($e in [regex]::Matches($dm.Groups[1].Value, '["'']([^"'']+)["'']')) {
                $p = Join-Path $root ($mod + '\' + ($e.Groups[1].Value -replace '/', '\'))
                if (-not (Test-Path -LiteralPath $p)) { $missing += $e.Groups[1].Value }
            }
            if ($missing.Count -gt 0) {
                Add-Note 'H7' ('Dateien aus "data" fehlen im Modul: ' + ($missing -join ', ') + '. Odoo bricht die Installation damit ab.')
            }
        }
        $testDir = Join-Path $root "$mod\static\tests"
        if ((Test-Path -LiteralPath $testDir) -and @(Get-ChildItem -LiteralPath $testDir -Recurse -Filter '*.test.js' -ErrorAction SilentlyContinue).Count -gt 0 -and $code -notmatch 'web\.assets_unit_tests') {
            Add-Note 'H7' 'Es gibt *.test.js unter static/tests, aber keinen Eintrag im Bundle web.assets_unit_tests (docs/odoo19_reference/frontend/unit_testing.md).'
        }
        if ($mod -eq 'int_filemanager' -and $keys -contains 'external_dependencies') {
            Add-Note 'H7' 'int_filemanager laesst external_dependencies bewusst leer; Programme werden zur Laufzeit gesucht (docs/int_filemanager_volltextsuche_ocr.md, Abschnitt 8).'
        }
    }

    # ---- H8: neues Modell braucht eine ACL-Zeile (backend/security.md; erkenntnisse Abschnitt 4).
    if ($rel -match '^([^/]+)/(models|wizard)/[^/]+\.py$') {
        $mod = $Matches[1]
        $names = @()
        $bases = ''
        foreach ($ln in ((Read-Text $abs) -split "`r?`n")) {
            if ($ln -match '^class\s+\w+\(([^)]*)\)') { $bases = $Matches[1] }
            elseif ($ln -match '^\s+_name\s*=\s*["'']([a-z0-9_.]+)["'']') {
                if ($bases -notmatch 'AbstractModel') { $names += $Matches[1] }
            }
        }
        if ($names.Count -gt 0) {
            $csv = Join-Path $root "$mod\security\ir.model.access.csv"
            if (-not (Test-Path -LiteralPath $csv)) {
                Add-Note 'H8' "$mod/security/ir.model.access.csv fehlt; ohne ACL-Zeile hat niemand Zugriff auf $($names -join ', ') (backend/security.md)."
            } else {
                $ct = Read-Text $csv
                $noAcl = @()
                foreach ($n in $names) {
                    if ($ct -notmatch ('(?m)(^|,)model_' + [regex]::Escape(($n -replace '\.', '_')) + '(,|\r?$)')) { $noAcl += $n }
                }
                if ($noAcl.Count -gt 0) {
                    Add-Note 'H8' ('Keine ACL-Zeile in ir.model.access.csv fuer: ' + ($noAcl -join ', ') + ' (auch Transient-Modelle brauchen eine, docs/int_filemanager_erkenntnisse.md, Abschnitt 4).')
                }
            }
        }
    }

    # ---- H19: Gast-Routen des Freigabe-Controllers (docs/int_filemanager_freigabe_links.md, Abschnitt 3).
    if ($rel -eq 'int_filemanager/controllers/int_filemanager_share.py') {
        $text = Read-Text $abs
        $bad = @()
        foreach ($m in [regex]::Matches($text, '(?s)@http\.route\((.*?)\)\s*\r?\n\s*def\s+(\w+)')) {
            $routeArgs = $m.Groups[1].Value
            $fn = $m.Groups[2].Value
            if ($routeArgs -notmatch 'type\s*=\s*["'']http["'']') { $bad += "$fn: type=""http"" fehlt" }
            if ($routeArgs -notmatch 'save_session\s*=\s*False') { $bad += "$fn: save_session=False fehlt" }
            if ($routeArgs -match 'POST' -and $routeArgs -notmatch 'csrf\s*=\s*False') { $bad += "$fn: csrf=False fehlt (POST)" }
        }
        if ($text -notmatch 'update_env\(\s*user\s*=') { $bad += 'kein request.update_env(user=...) auf den oeffentlichen Benutzer' }
        if ($bad.Count -gt 0) {
            Add-Note 'H19' ('Pflichtmerkmale der Gast-Routen verletzt: ' + ($bad -join '; ') + '.')
        }
    }

    # ---- H14: Eintraege in docs/odoo19_abweichungen.md (CLAUDE.md, Pruefablauf Schritt 4).
    if ($rel -eq 'docs/odoo19_abweichungen.md') {
        $text = Read-Text $abs
        $bad = @()
        if ($text -notmatch '(?i)commit\s+`?[0-9a-f]{40}`?') { $bad += 'Kopf ohne 40-stelligen Core-Commit' }
        $parts = [regex]::Split($text, '(?m)^## (?=A-\d+)')
        for ($i = 1; $i -lt $parts.Count; $i++) {
            $id = ($parts[$i] -split "`r?`n")[0]
            foreach ($label in @('Status', 'Dokumentation', 'Core', 'Abweichung', 'Minimaltest')) {
                if ($parts[$i] -notmatch ('\*\*' + $label + ':?\*\*')) { $bad += "$id ohne Feld $label" }
            }
            if ($parts[$i] -notmatch '\d{4}-\d{2}-\d{2}') { $bad += "$id ohne Datum des Tests" }
        }
        if ($bad.Count -gt 0) {
            Add-Note 'H14' ('Eintragsformat verletzt: ' + ($bad -join '; ') + '. Pflicht: Fundstelle, Core-Commit und Test.')
        }
    }

    # ---- H10: Ruff/ESLint ueber pre-commit (kein Umformatieren: --no-fix ist in der Konfiguration gesetzt).
    if ($rel -match '\.(py|js)$' -and $rel -notmatch '^(docs|tools)/') {
        $pc = Find-PreCommit
        if ($null -eq $pc) {
            Add-Note 'H10' 'Weder pre-commit noch ein Python 3 mit pre_commit gefunden: Ruff und ESLint wurden nicht ausgefuehrt. Einrichtung: docs/pruefautomatik_2026-10-02.md, Abschnitt 2.'
        } else {
            $r = Invoke-Native $pc.Exe ($pc.Prefix + @('run', '--files', $abs)) 110
            if ($r.TimedOut) {
                Add-Note 'H10' 'pre-commit hat die Zeitgrenze ueberschritten.'
            } elseif ($r.ExitCode -ne 0) {
                $o = $r.Output
                if ($o.Length -gt 3500) { $o = $o.Substring(0, 3500) + "`n[gekuerzt]" }
                Add-Note 'H10' ("pre-commit meldet Befunde (Ruff/ESLint, nichts wurde umgeschrieben):`n" + $o)
            }
        }
    }

    # ---- H11: Tests der Auswertung von check.sh.
    if ($rel -eq 'tools/check/check_filter.py' -or $rel -eq 'tools/check/test_check_filter.py') {
        $py = Find-Python
        if ($null -eq $py) {
            Add-Note 'H11' 'Kein Python 3 gefunden; python tools/check/test_check_filter.py wurde nicht ausgefuehrt.'
        } else {
            $r = Invoke-Native $py @('tools/check/test_check_filter.py') 60
            if ($r.ExitCode -ne 0) {
                $o = $r.Output
                if ($o.Length -gt 3000) { $o = $o.Substring(0, 3000) + "`n[gekuerzt]" }
                Add-Note 'H11' ("tools/check/test_check_filter.py schlaegt fehl:`n" + $o)
            }
        }
    }

    Send-Context 'PostToolUse' @($notes)
    exit 0
} catch {
    Exit-Quietly 'post_tool_use' $_
}
