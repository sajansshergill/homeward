CREATE TABLE dbo.points_ledger (
  ledger_id   BIGINT IDENTITY(1,1) PRIMARY KEY,
  member_id   INT           NOT NULL REFERENCES dbo.loyalty_members(member_id),
  delta       INT           NOT NULL,
  reason      VARCHAR(40)   NOT NULL,
  posted_at   DATETIME2(0)  NOT NULL DEFAULT SYSDATETIME()
);
GO

CREATE OR ALTER PROCEDURE dbo.usp_post_points
  @member_id INT,
  @delta     INT,
  @reason    VARCHAR(40)
AS
BEGIN
  SET NOCOUNT ON;
  BEGIN TRANSACTION;

    INSERT INTO dbo.points_ledger (member_id, delta, reason)
    VALUES (@member_id, @delta, @reason);

    UPDATE dbo.loyalty_members
       SET points_balance = points_balance + @delta,
           tier = CASE
                    WHEN points_balance + @delta >= 20000 THEN 'GOLD'
                    WHEN points_balance + @delta >= 5000  THEN 'SILVER'
                    ELSE 'BRONZE'
                  END
     WHERE member_id = @member_id;

  COMMIT TRANSACTION;
END;
GO