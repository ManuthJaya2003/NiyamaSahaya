# Legal source index

These are official source links used to improve the labour-rule drafts. The links do not make a rule approved or replace review by a qualified person.

| Source ID | Official source | Draft references |
| --- | --- | --- |
| `shop-office-act` | [Department of Labour: Shop and Office Employees (Regulation of Employment and Remuneration) Act and Regulations](https://labourdept.gov.lk/downloads/labour_code/23.pdf) | Regulations 6-9; printed pages 191-192 |
| `epf-act` | [Employees' Provident Fund Act](https://epf.lk/wp-content/uploads/2018/09/act_of_1958.pdf) and [EPF Department Employers FAQ](https://epf.lk/?page_id=811) | Act sections 8, 10 and 15; FAQ questions 2–4 and 6–7 |
| `etf-act` | [Employees' Trust Fund Act](https://etfb.lk/wp-content/uploads/2026/04/1980_46.pdf) and [ETF Board Employers FAQ](https://etfb.lk/employers-faq/) | Act sections 2, 15, 16 and 30; employer FAQ on rate, earnings and deductions |

## Confirmed source details

- The Shop and Office Employees Regulations, 1954, regulation 6 limits overtime to an aggregate of 12 hours in a week; regulation 7 requires at least 1.5 times the hourly rate; regulation 8(b) derives a monthly-paid hourly rate as one-eighth of the monthly rate divided by 30 (a divisor of 240). Regulation 9(2) excludes allowances other than the specified cost-of-living special living allowance when computing that remuneration rate.
- The EPF Department FAQ states employee contributions of 8% and employer contributions of 12% of total monthly earnings, and lists earnings included and excluded from that base.
- The ETF Board FAQ states an employer contribution of 3% of total monthly earnings and says it must not be deducted from employees.

## Review still required

All rules remain drafts. In particular:

- The overtime draft currently checks only `weekly_hours > 45`; it does not capture daily overtime or determine all statutory scope and exceptions.
- The calculator currently derives overtime from the payslip `basic` field. The regulation's remuneration basis must be mapped to available payroll fields, including the applicable special living allowance, before this can be treated as an entitlement calculation.
- The EPF and ETF drafts do not model every covered-employment condition, exception, or earnings component.
- The EPF and ETF citations have not yet been checked against exact pages in their Act copies.
- Sinhala and Tamil questions still require qualified language review. A human reviewer must approve each rule before it can move into `packs/`.
