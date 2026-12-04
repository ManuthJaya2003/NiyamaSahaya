$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8000/api"
$s = Invoke-RestMethod -Method Post -Uri "$base/sessions" -ContentType "application/json" -Body '{"language":"en","consent":true,"issue_type":"unpaid_epf_etf"}'
$sid = $s.session_id
$q = $s.next_question
$answers = @{ epf_paid_by_employer = "no"; etf_paid_by_employer = "no"; months_unpaid = "3" }
while (-not $q.done) {
  $val = if ($answers.ContainsKey($q.fact)) { $answers[$q.fact] }
         elseif ($q.fact -eq "sector") { "shop" }
         else { "8" }
  $body = @{ fact = $q.fact; value = $val } | ConvertTo-Json
  $r = Invoke-RestMethod -Method Post -Uri "$base/sessions/$sid/answers" -ContentType "application/json" -Body $body
  $q = $r.next_question
}
Write-Output "intake done for session $sid"
$sub = Invoke-RestMethod -Method Post -Uri "$base/sessions/$sid/submit" -ContentType "application/json" -Body '{"issue_type":"unpaid_epf_etf"}'
Write-Output "case: $($sub.case.case_id)"
Write-Output "verdict: $($sub.case.verdict.result)"
Write-Output "priority: $($sub.case.priority.score) desk: $($sub.case.desk)"
$cases = Invoke-RestMethod -Uri "$base/cases"
Write-Output "queue now holds $($cases.Count) case(s)"
