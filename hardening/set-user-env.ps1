# Optional user-level environment variables (equivalent to settings.json env values).
# Open a new terminal after running; or use settings.json env (already applied).
foreach ($item in @(
  @('DISABLE_TELEMETRY','1'),
  @('DO_NOT_TRACK','1'),
  @('CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC','1'),
  @('DISABLE_GROWTHBOOK','1'),
  @('DISABLE_ERROR_REPORTING','1')
)) {
  [Environment]::SetEnvironmentVariable($item[0], $item[1], 'User')
}
