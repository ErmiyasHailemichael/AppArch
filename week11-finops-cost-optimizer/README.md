# Week 11: FinOps Cost Calculator

A browser calculator that models the monthly AWS cost of a multi-tier web app and shows the effect of six optimizations.

## Architecture overview and baseline workload

```mermaid
flowchart LR
  U[Users] --> W[4 x t3.xlarge]
  W --> DB[(RDS PostgreSQL db.m5.large Multi-AZ)]
  W --> N[NAT gateway]
  N --> S3[(S3 Standard, 5 TB)]
  N --> I[Internet]
```

50,000 daily active users, 15M API requests/month, 3 TB through NAT, 2 TB internet egress, 500 GB database storage.

| Line item | Baseline per month |
| --- | --- |
| Compute | $485.89 |
| Database instance | $259.88 |
| Database storage | $115.00 |
| NAT gateway hours and processing | $171.09 |
| Public IPv4 | $3.65 |
| Internet egress | $175.32 |
| S3 storage and requests | $121.06 |
| **Total** | **$1,331.89** |

## Optimization strategy

Savings are for each change applied **alone**. They do not add up exactly when combined. All six together: $764.51/month, a saving of $567.38 (42.6%).

| Strategy | Trade-off / SLA impact | Monthly saving | % of baseline |
| --- | --- | --- | --- |
| Right-size to t3.large | Half the memory and vCPU; check memory use first | $242.94 | 18.2% |
| 1-year Savings Plan | One-year financial commitment | $136.05 | 10.2% |
| S3 gateway VPC endpoint | Route table change; same Region only | $92.62 | 7.0% |
| CloudFront CDN | Cache invalidation to manage | $88.28 | 6.6% |
| S3 lifecycle tiering | Retrieval fees and minimum storage periods | $50.69 | 3.8% |
| Redis and db.t4g.large (still Multi-AZ) | Burstable database; new component to run | $24.82 | 1.9% |

## Setup

No dependencies. Open `index.html` in a browser, or run `npx serve`. Tests (Node 18+): `node --test calc.test.js`.

## Formulas and assumptions

us-east-1, 730 hours/month, 1 TB = 1024 GB. All rates are in `calc.js`.

- Compute = VMs x 730 x hourly rate x (1 - 0.28 if Savings Plan). VMs = max(2, ceil(users / 12,500)).
- NAT = 730 x $0.045 + GB x $0.045. The endpoint removes the S3 share of processed GB (default 67%, an assumption).
- Egress: first 100 GB free, then $0.09/GB, with lower tiers at high volume. CDN: first 1 TB free, then $0.085/GB (flat, simplified).
- Lifecycle: 30% Standard, 40% Standard-IA, 30% Glacier Instant Retrieval (assumption).
- NAT, egress and requests scale with users. Database size does not.
- Unit cost = total / daily users, and total / requests x 10,000.
- Not modeled: load balancer, cross-AZ transfer, backups, CloudFront request fees, S3 retrieval and transition fees.

## Price verification

Check each rate in the [AWS Pricing Calculator](https://calculator.aws) and record the result.

| Rate used | Value | Verified on AWS (date) |
| --- | --- | --- |
| t3.xlarge / t3.large per hour | $0.1664 / $0.0832 | |
| Savings Plan discount | 28% | |
| db.m5.large / db.t4g.large Multi-AZ per hour | $0.356 / $0.258 | |
| RDS gp3 Multi-AZ per GB-month | $0.23 | |
| NAT per hour / per GB | $0.045 / $0.045 | |
| Internet egress per GB | $0.09 | |
| CloudFront per GB | $0.085 | |
| S3 Standard / IA / Glacier IR per GB | $0.023 / $0.0125 / $0.004 | |
| cache.t4g.small per hour | $0.032 | |

## AI disclosure and prompt appendix

- **Tool:** Gemini.
- **Prompt submitted:**
```
Act as a senior Cloud Solutions Architect and FinOps specialist. Model and optimize the monthly cost of a web application on AWS (us-east-1).

Baseline:
- Compute: 4 always-on t3.xlarge VMs, On-Demand, about 18% average CPU.
- Database: 1 Multi-AZ PostgreSQL db.m5.large, 500 GB gp3, 2000 provisioned IOPS.
- Network: NAT gateway processing 3 TB/month, plus 2 TB/month internet egress.
- Storage: 5 TB S3 Standard, 500,000 PUT and 2,000,000 GET requests a month.
- Caching: none.

Give me:
1. A monthly line-item cost table.
2. At least 4 optimizations with savings.
3. The formulas and price assumptions.
```

| Finding | Second AI's draft | Correction | Effect |
| --- | --- | --- | --- |
| Database hourly rate | $0.342 (matches the MySQL rate) | $0.356 for PostgreSQL Multi-AZ | +$10.22/month |
| Public IPv4 address | Left out | $0.005/hour | +$3.65/month |
| gp3 included IOPS at 500 GB | 3,000 | 12,000 | No cost change here |

- **Also correct in its draft:** NAT hourly and processing fees, internet egress with 100 GB free, and S3 rates match this calculator.


## QA test summary

- [x] Automated: 10 tests pass (baseline total, line-item sum, compounded discount, edge inputs).
- [x] Automated browser run: no console messages; no horizontal overflow at 1920 px and 390 px; reset returns to baseline.
- [x] Manual: toggles update totals live.
- [x] Manual: DevTools mobile view.
- [x] Manual: DevTools Console and Network tabs on the deployed URL.

**Live demo:** https://apparch-week11-finops-cost-optimize.vercel.app/
