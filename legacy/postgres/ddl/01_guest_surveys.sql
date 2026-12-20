-- Post-trip surveys. The survey form changed three times, so the JSONB
-- response uses different field names depending on when it was submitted:
--   v1: {"rating": 5, "comment": "..."}
--   v2: {"overall_score": "4", "comments": "..."}
--   v3: {"score": 4, "feedback": "...", "would_recommend": true}
DROP TABLE IF EXISTS return_intent;
DROP TABLE IF EXISTS guest_surveys;

CREATE TABLE guest_surveys (
  survey_id     INTEGER       PRIMARY KEY,
  booking_ref   TEXT          NOT NULL,
  email         TEXT,
  submitted_at  TIMESTAMPTZ   NOT NULL,
  response      JSONB         NOT NULL
);

CREATE INDEX ix_guest_surveys_booking_ref ON guest_surveys (booking_ref);