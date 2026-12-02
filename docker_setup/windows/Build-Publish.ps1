[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9][a-z0-9._/-]*$')][string]$Repository,
  [ValidatePattern('^[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}$')][string]$Tag = 'v2',
  [ValidateSet('all','sim','train','tgrpo')][string]$Target = 'all',
  [ValidateRange(1,32)][int]$BuildJobs = 2,
  [switch]$Push
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
  $os = & docker info --format '{{.OSType}}'
  if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop first.' }
  if ($os.Trim() -ne 'linux') { throw 'Switch Docker Desktop to Linux containers.' }
  & docker buildx version
  if ($LASTEXITCODE -ne 0) { throw 'Docker Buildx is required.' }
  $targets = if ($Target -eq 'all') { @('sim','train','tgrpo') } else { @($Target) }
  foreach ($item in $targets) {
    $file = switch ($item) { 'sim' {'Dockerfile'} 'train' {'Dockerfile.train'} 'tgrpo' {'Dockerfile.tgrpo'} }
    $image = "${Repository}:${Tag}-${item}"
    $dockerArgs = @('buildx','build','--platform','linux/amd64','--progress','plain','--file',$file,'--tag',$image)
    if ($item -eq 'sim') { $dockerArgs += @('--build-arg',"CLOVER_BUILD_JOBS=$BuildJobs") }
    if ($Push) { $dockerArgs += '--push' } else { $dockerArgs += '--load' }
    $dockerArgs += '.'
    & docker @dockerArgs
    if ($LASTEXITCODE -ne 0) { throw "Build/publish failed for $image. Later images were not attempted." }
    Write-Host "Completed $image"
  }
} finally { Pop-Location }
