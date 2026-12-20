# Moves the portal from the temporary trycloudflare.com link to a permanent address on your own domain.
# Needs: the domain added to your Cloudflare account, and `cloudflared tunnel login` completed once
# (it saves %USERPROFILE%\.cloudflared\cert.pem). Usage:
#   powershell -ExecutionPolicy Bypass -File deploy\setup-domain.ps1 portal.lykarealty.ae
param([string]$Hostname = "portal.lykarealty.ae", [string]$Name = "lyka-portal")
$ErrorActionPreference = "Stop"
$cf = "$env:LOCALAPPDATA\cloudflared\cloudflared.exe"
$dir = "$env:USERPROFILE\.cloudflared"
if (-not (Test-Path "$dir\cert.pem")) { & $cf tunnel login }
if (-not (Test-Path "$dir\cert.pem")) { throw "Cloudflare login did not finish; run this again and click Authorize in the browser." }

$existing = & $cf tunnel list --output json | ConvertFrom-Json | Where-Object { $_.name -eq $Name }
if (-not $existing) { & $cf tunnel create $Name | Out-Host; $existing = & $cf tunnel list --output json | ConvertFrom-Json | Where-Object { $_.name -eq $Name } }
$id = $existing.id
& $cf tunnel route dns --overwrite-dns $Name $Hostname | Out-Host

@"
tunnel: $id
credentials-file: $dir\$id.json
ingress:
  - hostname: $Hostname
    service: http://localhost:8765
  - service: http_status:404
"@ | Set-Content -Encoding ASCII "$dir\config.yml"

# The run-tunnel.cmd loop restarts cloudflared within 10 s and picks up config.yml.
Get-Process cloudflared -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $cf } | Stop-Process -Force
Write-Host "Done. In a minute, open https://$Hostname"
