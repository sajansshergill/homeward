CREATE TABLE itinerary_stops (
  stop_id    NUMBER(12)     PRIMARY KEY,
  trip_id    NUMBER(10)     NOT NULL REFERENCES trips(trip_id),
  stop_seq   NUMBER(3)      NOT NULL,
  city       VARCHAR2(80)   NOT NULL,
  nights     NUMBER(3)      DEFAULT 1 NOT NULL,
  CONSTRAINT uq_trip_stop UNIQUE (trip_id, stop_seq)
)
/