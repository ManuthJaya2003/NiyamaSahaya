$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8000/api"
$s = Invoke-RestMethod -Method Post -Uri "$base/sessions" -ContentType "application/json" -Body '{"language":"en","consent":true,"issue_type":"unpaid_epf_etf"}'
$sid = $s.session_id
Write-Output "session: $sid"
$filePath = "e:\NiyamaSahaya\docs\samples\sample-payslip.png"
Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
$form = New-Object System.Net.Http.MultipartFormDataContent
$fileBytes = [System.IO.File]::ReadAllBytes($filePath)
$fileContent = New-Object System.Net.Http.ByteArrayContent(, $fileBytes)
$fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse("image/png")
$form.Add($fileContent, "file", "sample-payslip.png")
$resp = $client.PostAsync("$base/sessions/$sid/documents", $form).Result
$body = $resp.Content.ReadAsStringAsync().Result
Write-Output "status: $($resp.StatusCode)"
Write-Output $body
