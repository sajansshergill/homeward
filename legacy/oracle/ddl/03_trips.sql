CREATE TABLE trips (
  trip_id             NUMBER(10)     PRIMARY KEY,
  trip_code           VARCHAR2(20)   NOT NULL UNIQUE,
  trip_type           VARCHAR2(4)    NOT NULL REFERENCES ref_trip_type(code),
  title               VARCHAR2(120)  NOT NULL,
  origin_region       VARCHAR2(6)    REFERENCES ref_region(code),
  destination_region  VARCHAR2(6)    REFERENCES ref_region(code),
  start_date          DATE           NOT NULL,
  end_date            DATE           NOT NULL,
  capacity            NUMBER(4)      NOT NULL,
  base_price          NUMBER(10,2)   NOT NULL,   -- per adult, in trip currency
  currency            CHAR(3)        DEFAULT 'USD' NOT NULL
)
/