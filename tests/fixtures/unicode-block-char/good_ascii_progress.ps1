# UTF-8 BOM 있음
chcp 65001 | Out-Null
$OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "[==================]"
Write-Host "  Install complete."
Write-Host "[==================]"
