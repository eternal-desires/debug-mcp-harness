# Install the debug-mcp-harness skill without the plugin system (Windows PowerShell 5.1+ / pwsh).
#
#   irm https://raw.githubusercontent.com/eternal-desires/debug-mcp-harness/main/install.ps1 | iex
#
# Into the current project's .claude\skills instead of your user skills:
#   $env:DMH_PROJECT = 1; irm https://raw.githubusercontent.com/eternal-desires/debug-mcp-harness/main/install.ps1 | iex
#
# Env: DMH_REF (branch/tag, default main), DMH_SOURCE (install from a local checkout instead).
$ErrorActionPreference = 'Stop'

$Repo = 'eternal-desires/debug-mcp-harness'
$Ref  = if ($env:DMH_REF) { $env:DMH_REF } else { 'main' }
$Name = 'debug-mcp-harness'

if ($env:DMH_PROJECT) {
    $Dest = Join-Path (Get-Location) '.claude\skills'
} else {
    $ConfigDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
    $Dest = Join-Path $ConfigDir 'skills'
}

$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("dmh-" + [Guid]::NewGuid())
New-Item -ItemType Directory -Path $Tmp | Out-Null
try {
    if ($env:DMH_SOURCE) {
        $Src = Join-Path $env:DMH_SOURCE "skills\$Name"
    } else {
        Write-Host "Downloading $Repo@$Ref ..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $Zip = Join-Path $Tmp 'repo.zip'
        Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/$Repo/zip/$Ref" -OutFile $Zip
        Expand-Archive -Path $Zip -DestinationPath $Tmp
        $Src = Get-ChildItem -Path $Tmp -Directory | ForEach-Object { Join-Path $_.FullName "skills\$Name" } |
               Where-Object { Test-Path (Join-Path $_ 'SKILL.md') } | Select-Object -First 1
    }
    if (-not $Src -or -not (Test-Path (Join-Path $Src 'SKILL.md'))) { throw 'SKILL.md not found in download' }

    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $Target = Join-Path $Dest $Name
    if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
    Copy-Item -Recurse -Path $Src -Destination $Target
    Write-Host "Installed $Name -> $Target"
    Write-Host 'Start a new Claude Code session to load it.'
} finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}
