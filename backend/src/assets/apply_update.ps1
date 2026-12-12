# Executed from the running installation, never from the downloaded archive.
$ErrorActionPreference = 'Stop'
$stage = (Resolve-Path -LiteralPath $env:OPTICSLAB_UPDATE_STAGE).ProviderPath
$root = [IO.Path]::GetDirectoryName($stage)
if ([IO.Path]::GetFileName($stage) -notmatch '^\.optics-update-[\w-]+$' -or
    (Get-Location).ProviderPath -ne $root) { exit 1 }
$lock = $null
$old = @(); $new = @(); $ready = $false
$backup = Join-Path $stage 'old'
$notice = Join-Path $root '.optics-update-error.txt'
function Assert-Ordinary($path) {
    if ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected linked update path.' }
}
try {
    Assert-Ordinary $stage
    $parent = Get-Process -Id ([int]$env:OPTICSLAB_PARENT_PID) -ErrorAction SilentlyContinue
    if ($parent -and !$parent.WaitForExit(90000)) { throw 'The previous session is still running.' }
    $lock = [IO.FileStream]::new((Join-Path $root '.optics-update.lock'), 'OpenOrCreate', 'ReadWrite', 'None', 4096, 'DeleteOnClose')
    $exe = Join-Path $root 'OpticsLab.exe'
    if (Get-Process -Name OpticsLab -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) { throw 'Close other OpticsLab windows and try again.' }
    $candidate = Join-Path $stage 'new'; Assert-Ordinary $candidate
    New-Item -ItemType Directory -Path $backup | Out-Null
    foreach ($n in @('_internal','OpticsLab.exe')) {
        Assert-Ordinary (Join-Path $root $n); Assert-Ordinary (Join-Path $candidate $n)
        Move-Item -LiteralPath (Join-Path $root $n) -Destination (Join-Path $backup $n); $old += $n
        Move-Item -LiteralPath (Join-Path $candidate $n) -Destination (Join-Path $root $n); $new += $n
    }
    $child = Start-Process -FilePath $exe -WorkingDirectory $root -ArgumentList '--after-update' -PassThru
    # The new GUI acknowledges startup after it has constructed its main window.
    $until = [DateTime]::UtcNow.AddSeconds(55)
    while (!(Test-Path -LiteralPath (Join-Path $stage 'started')) -and !$child.HasExited -and [DateTime]::UtcNow -lt $until) { Start-Sleep -Milliseconds 250 }
    if (Test-Path -LiteralPath (Join-Path $stage 'started')) { $ready = $true }
    elseif ($child.HasExited) { throw 'Updated application could not start.' }
    else { throw 'Startup not confirmed; backup retained. Close the app before restoring the backup.' }
} catch {
    $reason = $_.Exception.Message
    try {
        if (!$child -or $child.HasExited) {
            foreach ($n in $new) { Move-Item -LiteralPath (Join-Path $root $n) -Destination (Join-Path $candidate $n) }
            foreach ($n in $old) { Move-Item -LiteralPath (Join-Path $backup $n) -Destination (Join-Path $root $n) }
        }
        [IO.File]::WriteAllText($notice, "$reason`r`n$stage")
        if ($lock -and $old.Count -and (!$child -or $child.HasExited)) { Start-Process -FilePath $exe -WorkingDirectory $root }
    } catch { [IO.File]::WriteAllText($notice, "$reason`r`n$($_.Exception.Message)`r`n$stage") }
} finally {
    if ($lock) { $lock.Dispose() }
    if ($ready -and [IO.Path]::GetDirectoryName((Resolve-Path -LiteralPath $stage).ProviderPath) -eq $root) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
