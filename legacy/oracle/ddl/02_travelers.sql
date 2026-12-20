CREATE TABLE travelers (
  traveler_id   NUMBER(12)     PRIMARY KEY,
  first_name    VARCHAR2(60),
  last_name     VARCHAR2(60),
  email         VARCHAR2(120),          -- nullable: older walk-in bookings had none
  phone         VARCHAR2(30),           -- free text, many formats
  birth_date    DATE,
  home_region   VARCHAR2(6)    REFERENCES ref_region(code),
  created_on    DATE           DEFAULT SYSDATE NOT NULL,
  updated_on    DATE           DEFAULT SYSDATE NOT NULL,
  is_deleted    CHAR(1)        DEFAULT 'N' NOT NULL CHECK (is_deleted IN ('Y','N'))
)
/

CREATE INDEX ix_travelers_email ON travelers (LOWER(email))
/