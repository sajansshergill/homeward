CREATE OR REPLACE PACKAGE pkg_booking_rules AS
  -- Pricing rules the legacy reservations app applied in the database.
  c_child_rate      CONSTANT NUMBER := 0.5;   -- children pay 50% of base price
  c_group_min_size  CONSTANT NUMBER := 6;     -- parties of 6+ get a group discount
  c_group_discount  CONSTANT NUMBER := 0.10;  -- 10% off

  FUNCTION calc_total (
    p_trip_id   IN trips.trip_id%TYPE,
    p_adults    IN NUMBER,
    p_children  IN NUMBER
  ) RETURN NUMBER;

  PROCEDURE create_booking (
    p_booking_id   IN bookings.booking_id%TYPE,
    p_trip_id      IN bookings.trip_id%TYPE,
    p_traveler_id  IN bookings.lead_traveler_id%TYPE,
    p_adults       IN NUMBER,
    p_children     IN NUMBER
  );

  PROCEDURE soft_delete_booking (p_booking_id IN bookings.booking_id%TYPE);

  -- Recomputes totals for bookings priced in the trip's own currency.
  PROCEDURE refresh_derived_totals;
END pkg_booking_rules;
/