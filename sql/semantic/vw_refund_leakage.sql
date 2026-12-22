-- Refunds that are not matched to a cancellation.
CREATE OR REPLACE VIEW ${catalog}.gold.vw_refund_leakage
COMMENT 'Refunds issued against payments whose booking was not cancelled'
AS
SELECT
  r.refund_id,
  r.payment_id,
  p.booking_id,
  b.status                                   AS booking_status,
  r.reason                                   AS refund_reason,
  r.currency,
  CAST(r.amount AS DECIMAL(18, 2))           AS refund_amount,
  CAST(r.amount_usd AS DECIMAL(18, 2))       AS refund_amount_usd,
  CAST(p.amount AS DECIMAL(18, 2))           AS payment_amount,
  CAST(r.refunded_at_utc AS TIMESTAMP)       AS refunded_at_utc,
  DATE_FORMAT(CAST(r.refunded_at_utc AS TIMESTAMP), 'yyyy-MM') AS refund_month,
  CASE
    WHEN p.payment_id IS NULL THEN 'PAYMENT_MISSING'
    WHEN b.booking_id IS NULL THEN 'BOOKING_MISSING'
    WHEN b.status <> 'CANCELLED' THEN 'BOOKING_NOT_CANCELLED'
  END                                        AS leakage_reason
FROM ${catalog}.silver.refund r
LEFT JOIN ${catalog}.silver.payment p ON p.payment_id = r.payment_id
LEFT JOIN ${catalog}.silver.booking b ON b.booking_id = p.booking_id
WHERE p.payment_id IS NULL
   OR b.booking_id IS NULL
   OR b.status <> 'CANCELLED';
