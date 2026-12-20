CREATE TABLE return_intent (
  survey_id           INTEGER   PRIMARY KEY REFERENCES guest_surveys(survey_id),
  intends_to_return   BOOLEAN   NOT NULL,
  next_trip_interest  TEXT
);