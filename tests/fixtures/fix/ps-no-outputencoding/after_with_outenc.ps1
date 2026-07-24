chcp 65001 | Out-Null
$OutputEncoding = [System.Text.Encoding]::UTF8
# OutputEncoding 없음 (chcp는 있어 PS-NO-OUTPUTENCODING만 격리)
Write-Host "설치를 시작합니다"
