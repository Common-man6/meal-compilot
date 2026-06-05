# Runtime Label Leakage Report

This report checks whether runtime files directly read hidden evaluation labels.

- Status: `PASS`
- High-risk direct reads: `0`
- Total findings including informational mentions: `0`

## Findings

| Risk | File | Line | Field | Context |
| --- | --- | ---: | --- | --- |
| PASS | - | - | - | No hidden-label direct reads found. |

## Boundary

- Hidden labels may be used in data generation or offline evaluation only.
- Runtime ranking must use observable synthetic fields and user intent only.
- This text scanner detects direct field reads; it is not a formal proof of semantic independence.