CREATE OR REPLACE PACKAGE BODY pkg_booking_rules AS

  FUNCTION calc_total (
    p_trip_id   IN trips.trip_id%TYPE,
    p_adults    IN NUMBER,
    p_children  IN NUMBER
  ) RETURN NUMBER IS
    v_base   trips.base_price%TYPE;
    v_total  NUMBER;
  BEGIN
    SELECT base_price INTO v_base FROM trips WHERE trip_id = p_trip_id;

    v_total := (v_base * p_adults) + (v_base * c_child_rate * p_children);

    IF (p_adults + p_children) >= c_group_min_size THEN
      v_total := v_total * (1 - c_group_discount);
    END IF;

    RETURN ROUND(v_total, 2);
  END calc_total;

  PROCEDURE create_booking (
    p_booking_id   IN bookings.booking_id%TYPE,
    p_trip_id      IN bookings.trip_id%TYPE,
    p_traveler_id  IN bookings.lead_traveler_id%TYPE,
    p_adults       IN NUMBER,
    p_children     IN NUMBER
  ) IS
    v_currency trips.currency%TYPE;
  BEGIN
    SELECT currency INTO v_currency FROM trips WHERE trip_id = p_trip_id;

    INSERT INTO bookings (booking_id, trip_id, lead_traveler_id, party_size, adults,
                          children, status_code, booked_on, total_amount, currency)
    VALUES (p_booking_id, p_trip_id, p_traveler_id, p_adults + p_children, p_adults,
            p_children, 'P', SYSDATE, calc_total(p_trip_id, p_adults, p_children), v_currency);
  END create_booking;

  PROCEDURE soft_delete_booking (p_booking_id IN bookings.booking_id%TYPE) IS
  BEGIN
    UPDATE bookings
       SET is_deleted = 'Y',
           updated_on = SYSDATE
     WHERE booking_id = p_booking_id;
  END soft_delete_booking;

  PROCEDURE refresh_derived_totals IS
  BEGIN
    UPDATE bookings b
       SET b.total_amount = calc_total(b.trip_id, b.adults, b.children)
     WHERE b.is_deleted = 'N'
       AND b.party_size = b.adults + b.children
       AND b.currency = (SELECT t.currency FROM trips t WHERE t.trip_id = b.trip_id);
    COMMIT;
  END refresh_derived_totals;

END pkg_booking_rules;
/