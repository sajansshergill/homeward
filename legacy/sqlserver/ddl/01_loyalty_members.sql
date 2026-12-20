-- Loyalty system. It never shared keys with the Oracle reservations core:
-- oracle_traveler_ref was typed in by agents, so it is often missing or
-- formatted three different ways ('T-000123', '123', 'TRV123').
DROP TABLE IF EXISTS dbo.points_ledger;
DROP TABLE IF EXISTS dbo.refunds;
DROP TABLE IF EXISTS dbo.payments;
DROP TABLE IF EXISTS dbo.loyalty_members;
GO

CREATE TABLE dbo.loyalty_members (
  member_id            INT            NOT NULL PRIMARY KEY,
  oracle_traveler_ref  VARCHAR(20)    NULL,
  email                NVARCHAR(120)  NULL,
  full_name            NVARCHAR(120)  NOT NULL,
  tier                 VARCHAR(10)    NOT NULL,   -- BRONZE / SILVER / GOLD
  points_balance       INT            NOT NULL DEFAULT 0,
  enrolled_at          DATETIME2(0)   NOT NULL,   -- server local time (America/Chicago)
  home_tz              VARCHAR(40)    NULL
);
GO