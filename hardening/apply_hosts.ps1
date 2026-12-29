$ErrorActionPreference = 'Stop'
$hosts = 'C:\Windows\System32\drivers\etc\hosts'
$log = 'config\hosts_apply.log'
$bom = [System.IO.File]::ReadAllText($hosts)
$lines = $bom -split "`r?`n"
$need4 = -not ($lines | Where-Object { $_ -match '^\s*127\.0\.0\.1\s+api\.anthropic\.com(\s|$)' })
$need6 = -not ($lines | Where-Object { $_ -match '^\s*::1\s+api\.anthropic\.com(\s|$)' })
if ($need4 -or $need6) {
  $add = "`r`n# Claude Code (测试机): block Anthropic first-party API host; model traffic uses ccr gateway`r`n"
  if ($need4) { $add += "127.0.0.1 api.anthropic.com`r`n" }
  if ($need6) { $add += "::1 api.anthropic.com`r`n" }
  [System.IO.File]::AppendAllText($hosts, $add, [System.Text.Encoding]::ASCII)
}
ipconfig /flushdns | Out-Null
"hosts_applied $(Get-Date -Format o) need4=$need4 need6=$need6" | Set-Content -LiteralPath $log -Encoding ASCII
