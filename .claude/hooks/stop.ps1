# Stop: erinnert einmal je Aenderungsstand an die Pruefungen auf dem Tower (sie laufen nicht
# automatisch: odoo-ls und test_lint brauchen den Tower, docs/pruefautomatik_2026-10-02.md).
# Nur ASCII im Skript.

. "$PSScriptRoot\lib.ps1"

try {
    $in = Read-HookInput
    if ($null -eq $in) { exit 0 }
    $sid = [string](Get-Prop $in 'session_id')

    $files = @(Get-EditedFiles $sid | Where-Object { $_ -match '\.(py|xml|js|scss|csv|po)$' })
    if ($files.Count -eq 0) { exit 0 }
    if (-not (Test-Once $sid ('stop:' + (Get-Hash ($files -join '|'))))) { exit 0 }

    $text = 'Erinnerung (Hook): ' + $files.Count + ' Datei(en) unter int_filemanager/ in dieser Sitzung geaendert. ' +
        'Ob die Pruefungen gelaufen sind, weiss der Hook nicht: tools/check/check.sh --quick (odoo-ls, ca. 30 s) bzw. ohne --quick (mit test_lint, ca. 8 Minuten) auf dem Tower, ' +
        'tools/check/tests.sh --test-tags "/int_filemanager" fuer die Modultests. ' +
        'Bei neuen Uebersetzungstexten Schluessel gegen de.po pruefen (tools/check/i18n_export.sh).'
    Send-SystemMessage $text
} catch {
    Exit-Quietly 'stop' $_
}
