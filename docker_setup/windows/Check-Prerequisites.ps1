$ErrorActionPreference = 'Stop'
Write-Host 'Use Windows x64 + Docker Desktop in Linux-container mode.'
Write-Host 'Docker supplies a Linux kernel through WSL2/Hyper-V; no Ubuntu dual boot is needed.'
& docker version
if ($LASTEXITCODE -ne 0) { throw 'Install/start Docker Desktop.' }
& docker info --format 'Backend: {{.OSType}} / {{.Architecture}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker engine unavailable.' }
& docker buildx version
if ($LASTEXITCODE -ne 0) { throw 'Buildx unavailable.' }
& docker compose version
if ($LASTEXITCODE -ne 0) { throw 'Compose V2 unavailable.' }
Get-PSDrive -PSProvider FileSystem
Write-Host 'Also check Docker Desktop disk-image location, free space, memory and CPU settings.'
