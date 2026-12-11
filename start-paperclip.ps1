param([switch]$Onboard)
$ErrorActionPreference = 'Stop'
$node = Get-Command node -ErrorAction Stop
$version = [version]((& $node.Source --version).TrimStart('v'))
if ($version -lt [version]'24.11.0') { throw 'Node.js 24.11 or newer is required.' }
$npx = Get-Command npx.cmd -ErrorAction Stop
if ($Onboard) {
    & $npx.Source --registry https://registry.npmjs.org paperclipai@2026.1202.0 onboard
} else {
    & $npx.Source --registry https://registry.npmjs.org paperclipai@2026.1202.0 run
}
if ($LASTEXITCODE -ne 0) { throw "Paperclip exited with code $LASTEXITCODE" }
