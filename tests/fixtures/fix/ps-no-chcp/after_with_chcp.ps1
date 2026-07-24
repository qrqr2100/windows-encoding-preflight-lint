chcp 65001 | Out-Null
# chcp 없음 (OutputEncoding은 있어 PS-NO-CHCP만 격리)
$OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "설치를 시작합니다"
