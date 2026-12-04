$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8000/api"
$sw = [System.Diagnostics.Stopwatch]::StartNew()

$s = Invoke-RestMethod -Method Post -Uri "$base/sessions" -ContentType "application/json" -Body '{"language":"en","consent":true,"issue_type":"unpaid_epf_etf"}'
$sid = $s.session_id
$q = $s.next_question
$map = @{ epf_paid_by_employer = $false; etf_paid_by_employer = $false; months_unpaid = 3 }
while (-not $q.done) {
  $r = Invoke-RestMethod -Method Post -Uri "$base/sessions/$sid/answers" -ContentType "application/json" -Body (@{fact=$q.fact;value=$map[$q.fact]}|ConvertTo-Json)
  $q = $r.next_question
}
Invoke-RestMethod -Method Post -Uri "$base/sessions/$sid/answers" -ContentType "application/json" -Body '{"fact":"claimed_amount","value":85000}' | Out-Null
$sw.Stop()
Write-Output ("intake took: " + $sw.ElapsedMilliseconds + "ms")

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$sub = Invoke-RestMethod -Method Post -Uri "$base/sessions/$sid/submit" -ContentType "application/json" -Body '{"issue_type":"unpaid_epf_etf"}'
$sw.Stop()
Write-Output ("submit (prepare case) took: " + $sw.ElapsedMilliseconds + "ms")
$expl = $sub.case.explanation
if ($expl.Length -gt 120) { $expl = $expl.Substring(0, 120) + "..." }
Write-Output ("explanation: " + $expl)
