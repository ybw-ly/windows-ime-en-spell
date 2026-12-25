# deploy_admin.ps1 - needs admin (UAC). Installs the lt_spell IME module into PIME and registers its TSF profile.
$ErrorActionPreference = 'Continue'
$proj = '<WORKSPACE>\agentworkplace3\ime-en-spell'
$dest = 'C:\Program Files (x86)\PIME\python\input_methods\lt_spell'
$log = Join-Path $proj 'deploy_admin.log'
$out = @()
$out += 'user=' + (whoami)

try {
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    Copy-Item (Join-Path $proj 'input_methods\lt_spell') $dest -Recurse -Force
    $out += 'copy=' + (Test-Path (Join-Path $dest 'ime.json'))
} catch { $out += 'copy_err ' + $_.Exception.Message }

foreach ($d in @('C:\Program Files (x86)\PIME\x64\PIMETextService.dll', 'C:\Program Files (x86)\PIME\x86\PIMETextService.dll')) {
    try {
        $p = Start-Process 'regsvr32.exe' -ArgumentList '/s', ('"' + $d + '"') -Wait -PassThru
        $out += 'regsvr32 ' + $d + ' exit=' + $p.ExitCode
    } catch { $out += 'regsvr32_err ' + $_.Exception.Message }
}

try {
    $tip = '0409:{35F67E9D-A54D-4177-9697-8B0AB71A9E04}{B2C4D6E8-1F3A-4B5C-8D7E-9F0A1B2C3D4E}'
    $list = Get-WinUserLanguageList
    $en = $list | Where-Object { $_.LanguageTag -eq 'en-US' }
    if (-not $en) {
        $en = (New-WinUserLanguageList -Language en-US)[0]
        $list.Add($en)
    }
    if (@($en.InputMethodTips) -notcontains $tip) { $en.InputMethodTips.Add($tip) }
    Set-WinUserLanguageList -LanguageList $list -Force
    $out += 'langlist=set'
    foreach ($x in (Get-WinUserLanguageList)) { $out += '  ' + $x.LanguageTag + ' :: ' + ((@($x.InputMethodTips)) -join ' ; ') }
} catch { $out += 'langlist_err ' + $_.Exception.Message }

try {
    Get-Process PIMELauncher -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 400
    Start-Process 'C:\Program Files (x86)\PIME\PIMELauncher.exe' -WindowStyle Hidden
    $out += 'launcher=restarted'
} catch { $out += 'launcher_err ' + $_.Exception.Message }

$out | Out-File -FilePath $log -Encoding UTF8
