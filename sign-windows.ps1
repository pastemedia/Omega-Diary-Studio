# Run on the publisher's Windows workstation with a trusted certificate
# already provisioned in the current user's personal certificate store.
param([Parameter(Mandatory)][string]$Installer,
      [Parameter(Mandatory)][string]$Thumbprint)
$ErrorActionPreference = "Stop"
$cert = Get-Item "Cert:\CurrentUser\My\$Thumbprint"
if (!$cert.HasPrivateKey -or $cert.NotAfter -lt (Get-Date)) { throw "A valid signing key is required" }
$signature = Set-AuthenticodeSignature -FilePath (Resolve-Path $Installer) -Certificate $cert -HashAlgorithm SHA256 -TimestampServer "http://timestamp.digicert.com"
if ($signature.Status -ne "Valid" -or !$signature.TimeStamperCertificate) { throw "The installer signature or timestamp failed verification" }
Get-FileHash -Algorithm SHA256 $Installer
