# Gold layer data dictionary

All gold tables are in `<catalog>.gold`. Surrogate keys are stable hashes of business keys. The key `-1` identifies the unknown member of a dimension.

## dim_traveler

One row per traveler version. History follows the SCD Type 2 records in `silver.traveler`.

| Column | Type | Description |
|---|---|---|
| traveler_sk | bigint | Surrogate key of the version |
| traveler_key | string | Unified traveler key, `T` followed by the Oracle id |
| traveler_id | string | Oracle traveler id |
| full_name, first_name, last_name | string | Traveler name |
| email | string | Trimmed, lower-case email |
| birth_date | date | Date of birth |
| home_region | string | Region code |
| home_region_name | string | Region name |
| loyalty_member_id | string | Matched SQL Server loyalty member |
| loyalty_tier | string | BRONZE, SILVER, GOLD or NONE |
| points_balance | integer | Loyalty points |
| is_loyalty_member | boolean | Traveler has a matched loyalty member |
| is_deleted | boolean | Soft-deleted in Oracle |
| effective_from, effective_to | timestamp | Validity interval of the version |
| is_current | boolean | Current version |
| version | integer | Version number, starting at 1 |

## dim_trip

| Column | Type | Description |
|---|---|---|
| trip_sk | bigint | Surrogate key |
| trip_id | string | Oracle trip id |
| trip_code | string | Trip code |
| trip_type | string | ROAD_TRIP, FAMILY_PACKAGE, GROUP_TOUR or SOLO_ESCAPE |
| title | string | Trip title |
| origin_region, destination_region | string | Region codes |
| route | string | Origin and destination, for example `NE-SE` |
| destination_country | string | US or CA |
| start_date, end_date | date | Trip dates |
| season | string | WINTER, SPRING, SUMMER or AUTUMN, from the start date |
| capacity | integer | Maximum travelers |
| base_price_usd | decimal | Adult base price in USD |
| stop_count | integer | Number of itinerary stops |
| nights | integer | Total nights across stops |
| is_family_or_group | boolean | Family package or group tour |

## dim_date

| Column | Type | Description |
|---|---|---|
| date_key | integer | `YYYYMMDD`, or -1 for unknown |
| full_date | date | Calendar date |
| year, quarter, month, day | integer | Calendar parts |
| month_name, day_name | string | Names |
| year_month | string | `YYYY-MM` |
| day_of_week | integer | ISO day, Monday is 1 |
| is_weekend | boolean | Saturday or Sunday |
| season | string | Season |

## fact_booking

One row per active booking. Soft-deleted bookings and bookings rejected by quality rules are excluded.

| Column | Type | Description |
|---|---|---|
| booking_sk | bigint | Surrogate key |
| booking_id | string | Oracle booking id |
| trip_sk | bigint | Trip dimension key |
| traveler_sk | bigint | Current traveler dimension key of the lead traveler |
| booked_date_key | integer | Booking date |
| trip_start_date_key | integer | Trip start date |
| status | string | PENDING, CONFIRMED, CANCELLED or COMPLETED |
| party_size, adults, children | integer | Party composition |
| party_category | string | SOLO, COUPLE, FAMILY or GROUP |
| currency | string | Original currency |
| total_amount | decimal | Amount in original currency |
| total_amount_usd | decimal | Amount in USD |
| is_cancelled, is_completed | boolean | Status flags |

## fact_payment

One row per valid payment.

| Column | Type | Description |
|---|---|---|
| payment_sk | bigint | Surrogate key |
| payment_id | string | SQL Server payment id |
| booking_id | string | Booking id parsed from the booking reference |
| booking_sk, trip_sk, traveler_sk | bigint | Related dimension and fact keys |
| paid_date_key | integer | Payment date in UTC |
| member_id | string | Loyalty member |
| method | string | CARD, BANK_TRANSFER, PAYPAL or GIFT_CARD |
| status | string | Payment status |
| currency | string | Original currency |
| amount, amount_usd | decimal | Payment amount |
| refunded_amount, refunded_amount_usd | decimal | Refunds against the payment |
| net_amount_usd | decimal | Payment minus refunds, in USD |
| has_refund | boolean | Payment has a refund |
| booking_cancelled | boolean | Related booking is cancelled |

## fact_feedback

One row per valid survey.

| Column | Type | Description |
|---|---|---|
| feedback_sk | bigint | Surrogate key |
| survey_id | string | PostgreSQL survey id |
| booking_id, booking_sk | string, bigint | Related booking |
| trip_sk, traveler_sk | bigint | Related dimensions |
| submitted_date_key | integer | Submission date |
| form_version | string | v1, v2 or v3 |
| rating | integer | Score from 1 to 5, read from any form version |
| is_promoter | boolean | Rating 4 or 5 |
| is_detractor | boolean | Rating 1 or 2 |
| would_recommend | boolean | Recommendation from form v3 |
| intends_to_return | boolean | Return intent |
| comment | string | Guest comment |

## Semantic views

| View | Description |
|---|---|
| vw_trip_performance | Completed trips, occupancy and revenue by route and season |
| vw_repeat_guests | Share of guests who booked again within 24 months, by first booking year |
| vw_family_group_share | Family and group bookings compared with solo and couple travel by month |
| vw_refund_leakage | Refunds not matched to a cancelled booking |
| vw_migration_health | Sign-off status, check results and difference counts per domain |
