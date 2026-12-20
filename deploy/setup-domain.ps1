# Moves the portal from the temporary trycloudflare.com link to a permanent address on your own domain.
# Needs: the domain added to your Cloudflare account, and `cloudflared tunnel login` completed once
# (it saves %USERPROFILE%\.cloudflared\cert.pem). Usage:
#   powershell -ExecutionPolicy Bypass -File deploy\setup-domain.ps1 portal.lykarealty.ae [-Relogin]
# -Relogin forgets the saved Cloudflare sign-in, to authorise with a different account (the one whose
# nameservers the domain actually uses).
param([string]$Hostname = "portal.lykarealty.ae", [string]$Name = "lyka-portal", [switch]$Relogin)
$ErrorActionPreference = "Stop"
$cf = "$env:LOCALAPPDATA\cloudflared\cloudflared.exe"
$dir = "$env:USERPROFILE\.cloudflared"
if ($Relogin) { Remove-Item -ErrorAction SilentlyContinue "$dir\cert.pem", "$dir\config.yml", "$dir\config.yml.pending" }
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
function Restart-Tunnel { Get-Process cloudflared -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $cf } | Stop-Process -Force }
Restart-Tunnel
# The record only works if it is in the zone that is actually live for the domain. Check, and fall back
# to the quick tunnel if it is not, so the portal never goes offline.
foreach ($i in 1..12) {
  Start-Sleep 10
  try { Invoke-WebRequest -UseBasicParsing "https://$Hostname/api/me?soft=1" -TimeoutSec 15 | Out-Null; Write-Host "Live: https://$Hostname"; exit 0 } catch {}
}
Move-Item -Force "$dir\config.yml" "$dir\config.yml.pending"
Restart-Tunnel
Write-Host "https://$Hostname did not come up. The DNS record is probably in a Cloudflare account that is not the live one for this domain."
Write-Host "Kept the temporary trycloudflare.com link (see data\logs\tunnel.log). Rerun with -Relogin and authorise the account that runs the domain."
exit 1
