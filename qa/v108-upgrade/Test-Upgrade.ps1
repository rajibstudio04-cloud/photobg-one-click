param([Parameter(Mandatory)][ValidateSet('1.0.4','1.0.5','1.0.6','1.0.7')][string]$BaseVersion)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or
    $env:RUNNER_OS -cne 'Windows' -or $env:GITHUB_REPOSITORY -ine 'rajibstudio04-cloud/photobg-one-click' -or
    $env:GITHUB_REF -cne 'refs/heads/qa/v1.0.8-windows-acceptance-20261202') {
    throw 'This test is restricted to the dedicated GitHub-hosted QA environment.'
}

$proof = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'expected.json') | ConvertFrom-Json -AsHashtable
$sourceAsset = $proof.bases[$BaseVersion]
$repo = 'rajibstudio04-cloud/photobg-one-click'
$folder = Join-Path $env:RUNNER_TEMP ('photobg-upgrade-' + $BaseVersion)
New-Item -ItemType Directory -Path $folder | Out-Null
$install = Join-Path $env:LOCALAPPDATA 'Programs\PhotoBG Universal Helper OWNER EVALUATION'
$profile = Join-Path $env:LOCALAPPDATA 'PhotoBG'
$results = [ordered]@{}
$phase = 'Asset verification'
$detail = ''
$terminalError = $null

function Assert-Bytes([string]$File, $Expected) {
    $item = Get-Item -LiteralPath $File
    if ($item.Length -ne $Expected.bytes -or (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -ine $Expected.sha256) {
        throw 'Expected byte count or SHA-256 did not match.'
    }
}

function Get-Installer([string]$Url, [string]$File, [hashtable]$Headers) {
    try {
        Invoke-WebRequest -Uri $Url -Headers $Headers -OutFile $File -MaximumRedirection 5 -TimeoutSec 360 |
            Out-Null
    } catch {
        $code = 'transport'
        if ($_.Exception -is [Microsoft.PowerShell.Commands.HttpResponseException]) {
            $code = [int]$_.Exception.Response.StatusCode
        }
        throw "Installer download failed ($code)."
    }
}

function Block-ExternalPrograms($Programs) {
    $unique = @($Programs | Where-Object { $_ } | Sort-Object -Unique)
    foreach ($program in $unique) {
        $rule = @{
            DisplayName = 'PhotoBG QA offline isolation'
            Group = 'PhotoBG Release QA'
            Enabled = 'True'
            Profile = 'Any'
            Direction = 'Outbound'
            Action = 'Block'
            Program = $program
            InterfaceAlias = $externalInterfaces
            RemoteAddress = 'Any'
        }
        New-NetFirewallRule @rule | Out-Null
    }
}

function Invoke-Setup([string]$File,[string]$Kind) {
    $log = Join-Path $folder "$Kind.log"
    $arguments = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NORESTARTAPPLICATIONS /SP- /LOG="{0}"' -f $log
    $process = Start-Process -FilePath $File -ArgumentList $arguments -PassThru
    if (!$process.WaitForExit(420000)) {
        throw "Inno Setup $Kind timed out."
    }
    if ($process.ExitCode -ne 0) {
        $reason = ''
        if (Test-Path -LiteralPath $log) {
            $text = Get-Content -Raw -LiteralPath $log
            if ($text -match 'Small Update base verification failed|This small update needs PhotoBG') {
                $reason = ' Exact base verification rejected the installed input.'
            }
        }
        throw "Inno Setup $Kind exited $($process.ExitCode).$reason"
    }
}

function Get-InstalledVersion {
    Get-Content -Raw -LiteralPath (Join-Path $install 'config\helper-version.json') |
        ConvertFrom-Json -AsHashtable
}

try {
    if (Test-Path -LiteralPath $install) { throw 'A PhotoBG installation already exists in this guest.' }
    $baseFile = Join-Path $folder 'official-base.exe'
    $patchFile = Join-Path $folder 'approved-small-update.exe'
    $draftUrl = $null
    if (![uri]::TryCreate($env:PBG_DRAFT_DOWNLOAD_URL, [UriKind]::Absolute, [ref]$draftUrl) -or
        $draftUrl.Scheme -cne 'https' -or
        $draftUrl.Host -notin @('release-assets.githubusercontent.com','objects.githubusercontent.com')) {
        throw 'The scoped draft-asset download link is unavailable.'
    }
    Remove-Item Env:PBG_DRAFT_DOWNLOAD_URL
    Get-Installer $draftUrl.AbsoluteUri $patchFile @{}
    Remove-Variable draftUrl
    Assert-Bytes $patchFile $sourceAsset.patch
    Get-Installer "https://github.com/$repo/releases/download/v$BaseVersion/PhotoBG-One-Click-Setup.exe" $baseFile @{}
    Assert-Bytes $baseFile $sourceAsset.full
    $results[$phase] = 'PASS'

    $phase = 'Guest network isolation'
    $profiles = @(Get-NetFirewallProfile)
    if (!$profiles.Count) { throw 'VM firewall is unavailable.' }
    if ($profiles | Where-Object Enabled -ne 'True') {
        Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True
    }
    if (Get-NetFirewallProfile | Where-Object Enabled -ne 'True') { throw 'VM firewall is disabled.' }
    $loopback = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '127.0.0.0/8' |
        Select-Object -ExpandProperty InterfaceIndex -Unique)
    if ($loopback.Count -ne 1) { throw 'The Windows loopback interface is ambiguous.' }
    $externalInterfaces = @(Get-NetIPInterface | Where-Object {
        $_.ConnectionState -eq 'Connected' -and $_.InterfaceIndex -notin $loopback
    } | Select-Object -ExpandProperty InterfaceAlias -Unique)
    if (!$externalInterfaces.Count) { throw 'The VM network interfaces could not be identified.' }
    Block-ExternalPrograms @($baseFile,$patchFile,(Join-Path $install 'runtime\node.exe'))
    $results[$phase] = 'PASS'

    $phase = 'Original installation'
    Invoke-Setup $baseFile 'base'
    $base = Get-InstalledVersion
    if ($base.version -cne $BaseVersion) { throw 'The installed base has a different version.' }
    $results[$phase] = 'PASS'

    $phase = 'Small Update'
    $fixtureDir = Join-Path $profile 'ReleaseAcceptanceSynthetic'
    New-Item -ItemType Directory -Path $fixtureDir | Out-Null
    $fixture = Join-Path $fixtureDir 'settings-and-data.json'
    Set-Content -LiteralPath $fixture -Value '{"kind":"synthetic","setting":"preserve","data":"preserve"}'
    $fixtureDigest = (Get-FileHash -LiteralPath $fixture).Hash
    Invoke-Setup $patchFile 'small-update'
    $actual = Get-InstalledVersion
    if ($actual.version -cne '1.0.8') { throw 'The Small Update did not install V1.0.8.' }
    if ((Get-FileHash -LiteralPath $fixture).Hash -cne $fixtureDigest) {
        throw 'The synthetic profile fixture changed during upgrade.'
    }
    $results[$phase] = 'PASS'

    $phase = 'Configuration'
    $marker = Get-Content -Raw -LiteralPath (Join-Path $install 'config\customer-release.json') |
        ConvertFrom-Json -AsHashtable
    if ($actual.channel -cne 'customer-release' -or $marker.edition -cne 'PHOTOBG_CUSTOMER_RELEASE' -or
        $marker.license -cne 'customer' -or $marker.version -cne '1.0.8' -or
        (Test-Path -LiteralPath (Join-Path $install 'config\owner-evaluation-edition.json'))) {
        throw 'The installed customer-release configuration failed verification.'
    }
    foreach ($file in $proof.configFiles) { Assert-Bytes (Join-Path $install $file.path) $file }
    $results[$phase] = 'PASS'

    $phase = 'Module integrity'
    foreach ($file in $proof.moduleFiles) { Assert-Bytes (Join-Path $install $file.path) $file }
    $results[$phase] = "PASS ($($proof.routes) routes, $($proof.moduleFiles.Count) packaged files)"

    $phase = 'Local startup'
    $system = Join-Path $env:WINDIR 'System32'
    $appExe = @(Get-ChildItem -LiteralPath $install -Recurse -Filter '*.exe' -File | Select-Object -ExpandProperty FullName)
    $browserExe = @(foreach ($programs in $env:ProgramFiles,${env:ProgramFiles(x86)}) {
        if ($programs) {
            foreach ($path in 'Microsoft\EdgeWebView\Application','Microsoft\Edge\Application','Google\Chrome\Application') {
                $root = Join-Path $programs $path
                if (Test-Path -LiteralPath $root) {
                    Get-ChildItem -LiteralPath $root -Recurse -File -Filter '*.exe' |
                        Where-Object Name -in ('msedgewebview2.exe','msedge.exe','chrome.exe') |
                        Select-Object -ExpandProperty FullName
                }
            }
        }
    })
    $shellExe = @('wscript.exe','cscript.exe','cmd.exe','WindowsPowerShell\v1.0\powershell.exe') |
        ForEach-Object { Join-Path $system $_ }
    Block-ExternalPrograms ($appExe + $browserExe + $shellExe)
    if (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 47821 -State Listen -ErrorAction SilentlyContinue) {
        throw 'The expected PhotoBG port was already occupied.'
    }
    $launcher = Join-Path $install 'desktop\universal-helper-owner-evaluation-launch.vbs'
    Start-Process -FilePath (Join-Path $system 'wscript.exe') -ArgumentList ('"{0}"' -f $launcher) -WorkingDirectory $install
    $end = [datetime]::UtcNow.AddSeconds(230)
    $helper = $null
    $native = $false
    do {
        Start-Sleep -Seconds 3
        try {
            $helper = Invoke-RestMethod 'http://127.0.0.1:47821/api/windows-offline/helper-status' -TimeoutSec 3
        } catch { $helper = $null }
        $window = Join-Path $install 'modules\one-click-window\PhotoBG.OneClick.exe'
        $native = @((Get-Process -Name 'PhotoBG.OneClick' -ErrorAction SilentlyContinue) |
            Where-Object Path -ieq $window).Count -gt 0
        $healthy = $null -ne $helper -and $helper.PSObject.Properties['product'] -and
            $helper.PSObject.Properties['localShell'] -and $helper.product -ceq 'PhotoBG Universal Helper' -and
            $helper.localShell -eq $true
    } until (($healthy -and $native) -or [datetime]::UtcNow -ge $end)
    if (!$healthy -or !$native) {
        throw "Local helper ready = $healthy. Native window process present = $native."
    }
    $results[$phase] = 'PASS (loopback helper and native window process)'
} catch {
    $terminalError = $_
    $detail = $_.Exception.Message
    $results[$phase] = 'FAIL'
} finally {
    $os = (Get-CimInstance Win32_OperatingSystem).Caption
    $lines = @("### V$BaseVersion → V1.0.8", '', "Host $os. Standard GitHub-hosted Windows VM.", '',
               '| Check | Result |','| --- | --- |')
    foreach ($name in @('Asset verification','Guest network isolation','Original installation',
                         'Small Update','Configuration','Module integrity','Local startup')) {
        $value = if ($results.Contains($name)) { $results[$name] } else { 'PENDING' }
        $lines += "| $name | $value |"
        Write-Output "ACCEPTANCE $BaseVersion $name = $value"
    }
    $lines += '', 'Physical Epson Print, bound Offline License and interactive desktop acceptance remain PENDING.'
    Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY -Value $lines
}
if ($null -ne $terminalError) {
    throw "V$BaseVersion acceptance stopped during $phase. $detail"
}
