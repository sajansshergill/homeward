"""Generate deterministic synthetic legacy data and load it into the three databases.

    python legacy/seed/generate_synthetic_data.py --scale 0.02 --partner-out landing/partner

The same --scale and seed always produce the same rows, so reconciliation
results are reproducible. Messiness is driven by messiness_profile.yaml.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml
from faker import Faker

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_ddl import mssql_conn, oracle_conn, pg_conn  # noqa: E402

HERE = Path(__file__).resolve().parent
PROFILE = yaml.safe_load((HERE / "messiness_profile.yaml").read_text())

REGIONS = ["NE", "SE", "MW", "SW", "WC", "MT", "ON", "BC"]
CANADIAN = {"ON", "BC"}
TRIP_TYPES = ["RT", "FP", "GT", "SO"]
TRIP_TYPE_WORDS = {"RT": "Road Trip", "FP": "Family Getaway", "GT": "Group Tour", "SO": "Solo Escape"}
CITIES = {
    "NE": ["Boston", "Portland ME", "Burlington", "Newport", "Lake Placid"],
    "SE": ["Savannah", "Asheville", "Charleston", "Key West", "Nashville"],
    "MW": ["Chicago", "Door County", "Mackinac Island", "Madison", "Duluth"],
    "SW": ["Sedona", "Santa Fe", "Moab", "Grand Canyon", "Austin"],
    "WC": ["Big Sur", "Napa", "San Diego", "Monterey", "Lake Tahoe"],
    "MT": ["Jackson Hole", "Yellowstone", "Glacier", "Boulder", "Banff Gateway"],
    "ON": ["Toronto", "Niagara Falls", "Muskoka", "Ottawa", "Prince Edward County"],
    "BC": ["Vancouver", "Whistler", "Victoria", "Tofino", "Okanagan"],
}
FOREIGN = ["CAD", "EUR", "GBP", "MXN"]
FX_TO_USD = {"USD": 1.0, "CAD": 0.73, "EUR": 1.08, "GBP": 1.27, "MXN": 0.055}
TODAY = date(2026, 12, 1)
CENT = Decimal("0.01")


def money(x: float | Decimal) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Data:
    travelers: list[tuple] = field(default_factory=list)
    trips: list[tuple] = field(default_factory=list)
    stops: list[tuple] = field(default_factory=list)
    bookings: list[tuple] = field(default_factory=list)
    members: list[tuple] = field(default_factory=list)
    payments: list[tuple] = field(default_factory=list)
    refunds: list[tuple] = field(default_factory=list)
    ledger: list[tuple] = field(default_factory=list)
    surveys: list[tuple] = field(default_factory=list)
    intents: list[tuple] = field(default_factory=list)


class Generator:
    def __init__(self, scale: float, seed: int):
        self.rng = random.Random(seed)
        self.fake = Faker("en_US")
        self.fake.seed_instance(seed)
        vol = PROFILE["volumes"]
        self.n_travelers = max(200, int(vol["travelers"] * scale))
        self.n_trips = max(40, int(vol["trips"] * scale))
        self.n_bookings = max(500, int(vol["bookings"] * scale))
        self.d = Data()
        self.trip_by_id: dict[int, tuple] = {}
        self.traveler_email: dict[int, str | None] = {}
        self.member_of_traveler: dict[int, int] = {}

    def chance(self, p: float) -> bool:
        return self.rng.random() < p

    # ------------------------------------------------------------ travelers
    def phone(self) -> str:
        a, b, c = self.rng.randint(200, 989), self.rng.randint(200, 999), self.rng.randint(0, 9999)
        fmt = self.rng.choice(["({a}) {b}-{c:04d}", "{a}-{b}-{c:04d}", "{a}.{b}.{c:04d}",
                               "+1{a}{b}{c:04d}", "{a}{b}{c:04d}"])
        return fmt.format(a=a, b=b, c=c)

    def gen_travelers(self) -> None:
        p = PROFILE["travelers"]
        for tid in range(1, self.n_travelers + 1):
            first, last = self.fake.first_name(), self.fake.last_name()
            domain = self.rng.choice(["gmail.com", "yahoo.com", "outlook.com", "icloud.com"])
            email: str | None = f"{first}.{last}{tid}@{domain}".lower()
            if self.chance(p["null_email_rate"]):
                email = None
            elif self.chance(p["bad_email_rate"]):
                email = email.replace("@", ".at.")
            if email and self.chance(0.1):
                email = f"  {email.upper()} "  # legacy app never normalized case/whitespace
            self.traveler_email[tid] = email.strip().lower() if email else None
            created = datetime(2012, 1, 1) + timedelta(days=self.rng.randint(0, 5000))
            updated = created + timedelta(days=self.rng.randint(0, 900))
            self.d.travelers.append((
                tid, first, last, email, self.phone(),
                datetime.combine(self.fake.date_of_birth(minimum_age=18, maximum_age=85),
                                 datetime.min.time()),
                self.rng.choice(REGIONS), created, updated,
                "Y" if self.chance(p["soft_delete_rate"]) else "N",
            ))

    # ------------------------------------------------------------ trips
    def gen_trips(self) -> None:
        stop_id = 1
        for trip_id in range(1, self.n_trips + 1):
            ttype = self.rng.choice(TRIP_TYPES)
            origin = self.rng.choice(REGIONS)
            dest = self.rng.choice(REGIONS)
            start = date(2019, 1, 1) + timedelta(days=self.rng.randint(0, 2900))
            n_stops = self.rng.randint(2, 6)
            nights = [self.rng.randint(1, 4) for _ in range(n_stops)]
            end = start + timedelta(days=sum(nights))
            currency = "CAD" if origin in CANADIAN else "USD"
            row = (
                trip_id, f"{ttype}-{start.year}-{trip_id:05d}", ttype,
                f"{self.rng.choice(CITIES[dest])} {TRIP_TYPE_WORDS[ttype]}",
                origin, dest, datetime.combine(start, datetime.min.time()),
                datetime.combine(end, datetime.min.time()),
                self.rng.choice([12, 20, 28, 40, 56]),
                money(self.rng.randint(40, 400) * 10), currency,
            )
            self.d.trips.append(row)
            self.trip_by_id[trip_id] = row
            cities = self.rng.sample(CITIES[dest], k=min(n_stops, len(CITIES[dest])))
            for seq, (city, n) in enumerate(zip(cities, nights, strict=False), start=1):
                self.d.stops.append((stop_id, trip_id, seq, city, n))
                stop_id += 1

    # ------------------------------------------------------------ bookings
    @staticmethod
    def calc_total(base: Decimal, adults: int, children: int) -> Decimal:
        """Mirror of pkg_booking_rules.calc_total."""
        total = base * adults + base * Decimal("0.5") * children
        if adults + children >= 6:
            total = total * Decimal("0.9")
        return money(total)

    def gen_bookings(self) -> None:
        p = PROFILE["bookings"]
        for bid in range(1, self.n_bookings + 1):
            trip = self.trip_by_id[self.rng.randint(1, self.n_trips)]
            trip_id, _, ttype, _, _, _, start, end, _, base, trip_ccy = trip
            adults = self.rng.randint(1, 4)
            children = self.rng.randint(1, 3) if ttype == "FP" else self.rng.choice([0, 0, 0, 1, 2])
            if ttype == "GT":
                adults += self.rng.randint(2, 6)
            party = adults + children
            if self.chance(p["party_size_mismatch_rate"]):
                party += 1

            if end.date() < TODAY:
                status = "X" if self.chance(0.08) else "D"
            else:
                status = "X" if self.chance(0.05) else self.rng.choice(["C", "C", "C", "P"])
            if self.chance(p["unknown_status_rate"]):
                status = "Q"
            elif self.chance(p["lowercase_status_rate"]):
                status = status.lower()

            booked_on = start - timedelta(days=self.rng.randint(7, 270), hours=self.rng.randint(0, 23))
            total = self.calc_total(base, adults, children)
            currency = trip_ccy
            if self.chance(p["foreign_currency_rate"]):
                currency = self.rng.choice([c for c in FOREIGN if c != trip_ccy])
                usd = float(total) * FX_TO_USD[trip_ccy]
                total = money(usd / FX_TO_USD[currency])

            self.d.bookings.append((
                bid, trip_id, self.rng.randint(1, self.n_travelers), party, adults, children,
                status, booked_on, total, currency,
                "Y" if self.chance(p["soft_delete_rate"]) else "N",
                booked_on + timedelta(days=self.rng.randint(0, 30)),
            ))

    # ------------------------------------------------------------ loyalty
    def gen_members(self) -> None:
        p = PROFILE["loyalty_members"]
        mid = 0
        for trow in self.d.travelers:
            tid, first, last = trow[0], trow[1], trow[2]
            if not self.chance(p["member_rate"]):
                continue
            mid += 1
            email = self.traveler_email[tid]
            ref: str | None = self.rng.choice([f"T-{tid:06d}", str(tid), f"TRV{tid}"])
            if self.chance(p["unmatched_rate"]):
                ref, email = None, f"{first}.{last}.{mid}@oldmail.net".lower()
            elif self.chance(p["ref_missing_rate"]):
                ref = None
            points = self.rng.randint(0, 30000)
            tier = "GOLD" if points >= 20000 else "SILVER" if points >= 5000 else "BRONZE"
            enrolled = datetime(2014, 1, 1) + timedelta(minutes=self.rng.randint(0, 6_000_000))
            self.d.members.append((
                mid, ref, email, f"{first} {last}", tier, points, enrolled,
                self.rng.choice(["America/New_York", "America/Chicago", "America/Denver",
                                 "America/Los_Angeles", "America/Toronto", "America/Vancouver"]),
            ))
            if ref is not None or email == self.traveler_email[tid]:
                self.member_of_traveler[tid] = mid
            self.d.ledger.append((mid, points, "OPENING_BALANCE", enrolled))

    # ------------------------------------------------------------ payments
    def booking_ref(self, bid: int) -> str:
        return self.rng.choice([f"BK{bid}", f"BK-{bid:07d}", f" bk{bid} "])

    def gen_payments(self) -> None:
        pp, rp = PROFILE["payments"], PROFILE["refunds"]
        pay_id, refund_id = 0, 0
        for b in self.d.bookings:
            bid, _, traveler, *_rest = b
            status, booked_on, total, currency = b[6].upper(), b[7], b[8], b[9]
            if status == "P" and self.chance(0.5):
                continue  # pending bookings often unpaid
            member = self.member_of_traveler.get(traveler)
            if self.chance(pp["split_payment_rate"]):
                deposit = money(total * Decimal("0.3"))
                parts = [deposit, total - deposit]
            else:
                parts = [total]
            ccy = "XXX" if self.chance(pp["unknown_currency_rate"]) else currency
            ref_bid = bid
            if self.chance(pp["orphan_booking_ref_rate"]):
                ref_bid = 90_000_000 + bid  # never existed
            booking_payments = []
            for i, amount in enumerate(parts):
                pay_id += 1
                paid_at = booked_on + timedelta(days=30 * i, minutes=self.rng.randint(5, 600))
                row = (pay_id, self.booking_ref(ref_bid), member, amount, ccy, paid_at,
                       self.rng.choice(["CARD", "CARD", "ACH", "PAYPAL", "GIFT"]), "SETTLED")
                self.d.payments.append(row)
                booking_payments.append(row)
            if status == "X" and self.chance(rp["refund_rate_on_cancelled"]):
                for prow in booking_payments:
                    refund_id += 1
                    amt = prow[3]
                    if self.chance(rp["partial_refund_rate"]):
                        amt = money(amt * Decimal("0.8"))
                    self.d.refunds.append((
                        refund_id, prow[0], amt, prow[4],
                        prow[5] + timedelta(days=self.rng.randint(1, 20)),
                        self.rng.choice(["CUSTOMER_CANCEL", "WEATHER", "OPERATOR_CANCEL", None]),
                    ))

    # ------------------------------------------------------------ surveys
    def gen_surveys(self) -> None:
        sp = PROFILE["surveys"]
        weights = sp["shape_weights"]
        rate = PROFILE["volumes"]["survey_rate_on_completed"]
        sid = 0
        for b in self.d.bookings:
            if b[6].upper() != "D" or not self.chance(rate):
                continue
            sid += 1
            trip = self.trip_by_id[b[1]]
            submitted = (trip[7] + timedelta(days=self.rng.randint(1, 21),
                                             minutes=self.rng.randint(0, 1440))
                         ).replace(tzinfo=timezone.utc)
            rating = self.rng.choices([1, 2, 3, 4, 5], weights=[2, 3, 10, 35, 50])[0]
            if self.chance(sp["out_of_range_rating_rate"]):
                rating = 7
            text = self.fake.sentence(nb_words=self.rng.randint(4, 14))
            shape = self.rng.choices(list(weights), weights=list(weights.values()))[0]
            if shape == "v1":
                response = {"rating": rating, "comment": text}
            elif shape == "v2":
                response = {"overall_score": str(rating), "comments": text}
            else:
                response = {"score": rating, "feedback": text, "would_recommend": rating >= 4}
            self.d.surveys.append((sid, self.booking_ref(b[0]).strip(),
                                   self.traveler_email.get(b[2]), submitted, json.dumps(response)))
            if self.chance(0.7):
                self.d.intents.append((sid, rating >= 4 or self.chance(0.2),
                                       self.rng.choice(list(TRIP_TYPE_WORDS.values()) + [None])))

    def generate(self) -> Data:
        self.gen_travelers()
        self.gen_trips()
        self.gen_bookings()
        self.gen_members()
        self.gen_payments()
        self.gen_surveys()
        return self.d


# ---------------------------------------------------------------- loaders
def batched(rows: list[tuple], size: int = 5000):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def load_oracle(d: Data) -> None:
    with oracle_conn() as conn, conn.cursor() as cur:
        cur.execute("ALTER TRIGGER trg_booking_audit DISABLE")
        specs = [
            ("travelers", 10, d.travelers),
            ("trips", 11, d.trips),
            ("itinerary_stops", 5, d.stops),
            ("bookings", 12, d.bookings),
        ]
        for table, ncols, rows in specs:
            binds = ", ".join(f":{i}" for i in range(1, ncols + 1))
            for chunk in batched(rows):
                cur.executemany(f"INSERT INTO {table} VALUES ({binds})", chunk)
            conn.commit()
            print(f"  oracle    {table:<18} {len(rows):>9,}")
        cur.execute("ALTER TRIGGER trg_booking_audit ENABLE")
        cur.callproc("pkg_booking_rules.refresh_derived_totals")
        conn.commit()


def load_sqlserver(d: Data) -> None:
    with mssql_conn() as conn:
        cur = conn.cursor()
        specs = [
            ("dbo.loyalty_members", 8, d.members, ""),
            ("dbo.payments", 8, d.payments, ""),
            ("dbo.refunds", 6, d.refunds, ""),
            ("dbo.points_ledger", 4, d.ledger, "(member_id, delta, reason, posted_at)"),
        ]
        for table, ncols, rows, cols in specs:
            ph = ", ".join(["%s"] * ncols)
            for chunk in batched(rows, 2000):
                cur.executemany(f"INSERT INTO {table} {cols} VALUES ({ph})", chunk)
            print(f"  sqlserver {table:<18} {len(rows):>9,}")


def load_postgres(d: Data) -> None:
    with pg_conn() as conn, conn.cursor() as cur:
        for chunk in batched(d.surveys):
            cur.executemany(
                "INSERT INTO guest_surveys VALUES (%s, %s, %s, %s, %s::jsonb)", chunk)
        print(f"  postgres  {'guest_surveys':<18} {len(d.surveys):>9,}")
        for chunk in batched(d.intents):
            cur.executemany("INSERT INTO return_intent VALUES (%s, %s, %s)", chunk)
        print(f"  postgres  {'return_intent':<18} {len(d.intents):>9,}")


# ---------------------------------------------------------------- partner files
def write_partner_files(d: Data, out: Path, rng: random.Random) -> None:
    p = PROFILE["partner"]
    trips = [t for t in d.trips if t[6].date() >= TODAY - timedelta(days=60)] or d.trips
    bus_dir, hotel_dir = out / "bus_holds", out / "hotel_confirmations"
    bus_dir.mkdir(parents=True, exist_ok=True)
    hotel_dir.mkdir(parents=True, exist_ok=True)
    base_ts = datetime(2026, 11, 1, tzinfo=timezone.utc)

    bus_rows = []
    for i in range(1, p["bus_holds"] + 1):
        ts = base_ts + timedelta(minutes=rng.randint(0, 40000))
        row = {"hold_id": f"BH{i:06d}", "partner": rng.choice(["GreyRoad", "MapleCoach", "SunLine"]),
               "trip_code": rng.choice(trips)[1], "seats": rng.randint(1, 8),
               "status": rng.choice(["HELD", "HELD", "RELEASED", "CONFIRMED"]),
               "event_ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ")}
        bus_rows.append(row)
        if rng.random() < p["duplicate_delivery_rate"]:
            dup = dict(row, status="CONFIRMED",
                       event_ts=(ts + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            bus_rows.append(dup)
    with (bus_dir / "bus_holds_20261201.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(bus_rows[0]))
        writer.writeheader()
        writer.writerows(bus_rows)

    with (hotel_dir / "hotel_confirmations_20261201.json").open("w") as fh:
        for i in range(1, p["hotel_confirmations"] + 1):
            ts = base_ts + timedelta(minutes=rng.randint(0, 40000))
            row = {"confirmation_id": f"HC{i:06d}",
                   "partner": rng.choice(["StayWell", "NorthInn", "Harbor Hotels"]),
                   "booking_ref": f"BK{rng.randint(1, len(d.bookings))}",
                   "hotel_name": f"{rng.choice(['Lakeside', 'Pine', 'Harbor', 'Summit'])} Lodge",
                   "nights": rng.randint(1, 5), "status": "CONFIRMED",
                   "event_ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ")}
            fh.write(json.dumps(row) + "\n")
            if rng.random() < p["duplicate_delivery_rate"]:
                row["status"] = "AMENDED"
                row["event_ts"] = (ts + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
                fh.write(json.dumps(row) + "\n")
    print(f"  partner   files written to {out}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", type=float, default=0.02)
    parser.add_argument("--seed", type=int, default=PROFILE["seed"])
    parser.add_argument("--partner-out", default="landing/partner")
    parser.add_argument("--no-load", action="store_true", help="generate only (dry run)")
    args = parser.parse_args()

    data = Generator(args.scale, args.seed).generate()
    print(f"Generated {len(data.bookings):,} bookings, {len(data.payments):,} payments, "
          f"{len(data.surveys):,} surveys")
    if not args.no_load:
        load_oracle(data)
        load_sqlserver(data)
        load_postgres(data)
    write_partner_files(data, Path(args.partner_out), random.Random(args.seed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
