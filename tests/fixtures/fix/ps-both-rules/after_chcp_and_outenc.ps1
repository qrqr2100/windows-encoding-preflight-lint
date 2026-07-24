chcp 65001 | Out-Null
$OutputEncoding = [System.Text.Encoding]::UTF8
# chcp도 OutputEncoding도 없음 (두 규칙 동시 발화)
Write-Host "설치를 시작합니다"
