# PreToolUse-Dispatcher: sperrt eindeutig Falsches, fragt bei Verdacht nach und legt vor dem
# Schreiben die passenden Originalquellen vor.
# Matcher: Bash|Edit|Write. Nur ASCII im Skript (PowerShell 5.1 liest BOM-lose Dateien als ANSI).

. "$PSScriptRoot\lib.ps1"

try {
    $in = Read-HookInput
    if ($null -eq $in) { exit 0 }

    $tool = [string](Get-Prop $in 'tool_name')
    $ti = Get-Prop $in 'tool_input'
    $sid = [string](Get-Prop $in 'session_id')
    $allowRef = ($env:CLAUDE_ALLOW_REFERENCE_EDIT -eq '1')

    $refPattern = '^docs/(odoo19_reference|owl2_reference|odoo)(/|$)'
    $refHint = 'Die Referenzkopien unter docs/odoo19_reference, docs/owl2_reference und docs/odoo sind unveraendert (CLAUDE.md, INDEX.md). Aktualisiert wird nur durch Neuabruf der Quelle. Wenn das Absicht ist: CLAUDE_ALLOW_REFERENCE_EDIT=1 in .claude/settings.local.json (env) setzen.'

    # ------------------------------------------------------------------ Bash
    if ($tool -eq 'Bash') {
        $cmd = [string](Get-Prop $ti 'command')
        if (-not $cmd) { exit 0 }
        $stripped = [regex]::Replace($cmd, '"[^"]*"|''[^'']*''', '')

        # H2: pre-commit ist das einzige Gate (docs/pruefautomatik_2026-10-02.md, Abschnitt 5).
        if ($stripped -match '(?i)\bgit\b' -and $stripped -match '--no-verify\b') {
            Send-Decision 'deny' 'git mit --no-verify umgeht pre-commit (Ruff, ESLint). Das ist das einzige Gate (docs/pruefautomatik_2026-10-02.md, Abschnitt 5). Befund beheben statt umgehen.'
        }
        if ($stripped -match '(?i)\bgit\b[^|;&]*\bcommit\b[^|;&]*\s-[a-z]*n[a-z]*(\s|$)') {
            Send-Decision 'deny' 'git commit -n ist --no-verify und umgeht pre-commit (Ruff, ESLint). Befund beheben statt umgehen.'
        }

        # H3: Docker auf dem Tower nur per Containername (docs/int_filemanager_erkenntnisse.md, Abschnitt 7).
        $dockerKill = '(?i)\bdocker\b[^|;&\r\n]*\b(stop|kill|rm|restart)\b[^\r\n]*(\$\(|`|--filter)'
        $dockerXargs = '(?i)xargs\s+(-\S+\s+)*docker\s+(stop|kill|rm|restart)\b'
        $dockerPrune = '(?i)\bdocker\s+(container|system|volume|image|network)\s+prune\b'
        if ($cmd -match $dockerKill -or $cmd -match $dockerXargs -or $cmd -match $dockerPrune) {
            Send-Decision 'deny' 'Container nie per Image-Filter, Unterbefehl oder prune stoppen/entfernen; einmal wurde so der Produktiv-Container beendet (docs/int_filemanager_erkenntnisse.md, Abschnitt 7). Wegwerf-Container mit eigenem Namen starten und nur per Namen stoppen.'
        }

        # H4: gefaehrliche Odoo-/Datenbankbefehle nur gegen Wegwerf-Datenbanken (fmtest*).
        $dangerOdoo = '(?i)\bodoo(-bin)?\b[^\r\n]*(\bdb\s+(drop|rename)\b|\bdb\s+(load|duplicate|init)\b[^\r\n]*(\s-f\b|--force)|--reinit\b|\bmodule\s+forcedemo\b|\bmodule\s+upgrade\s+(all|base)\b|(\s-u|--update)[ =]+(all|base)\b|\bobfuscate\b|\bdeploy\b|\bpopulate\b)'
        $dangerSql = '(?i)\bdropdb\b|\bDROP\s+DATABASE\b'
        if (($cmd -match $dangerOdoo -or $cmd -match $dangerSql) -and $cmd -notmatch 'fmtest') {
            Send-Decision 'deny' 'Dieser Odoo-/Datenbankbefehl loescht oder ueberschreibt Daten oder gilt fuer alle Module (docs/odoo19_reference/cli.md). Nur gegen Wegwerf-Datenbanken (Name enthaelt fmtest) ausfuehren; sonst den Nutzer fragen.'
        }

        # H5: Zugangsdaten in Befehlszeilen.
        $secretArg = '(?i)(--db_password|--smtp-password|--pwd|master_pwd)[= ]+\S+'
        $bearer = '(?i)bearer\s+([0-9a-f]{32,})'
        $hasSecret = ($cmd -match $secretArg)
        if (-not $hasSecret -and $cmd -match 'odoo' -and $cmd -match '\s-w\s+\S+') { $hasSecret = $true }
        if (-not $hasSecret -and $cmd -match $bearer -and $Matches[1] -ne $script:DocSampleKey) { $hasSecret = $true }
        if ($hasSecret) {
            Send-Decision 'ask' 'Die Befehlszeile enthaelt ein Passwort oder einen API-Schluessel (Odoo zeigt Schluessel nur einmal an, docs/odoo19_reference/external_api.md). Zugangsdaten nicht in Befehle oder Dateien schreiben; aus einer sicheren Quelle lesen.'
        }

        # H1 (Bash-Seite): Schreibzugriffe auf die Referenzkopien.
        if (-not $allowRef -and $cmd -match '(?i)docs[/\\](odoo19_reference|owl2_reference|odoo)([/\\]|\b)') {
            $writeVerb = '(?i)(>>?\s*\S*docs[/\\](odoo19_reference|owl2_reference|odoo)|\bSet-Content\b|\bAdd-Content\b|\bOut-File\b|\bsed\s+-i|\bRemove-Item\b|\brm\b|\bdel\b|\bMove-Item\b|\bmv\b|\bCopy-Item\b|\bcp\b|\bNew-Item\b|\bgit\s+(checkout|restore|reset|clean|stash)\b|\bExpand-Archive\b|-OutFile\b)'
            if ($cmd -match $writeVerb) {
                Send-Decision 'ask' ('Der Befehl koennte die Referenzkopien aendern. ' + $refHint)
            }
        }
        exit 0
    }

    # ------------------------------------------------------------ Edit/Write
    if ($tool -eq 'Edit' -or $tool -eq 'Write') {
        $fp = [string](Get-Prop $ti 'file_path')
        $rel = Get-RelPath $fp
        if (-not $rel) { exit 0 }

        # H1: Referenzkopien sind schreibgeschuetzt.
        if (-not $allowRef -and $rel -match $refPattern) {
            Send-Decision 'deny' $refHint
        }

        # H5: Zugangsdaten im Dateiinhalt (die Dokumentation selbst ausgenommen).
        $content = ''
        if ($tool -eq 'Write') { $content = [string](Get-Prop $ti 'content') }
        else { $content = [string](Get-Prop $ti 'new_string') }
        if ($content -and $rel -notmatch '^docs/') {
            $bad = $false
            if ($content -match '(?i)bearer\s+([0-9a-f]{32,})' -and $Matches[1] -ne $script:DocSampleKey) { $bad = $true }
            if ($content -match '(?i)api[_-]?key\s*[:=]\s*[''"][A-Za-z0-9_\-]{24,}[''"]') { $bad = $true }
            if ($content -match '-----BEGIN [A-Z ]*PRIVATE KEY-----') { $bad = $true }
            if ($bad) {
                Send-Decision 'ask' ('In ' + $rel + ' steht anscheinend ein echter Schluessel oder Token. Zugangsdaten gehoeren nicht ins Repo; Testwerte nur aus Seed-/Beispieldateien.')
            }
        }

        # Quellen vor dem Schreiben (einmal je Sitzung und Thema).
        $topics = New-Object System.Collections.ArrayList
        $r = 'docs/odoo19_reference'
        $o = 'docs/owl2_reference/INDEX.md'
        $coreNote = 'Danach laut CLAUDE.md: Signaturen im Odoo-Core pruefen (docs/odoo, falls lokal vorhanden), bei Widerspruch einen kleinen Test ausfuehren.'

        if ($rel -match '^[^/]+/__manifest__\.py$') {
            [void]$topics.Add(@{ Key = 'manifest'; Files = @("$r/backend/module.md", "$r/frontend/assets.md", 'docs/pruefautomatik_2026-10-02.md (Abschnitt 3: test_manifests)') })
        } elseif ($rel -match '^[^/]+/tests/.+\.py$') {
            [void]$topics.Add(@{ Key = 'py-test'; Files = @("$r/backend/testing.md", 'docs/int_filemanager_erkenntnisse.md (Abschnitt 7: Stolpersteine)') })
        } elseif ($rel -match '^[^/]+/controllers/.+\.py$') {
            [void]$topics.Add(@{ Key = 'py-http'; Files = @("$r/backend/http.md", "$r/backend/security.md (Security Pitfalls)", "$r/contributing/coding_guidelines.md (Python)") })
        } elseif ($rel -match '^[^/]+/(models|wizard|report)/.+\.py$') {
            [void]$topics.Add(@{ Key = 'py-model'; Files = @("$r/contributing/coding_guidelines.md (Python, Symbols and Conventions)", "$r/backend/security.md (Security Pitfalls)", "$r/backend/orm/ (01-06)", "$r/backend/performance.md (Good practices)") })
        } elseif ($rel -match '^[^/]+/security/.+\.(xml|csv)$') {
            [void]$topics.Add(@{ Key = 'security'; Files = @("$r/backend/security.md", "$r/contributing/coding_guidelines.md (XML IDs and naming)") })
        } elseif ($rel -match '^[^/]+/(views|data|wizard|report)/.+\.xml$') {
            [void]$topics.Add(@{ Key = 'xml'; Files = @("$r/contributing/coding_guidelines.md (XML files)", "$r/backend/data.md", "$r/user_interface/view_architectures/ und view_records.md") })
        } elseif ($rel -match '^[^/]+/static/tests/.+\.js$') {
            [void]$topics.Add(@{ Key = 'hoot'; Files = @("$r/frontend/unit_testing.md", "$r/frontend/unit_testing/hoot/ (01-05)", "$r/frontend/unit_testing/mock_server.md", "$r/frontend/unit_testing/web_helpers.md") })
        } elseif ($rel -match '^[^/]+/static/.+\.js$') {
            [void]$topics.Add(@{ Key = 'js'; Files = @("$r/frontend/javascript_modules.md", "$r/frontend/owl_components.md", "$r/frontend/patching_code.md", "$r/frontend/error_handling.md", "$r/frontend/assets.md", $o) })
        } elseif ($rel -match '^[^/]+/static/.+\.xml$') {
            [void]$topics.Add(@{ Key = 'qweb-js'; Files = @("$r/frontend/qweb.md", "$r/frontend/owl_components.md", $o) })
        } elseif ($rel -match '\.scss$') {
            [void]$topics.Add(@{ Key = 'scss'; Files = @("$r/contributing/coding_guidelines.md (CSS and SCSS)", "$r/user_interface/scss_inheritance.md") })
        } elseif ($rel -match '^tools/check/') {
            [void]$topics.Add(@{ Key = 'checks'; Files = @('docs/pruefautomatik_2026-10-02.md') })
        } elseif ($rel -eq 'docs/odoo19_abweichungen.md') {
            [void]$topics.Add(@{ Key = 'abweichungen'; Files = @('CLAUDE.md (Pruefablauf, Schritt 4)', 'Kopf von docs/odoo19_abweichungen.md (Format A-###)') })
        }

        # Projektwissen des Filemanagers nach Bereich.
        if ($rel -match '^int_filemanager/') {
            if ($rel -match '(?i)share|gateway') {
                [void]$topics.Add(@{ Key = 'fm-share'; Files = @('docs/int_filemanager_freigabe_links.md (Abschnitt 3: Sicherheitsgruende)') })
            } elseif ($rel -match '(?i)link|linkable|model_folder') {
                [void]$topics.Add(@{ Key = 'fm-link'; Files = @('docs/int_filemanager_datensatz_verknuepfung.md (Abschnitt 2: Rechtemodell und drei Fallen)') })
            } elseif ($rel -match '(?i)text|ocr|extract|image_info') {
                [void]$topics.Add(@{ Key = 'fm-ocr'; Files = @('docs/int_filemanager_volltextsuche_ocr.md (Abschnitte 4-7, 10)') })
            } else {
                [void]$topics.Add(@{ Key = 'fm-general'; Files = @('docs/int_filemanager_erkenntnisse.md (Abschnitt 4: Odoo-Eigenheiten, Abschnitt 6: Invarianten)') })
            }
        }

        $msgs = New-Object System.Collections.ArrayList
        $files = New-Object System.Collections.ArrayList
        foreach ($t in $topics) {
            if (Test-Once $sid ('ctx:' + $t.Key)) {
                foreach ($f in $t.Files) { if ($files -notcontains $f) { [void]$files.Add($f) } }
            }
        }
        if ($files.Count -gt 0) {
            $coreLine = $coreNote
            if (-not (Test-Path -LiteralPath (Join-Path $script:ProjectRoot 'docs\odoo'))) {
                $coreLine = $coreNote + ' (docs/odoo fehlt hier.)'
            }
            $text = 'Hook-Hinweis fuer ' + $rel + ': Vor dem Schreiben die Originalquellen lesen, nicht Zusammenfassungen oder Erinnerung (CLAUDE.md). Je Thema nur einmal pro Sitzung:' + "`n- " + ($files -join "`n- ") + "`n" + $coreLine
            [void]$msgs.Add($text)
        }
        Send-Context 'PreToolUse' @($msgs)
    }
    exit 0
} catch {
    Exit-Quietly 'pre_tool_use' $_
}
