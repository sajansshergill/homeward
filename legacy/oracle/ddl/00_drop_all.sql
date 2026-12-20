-- Drops every Homeward legacy object so the seed is repeatable.
-- Each statement ends with a line containing only "/" (sqlplus style);
-- legacy/seed/apply_ddl.py splits on that line.

BEGIN
  FOR t IN (SELECT table_name FROM user_tables
            WHERE table_name IN ('BOOKING_AUDIT','ITINERARY_STOPS','BOOKINGS','TRIPS',
                                 'TRAVELERS','REF_TRIP_TYPE','REF_BOOKING_STATUS','REF_REGION'))
  LOOP
    EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
  END LOOP;
END;
/

BEGIN
  EXECUTE IMMEDIATE 'DROP PACKAGE pkg_booking_rules';
EXCEPTION
  WHEN OTHERS THEN
    IF SQLCODE != -4043 THEN RAISE; END IF;
END;
/