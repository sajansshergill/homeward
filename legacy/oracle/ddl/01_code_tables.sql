-- Legacy code tables. The reservations app stored short codes everywhere
-- and joined to these lookups for display.

CREATE TABLE ref_trip_type (
  code         VARCHAR2(4)   PRIMARY KEY,
  description  VARCHAR2(60)  NOT NULL
)
/

CREATE TABLE ref_booking_status (
  code         CHAR(1)       PRIMARY KEY,
  description  VARCHAR2(60)  NOT NULL
)
/

CREATE TABLE ref_region (
  code         VARCHAR2(6)   PRIMARY KEY,
  name         VARCHAR2(60)  NOT NULL,
  country      CHAR(2)       NOT NULL
)
/

INSERT ALL
  INTO ref_trip_type VALUES ('RT', 'Road Trip')
  INTO ref_trip_type VALUES ('FP', 'Family Package')
  INTO ref_trip_type VALUES ('GT', 'Group Tour')
  INTO ref_trip_type VALUES ('SO', 'Solo Escape')
SELECT 1 FROM dual
/

INSERT ALL
  INTO ref_booking_status VALUES ('P', 'Pending')
  INTO ref_booking_status VALUES ('C', 'Confirmed')
  INTO ref_booking_status VALUES ('X', 'Cancelled')
  INTO ref_booking_status VALUES ('D', 'Completed')
SELECT 1 FROM dual
/

INSERT ALL
  INTO ref_region VALUES ('NE', 'Northeast', 'US')
  INTO ref_region VALUES ('SE', 'Southeast', 'US')
  INTO ref_region VALUES ('MW', 'Midwest', 'US')
  INTO ref_region VALUES ('SW', 'Southwest', 'US')
  INTO ref_region VALUES ('WC', 'West Coast', 'US')
  INTO ref_region VALUES ('MT', 'Mountain', 'US')
  INTO ref_region VALUES ('ON', 'Ontario', 'CA')
  INTO ref_region VALUES ('BC', 'British Columbia', 'CA')
SELECT 1 FROM dual
/

COMMIT
/