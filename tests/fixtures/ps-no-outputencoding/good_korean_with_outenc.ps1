# UTF-8 BOM 있음
chcp 65001 | Out-Null
$OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "설치를 시작합니다" | Out-File log.txt
