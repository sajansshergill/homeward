CREATE TABLE dbo.refunds (
  refund_id    BIGINT          NOT NULL PRIMARY KEY,
  payment_id   BIGINT          NOT NULL REFERENCES dbo.payments(payment_id),
  amount       DECIMAL(12,2)   NOT NULL,
  currency     CHAR(3)         NOT NULL,
  refunded_at  DATETIME2(0)    NOT NULL,   -- server local time (America/Chicago)
  reason       VARCHAR(40)     NULL
);
GO