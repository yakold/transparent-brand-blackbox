$ErrorActionPreference = 'Stop'
Copy-Item -LiteralPath 'config\hosts.before.txt' -Destination 'C:\Windows\System32\drivers\etc\hosts' -Force
ipconfig /flushdns | Out-Null
"hosts_restored $(Get-Date -Format o)" | Set-Content -LiteralPath 'config\hosts_restore.log' -Encoding ASCII
