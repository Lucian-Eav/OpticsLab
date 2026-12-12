# Standalone ZOS-API only. The caller supplies a private copy of an optional lens file.
param([string]$LensFile)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$result = [ordered]@{ status = 'error' }
$application = $null
try {
    $install = $env:OPTICSLAB_ZEMAX_DIR
    if (-not $install) {
        $registrations = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue
        $product = $registrations | Where-Object {
            $_.DisplayName -like '*OpticStudio*' -and $_.InstallLocation -and
            (Test-Path -LiteralPath (Join-Path $_.InstallLocation 'ZOSAPI.dll'))
        } | Sort-Object InstallDate -Descending | Select-Object -First 1
        $install = $product.InstallLocation
    }
    # Current installations supply the helper alongside the application, older
    # releases often place it only in the user's Zemax data directory.
    $helpers = @()
    if ($install) {
        $helpers += Join-Path $install 'ZOSAPI_NetHelper.dll'
    }
    $zemaxData = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Zemax' -ErrorAction SilentlyContinue).ZemaxRoot
    if ($zemaxData) {
        $helpers += Join-Path $zemaxData 'ZOS-API\Libraries\ZOSAPI_NetHelper.dll'
    }
    $helper = $helpers | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if ($helper) {
        $null = [Reflection.Assembly]::LoadFrom($helper)
        if (-not [ZOSAPI_NetHelper.ZOSAPI_Initializer]::Initialize([string]$install)) {
            throw 'ZOSAPI_Initializer could not locate an installation. Check OPTICSLAB_ZEMAX_DIR.'
        }
        $located = [ZOSAPI_NetHelper.ZOSAPI_Initializer]::GetZemaxDirectory()
        if ($install -and ([IO.Path]::GetFullPath($located).TrimEnd('\') -ne [IO.Path]::GetFullPath($install).TrimEnd('\'))) {
            throw 'ZOSAPI_Initializer selected a different installation. Check OPTICSLAB_ZEMAX_DIR.'
        }
        $install = $located
    }
    if (-not $install) {
        throw 'OpticStudio was not found. Set OPTICSLAB_ZEMAX_DIR to its installation folder.'
    }
    $result.install = $install
    $api = Join-Path $install 'ZOSAPI.dll'
    $result.version = (Get-Item -LiteralPath (Join-Path $install 'OpticStudio.exe')).VersionInfo.ProductVersion
    $null = [Reflection.Assembly]::LoadFrom((Join-Path $install 'ZOSAPI_Interfaces.dll'))
    $null = [Reflection.Assembly]::LoadFrom($api)
    $connection = New-Object ZOSAPI.ZOSAPI_Connection
    $application = $connection.CreateNewApplication()
    if ($null -eq $application) { throw 'CreateNewApplication returned no standalone session.' }
    $result.license = [string]$application.LicenseStatus
    if (-not $application.IsValidLicenseForAPI) {
        $result.status = 'unlicensed'
    } elseif (-not $LensFile) {
        $result.status = 'licensed'
    } else {
        $system = $application.PrimarySystem
        if (-not $system.LoadFile($LensFile, $false)) { throw 'Could not load the lens file.' }
        if ($system.Mode -ne [ZOSAPI.SystemType]::Sequential) { throw 'The lens must use Sequential Mode.' }
        [double]$efl = 0
        [double]$paraxialF = 0
        [double]$realF = 0
        [double]$height = 0
        [double]$magnification = 0
        $system.LDE.GetFirstOrderData([ref]$efl, [ref]$paraxialF, [ref]$realF, [ref]$height, [ref]$magnification)
        foreach ($value in @($efl, $paraxialF, $magnification)) {
            if ([double]::IsNaN($value) -or [double]::IsInfinity($value)) { throw 'No finite first-order solution for this system.' }
        }
        $result.units = [string]$system.SystemData.Units.LensUnits
        $result.efl = $efl
        $result.fNumber = $paraxialF
        $result.magnification = $magnification
        $result.status = 'calculated'
    }
} catch {
    $result.status = 'error'
    $result.error = $_.Exception.GetBaseException().Message
} finally {
    if ($null -ne $application) {
        try { $application.CloseApplication() } catch {
            $result.status = 'error'
            $result.error = 'Could not close the standalone session: ' + $_.Exception.GetBaseException().Message
        }
    }
}
[Console]::WriteLine(($result | ConvertTo-Json -Compress))
if ($result.status -eq 'error') { exit 1 }
