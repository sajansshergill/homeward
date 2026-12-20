-- booking_ref was a free-text field: 'BK123', 'BK-000123', ' bk123 '.
CREATE TABLE dbo.payments (
  payment_id   BIGINT          NOT NULL PRIMARY KEY,
  booking_ref  VARCHAR(20)     NOT NULL,
  member_id    INT             NULL REFERENCES dbo.loyalty_members(member_id),
  amount       DECIMAL(12,2)   NOT NULL,
  currency     CHAR(3)         NOT NULL,
  paid_at      DATETIME2(0)    NOT NULL,   -- server local time (America/Chicago)
  method       VARCHAR(10)     NOT NULL,
  status       VARCHAR(10)     NOT NULL
);
GO

CREATE INDEX ix_payments_booking_ref ON dbo.payments (booking_ref);
GO