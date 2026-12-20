CREATE OR REPLACE TRIGGER trg_booking_audit
AFTER INSERT OR UPDATE OR DELETE ON bookings
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    INSERT INTO booking_audit (booking_id, action, new_status)
    VALUES (:NEW.booking_id, 'INSERT', :NEW.status_code);
  ELSIF UPDATING THEN
    INSERT INTO booking_audit (booking_id, action, old_status, new_status)
    VALUES (:NEW.booking_id, 'UPDATE', :OLD.status_code, :NEW.status_code);
  ELSE
    INSERT INTO booking_audit (booking_id, action, old_status)
    VALUES (:OLD.booking_id, 'DELETE', :OLD.status_code);
  END IF;
END;
/