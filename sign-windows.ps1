# Use a trusted Windows code-signing certificate on the publisher's workstation.
[CmdletBinding()]
param(
  [Parameter(Mandatory)][string]$Installer,
  [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{40}$')][string]$Thumbprint,
  [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{64}$')][string]$ExpectedSHA256
)
$ErrorActionPreference = "Stop"
$source = (Get-Item -LiteralPath $Installer).FullName
if ([IO.Path]::GetExtension($source) -ne ".exe") { throw "Select the installer executable" }
if ((Get-FileHash -LiteralPath $source).Hash -ne $ExpectedSHA256) { throw "Installer digest differs from expected build" }
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object Thumbprint -eq $Thumbprint
if (!$cert -or !$cert.HasPrivateKey -or !$cert.Verify()) { throw "A trusted code-signing certificate with its local private key is required" }
$target = [IO.Path]::ChangeExtension($source,"signed.exe")
[IO.File]::Copy($source,$target,$false)
try {
  if ((Get-FileHash -LiteralPath $target).Hash -ne $ExpectedSHA256) { throw "Copy verification failed" }
  $null = Set-AuthenticodeSignature -LiteralPath $target -Certificate $cert -HashAlgorithm SHA256 -TimestampServer "http://timestamp.digicert.com"
  $result = Get-AuthenticodeSignature -LiteralPath $target
  if ($result.Status -ne "Valid" -or !$result.TimeStamperCertificate -or $result.SignerCertificate.Thumbprint -ne $Thumbprint) { throw "Signature, signer or timestamp verification failed" }
} catch {
  Remove-Item -LiteralPath $target
  throw
}
$hash = Get-FileHash -LiteralPath $target -Algorithm SHA256
"$($hash.Hash)  $([IO.Path]::GetFileName($target))" | Set-Content -LiteralPath "$target.sha256" -Encoding ascii
$hash
