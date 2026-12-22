# Reconciliation rules

A domain is reconciled only when every check passes. Finance signs off reconciled domains, and cutover requires all four domains to be signed off.

## Domains

| Domain | Legacy source | Target | Business key |
|---|---|---|---|
| travelers | Oracle `TRAVELERS` | `silver.traveler`, current versions | `traveler_id` |
| bookings | Oracle `BOOKINGS` | `silver.booking` | `booking_id` |
| payments | SQL Server `dbo.payments`, with `dbo.refunds` | `silver.payment`, `silver.refund` | `payment_id`, `refund_id` |
| feedback | PostgreSQL `guest_surveys` | `silver.feedback` | `survey_id` |

## Checks

| Check | Rule |
|---|---|
| Row count | The number of legacy rows, after documented exclusions, equals the number of target rows |
| Financial sums | Amounts match to the cent for each currency and month. Counts per group must also match. Source control totals stored in the extraction manifest must match the landed rows |
| Key completeness | Every legacy key exists in the target. The target has no extra keys, duplicate keys or null keys |
| Hash diff | For each key, SHA-256 over the comparable canonical columns is equal. Differences are classified as missing, extra, changed or duplicate, and changed rows list the columns that differ |
| Source fingerprint | Row hashes written by the extractor match hashes recomputed from bronze, which shows ingestion preserved every value |
| Refund checks | The payments domain also checks refund key completeness, refund hashes and refund sums |

Travelers and feedback have no monetary amounts, so their financial sum check is recorded as passed with that explanation.

## Documented exclusions

These rows are removed from the legacy side before comparison:

1. Soft-deleted Oracle rows, where `is_deleted = 'Y'`. They remain in bronze for audit.
2. Rows that break a documented data-quality rule in the source and are stored in the matching `*_quarantine` table:
   - travelers with an email that is not a valid address;
   - bookings with an unknown status code, a party size different from adults plus children, or an unsupported currency;
   - payments whose booking reference points at a booking that does not exist, or with an unsupported currency;
   - refunds whose payment does not exist, or with an unsupported currency;
   - surveys with a rating outside 1 to 5 or a booking reference that cannot be parsed.

Exclusions are decided from the legacy data. If a valid legacy row is damaged during migration and ends up in quarantine, it is still expected in the target and the checks report it as missing.

Financial sums include quarantined rows on both sides, so money held in quarantine is still accounted for.

## Compared columns

Values are compared after the documented normalization:

- Text is trimmed. Codes and currencies are upper case.
- Email addresses are trimmed and lower case.
- Phone numbers are compared as digits, without a leading country code 1.
- Amounts have two decimal places.
- Dates are `YYYY-MM-DD`; timestamps are `YYYY-MM-DDTHH:MM:SS`.
- Booking references such as `BK123`, `BK-0000123` and ` bk123 ` are compared as the numeric booking id.
- Survey responses from the three form versions are compared as rating, comment and recommendation.

Amounts are compared in their original currency. USD conversion is used for reporting and is checked through the currency column, because a changed currency changes the group totals.

## Outputs

- `recon.recon_results`: one row per check, with status, legacy and target values, difference and diff count.
- `recon.recon_diffs`: up to 50 sample differences per check, with key, difference type and the legacy and target values.
- `recon.migration_signoff`: domain status.

## Sign-off states

```
PENDING -> EXTRACTED -> RECONCILING -> RECONCILED -> SIGNED_OFF
                              \-> FAILED
```

`SIGNED_OFF` requires status `RECONCILED`, every check passed, and a named approver. A new reconciliation run clears an earlier approval.

## Drift detection

`tests/reconciliation/test_drift_injection.py` injects deleted, duplicated, altered and mis-currencied rows into the migrated tables. Every injected scenario must make the affected domain fail, and sign-off must be refused.
