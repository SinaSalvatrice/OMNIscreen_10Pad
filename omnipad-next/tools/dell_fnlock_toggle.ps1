# Toggles Dell FnLockMode between DisableStandard and EnableSecondary via WMI.
$ErrorActionPreference = 'Stop'
$ns = 'root\dcim\sysman\biosattributes'
$attr = Get-CimInstance -Namespace $ns -ClassName 'EnumerationAttribute' |
    Where-Object { $_.AttributeName -eq 'FnLockMode' } |
    Select-Object -First 1

if (-not $attr) {
    throw 'BIOS-Attribut FnLockMode wurde nicht gefunden.'
}

$next = if ($attr.CurrentValue -eq 'DisableStandard') { 'EnableSecondary' } else { 'DisableStandard' }
$bios = Get-WmiObject -Namespace $ns -Class 'BIOSAttributeInterface'
$result = $bios.SetAttribute(0, 0, 0, 'FnLockMode', $next)
if ($result.Status -ne 0) {
    throw "SetAttribute fehlgeschlagen (Status $($result.Status))."
}
