#docker compose exec web python scripts/populate.py


from __future__ import annotations

import bisect
import csv
import logging
import os
import random
import unicodedata
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from itertools import accumulate
from pathlib import Path

import psycopg
import pycountry
from faker import Faker
from psycopg.rows import dict_row

logger = logging.getLogger(__name__)

USER_COLUMNS = (
    "email",
    "password_hash",
    "role",
    "account_status",
    "first_name",
    "last_name",
    "birth_date",
    "gender",
    "bio",
    "primary_language",
    "travel_style",
    "profile_photo_url",
)

CSV_PATH = Path(os.getenv("WORLDCITIES_CSV", "data/worldcities.csv"))


def get_db_connection():
    if database_url := os.getenv("DATABASE_URL"):
        return psycopg.connect(database_url, row_factory=dict_row)

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "travel_buddy"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        row_factory=dict_row,
    )


# Country from pycountry
def gen_countries() -> Iterator[tuple[str, str, str]]:
    for country in pycountry.countries:
        alpha_2 = getattr(country, "alpha_2", None)
        alpha_3 = getattr(country, "alpha_3", None)
        if not alpha_2 or not alpha_3:
            # Not every pycountry entry is guaranteed to carry both codes.
            continue
        yield (country.name[:100], alpha_2, alpha_3)


def populate_countries() -> int:
    sql = "COPY Country (name, iso2_code, iso3_code) FROM STDIN"
    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur, cur.copy(sql) as copy:
            for row in gen_countries():
                copy.write_row(row)
                count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Country")
        raise
    return count


# Destination from worldcities.csv, joined to Country on iso3
def get_country_id_map(cur) -> dict[str, int]:
    cur.execute("SELECT iso3_code, country_id FROM Country")
    return {row["iso3_code"]: row["country_id"] for row in cur}


def load_cities(country_ids: dict[str, int]) -> list[tuple]:
    """Deduped (country_id, name, region, lat, lng, population), most populous kept."""
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"World cities CSV not found: {CSV_PATH}")

    rows = []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            iso3 = (r.get("iso3") or "").strip().upper()
            country_id = country_ids.get(iso3)
            if country_id is None:
                continue  # not a recognised ISO-3166-1 country

            name = (r.get("city") or "").strip()
            if not name:
                continue

            try:
                lat = Decimal(r["lat"]).quantize(Decimal("0.000001"))
                lng = Decimal(r["lng"]).quantize(Decimal("0.000001"))
            except (InvalidOperation, KeyError, TypeError):
                continue

            if not (Decimal(-90) <= lat <= Decimal(90)):
                continue
            if not (Decimal(-180) <= lng <= Decimal(180)):
                continue

            region_raw = (r.get("admin_name") or "").strip()
            region = region_raw[:100] if region_raw else None

            try:
                population = int(r.get("population") or 0)
            except ValueError:
                population = 0

            rows.append((country_id, name[:100], region, lat, lng, population))

    rows.sort(key=lambda row: (row[0], row[1], -row[5]))
    seen, out = set(), []
    for row in rows:
        key = (row[0], row[1])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def gen_destinations(country_ids: dict[str, int]) -> Iterator[tuple]:
    for country_id, name, region, lat, lng, _pop in load_cities(country_ids):
        yield (country_id, name, region, lat, lng)


def populate_destinations() -> int:
    sql = (
        "COPY Destination " "(country_id, name, region, latitude, longitude) FROM STDIN"
    )
    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            country_ids = get_country_id_map(cur)
            if not country_ids:
                raise RuntimeError(
                    "Country table is empty — run populate_countries() first."
                )
            logger.info(
                "Loaded %d country codes for destination lookup", len(country_ids)
            )

            with cur.copy(sql) as copy:
                for row in gen_destinations(country_ids):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Destination")
        raise
    return count


def gen_users(fake: Faker, count: int) -> Iterator[tuple]:
    roles = ("user", "user", "user", "user", "admin")
    statuses = ("active", "active", "active", "passive", "suspended")
    genders = ("female", "male", "other", "prefer_not_to_say")
    travel_styles = ("budget", "backpacking", "comfort", "luxury", "adventure")
    languages = (
        "English",
        "Turkish",
        "Polish",
        "German",
        "Spanish",
        "French",
        "Italian",
    )

    for i in range(count):
        email = f"{fake.user_name().lower()}.{i}@{fake.free_email_domain().lower()}"[
            :255
        ]
        password_hash = f"$2b$12${fake.sha256()[:53]}"
        yield (
            email,
            password_hash,
            # 5 admins are enough, all of them are among the first users
            "admin" if random.choice(roles) == "admin" and i < 46 else "user",
            random.choice(statuses),
            fake.first_name()[:50],
            fake.last_name()[:50],
            fake.date_of_birth(minimum_age=18, maximum_age=75).isoformat(),
            random.choice(genders),
            fake.sentence(nb_words=12)[:500],
            random.choice(languages)[:50],
            random.choice(travel_styles),
            fake.image_url()[:255],
        )


def populate_users(count: int = 10_000, seed: int = 1923) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()

    sql = f'COPY "User" ({", ".join(USER_COLUMNS)}) FROM STDIN'

    try:
        with get_db_connection() as conn, conn.cursor() as cur, cur.copy(sql) as copy:
            for row in gen_users(fake, count):
                copy.write_row(row)
    except psycopg.Error:
        logger.exception('Failed to populate "User" table')
        raise

    return count


# (city, country) -> millions of international arrivals.
CITY_ARRIVAL_WEIGHTS_M: dict[tuple[str, str], float] = {
    # Top international arrivals (2025 estimates, millions)
    ("bangkok", "thailand"): 30.3,
    ("hong kong", "hong kong"): 23.2,
    ("london", "united kingdom"): 22.7,
    ("macao", "macao"): 20.4,
    ("macau", "macao"): 20.4,
    ("istanbul", "turkiye"): 19.7,
    ("dubai", "united arab emirates"): 19.5,
    ("mecca", "saudi arabia"): 18.7,
    ("makkah", "saudi arabia"): 18.7,
    ("antalya", "turkiye"): 18.6,
    ("paris", "france"): 18.3,
    ("kuala lumpur", "malaysia"): 17.3,
    # Additional high-volume global cities
    ("singapore", "singapore"): 18.5,
    ("delhi", "india"): 12.6,
    ("new delhi", "india"): 12.6,
    ("shenzhen", "china"): 12.2,
    ("new york", "united states"): 11.7,
    ("new york city", "united states"): 11.7,
    ("cancun", "mexico"): 10.8,
    ("mumbai", "india"): 10.6,
    ("phuket", "thailand"): 10.6,
    ("rome", "italy"): 10.1,
    ("tokyo", "japan"): 10.0,
    ("pattaya", "thailand"): 9.6,
    ("taipei", "taiwan"): 9.6,
    ("guangzhou", "china"): 9.0,
    ("prague", "czechia"): 8.9,
    ("medina", "saudi arabia"): 8.5,
    ("seoul", "south korea"): 8.4,
    ("amsterdam", "netherlands"): 8.4,
    ("agra", "india"): 8.1,
    ("miami", "united states"): 8.1,
    ("osaka", "japan"): 7.9,
    ("los angeles", "united states"): 7.5,
    ("shanghai", "china"): 7.5,
    ("ho chi minh city", "vietnam"): 7.2,
    ("denpasar", "indonesia"): 7.2,
    ("bali", "indonesia"): 7.2,
    ("barcelona", "spain"): 6.7,
    ("las vegas", "united states"): 6.6,
    ("milan", "italy"): 6.5,
    ("chennai", "india"): 6.4,
    ("vienna", "austria"): 6.4,
    ("johor bahru", "malaysia"): 6.4,
    ("jaipur", "india"): 6.4,
    # Further popular cities & travel hubs
    ("madrid", "spain"): 6.2,
    ("lisbon", "portugal"): 5.8,
    ("athens", "greece"): 5.6,
    ("dublin", "ireland"): 5.5,
    ("san francisco", "united states"): 5.2,
    ("orlando", "united states"): 5.1,
    ("toronto", "canada"): 4.9,
    ("vancouver", "canada"): 4.7,
    ("sydney", "australia"): 4.5,
    ("melbourne", "australia"): 4.2,
    ("chiang mai", "thailand"): 4.1,
    ("kyoto", "japan"): 4.0,
    ("florence", "italy"): 3.9,
    ("venice", "italy"): 3.8,
    ("budapest", "hungary"): 3.7,
    ("berlin", "germany"): 3.6,
    ("munich", "germany"): 3.5,
    ("zurich", "switzerland"): 3.4,
    ("copenhagen", "denmark"): 3.3,
    ("stockholm", "sweden"): 3.1,
    ("marrakech", "morocco"): 3.0,
    ("cairo", "egypt"): 2.9,
    ("doha", "qatar"): 2.8,
    ("abu dhabi", "united arab emirates"): 2.7,
    ("honolulu", "united states"): 2.6,
    ("seattle", "united states"): 2.5,
    ("boston", "united states"): 2.4,
    ("chicago", "united states"): 2.3,
    ("mexico city", "mexico"): 2.2,
    ("rio de janeiro", "brazil"): 2.1,
    ("buenos aires", "argentina"): 2.0,
    ("lima", "peru"): 1.9,
    ("cape town", "south africa"): 1.8,
    ("reykjavik", "iceland"): 1.7,
    ("edinburgh", "united kingdom"): 1.6,
    ("porto", "portugal"): 1.5,
    ("seville", "spain"): 1.4,
    ("krakow", "poland"): 1.3,
}

COUNTRY_ALIASES: dict[str, str] = {
    "turkey": "turkiye",
    "usa": "united states",
    "us": "united states",
    "united states of america": "united states",
    "uk": "united kingdom",
    "great britain": "united kingdom",
    "uae": "united arab emirates",
    "macau": "macao",
    "macao sar": "macao",
    "hong kong sar": "hong kong",
    "czech republic": "czechia",
    "korea, south": "south korea",
    "republic of korea": "south korea",
    "holland": "netherlands",
    "viet nam": "vietnam",
}

DEFAULT_DESTINATION_WEIGHT = 1


def _normalize_country(country: str | None) -> str:
    c = _normalize_name(country or "")
    return COUNTRY_ALIASES.get(c, c)


def _normalize_name(name: str) -> str:
    """Lowercase, trim, and strip diacritics so 'Cancún' matches 'cancun'."""
    decomposed = unicodedata.normalize("NFKD", name.strip().lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _weighted_choice(
    rng: random.Random,
    items: list[int],
    cum_weights: list[float],
    total: float,
) -> int:
    r = rng.random() * total
    idx = bisect.bisect_right(cum_weights, r)
    return items[min(idx, len(items) - 1)]


TRIP_COUNT_WEIGHTS = (
    15,
    20,
    18,
    14,
    11,
    8,
    6,
    4,
    2,
    1.5,
    0.5,
)


def gen_trips(
    user_ids: list[int],
    weighted_destinations: list[tuple[int, float]],
    reference_date: date | None = None,
    rng: random.Random | None = None,
) -> Iterator[tuple]:
    rng = rng or random.Random()

    dest_ids = [d_id for d_id, _ in weighted_destinations]
    dest_weights = [w for _, w in weighted_destinations]
    cum_weights = list(accumulate(dest_weights))
    total_weight = cum_weights[-1]

    styles = ("budget", "backpacking", "comfort", "adventure", "luxury")
    style_weights = (35, 25, 25, 10, 5)

    budget_bands = {
        "budget": (200, 800),
        "backpacking": (150, 600),
        "comfort": (800, 2_500),
        "adventure": (500, 1_500),
        "luxury": (3_000, 15_000),
    }

    today = reference_date or date.today()

    trip_counts = range(len(TRIP_COUNT_WEIGHTS))
    for user_id in user_ids:
        n_trips = rng.choices(trip_counts, weights=TRIP_COUNT_WEIGHTS, k=1)[0]
        for _ in range(n_trips):
            destination_id = _weighted_choice(rng, dest_ids, cum_weights, total_weight)
            start_date = today + timedelta(days=rng.randint(-730, 730))
            end_date = start_date + timedelta(days=rng.randint(0, 30))

            style = rng.choices(styles, weights=style_weights, k=1)[0]

            if rng.random() < 0.30:
                budget = None
            else:
                low, high = budget_bands[style]
                budget = round(rng.uniform(low, high), 2)

            visibility = rng.choices(("public", "private"), weights=(75, 25), k=1)[0]

            yield (
                user_id,
                destination_id,
                start_date.isoformat(),
                end_date.isoformat(),
                budget,
                style,
                visibility,
            )


POPULATION_SCALE = (
    1.0  # weight of a 1M-person city, in the same units as arrivals (millions)
)
POPULATION_EXPONENT = 0.5  # <1 damps the skew (sqrt)
POPULATION_CAP = 1.0  # unlisted cities can't outweigh the curated table
MIN_WEIGHT = 0.05  # floor for pop == 0 / missing


def _population_weight(population: int) -> float:
    w = POPULATION_SCALE * (max(population, 0) / 1_000_000) ** POPULATION_EXPONENT
    return min(max(w, MIN_WEIGHT), POPULATION_CAP)


def populate_trips(
    seed: int = 1923,
    reference_date: date | None = None,
    popularity_exponent: float = 1.0,
) -> int:
    rng = random.Random(seed)

    sql = (
        "COPY Trip "
        "(user_id, destination_id, start_date, end_date, budget, travel_style, visibility) "
        "FROM STDIN"
    )

    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            cur.execute('SELECT user_id FROM "User" ORDER BY user_id')
            user_ids = [r["user_id"] for r in cur]

            cur.execute(
                "SELECT d.destination_id, d.country_id, d.name AS name, c.name AS country "
                "FROM Destination d "
                "JOIN Country c ON c.country_id = d.country_id "
                "ORDER BY d.destination_id"
            )
            dest_rows = cur.fetchall()
            if not user_ids:
                raise RuntimeError("User table is empty — run populate_users() first.")
            if not dest_rows:
                raise RuntimeError(
                    "Destination table is empty — run populate_destinations() first."
                )

            population_by_key = {
                (cid, name): pop
                for cid, name, _r, _la, _lo, pop in load_cities(get_country_id_map(cur))
            }

            weighted_destinations = []
            matched = 0
            for r in dest_rows:
                key = (_normalize_name(r["name"]), _normalize_country(r["country"]))
                base_weight = CITY_ARRIVAL_WEIGHTS_M.get(key)
                if base_weight is not None:
                    matched += 1
                else:
                    pop = population_by_key.get((r["country_id"], r["name"]), 0)
                    base_weight = _population_weight(pop)
                weighted_destinations.append(
                    (r["destination_id"], base_weight**popularity_exponent)
                )
            logger.info(
                "Loaded %d users and %d destinations (%d matched real-world arrival weights) for trip generation",
                len(user_ids),
                len(weighted_destinations),
                matched,
            )

            with cur.copy(sql) as copy:
                for row in gen_trips(
                    user_ids,
                    weighted_destinations,
                    reference_date=reference_date,
                    rng=rng,
                ):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception('Failed to populate "Trip"')
        raise

    return count


def gen_matches(
    public_trips: list[tuple[int, int, int, date, date]],
    reference_time: datetime,
) -> Iterator[tuple]:
    # same rule as the app: same city, overlapping dates, two different travelers
    trips_by_city: dict[int, list[tuple]] = {}
    for trip in public_trips:
        trips_by_city.setdefault(trip[2], []).append(trip)

    seen_pairs: set[tuple[int, int]] = set()

    for trip_id, user_id, destination_id, start, end in public_trips:
        buddies = [
            (other_id, other_start)
            for other_id, other_user, _, other_start, other_end in trips_by_city[destination_id]
            if other_user != user_id and other_start <= end and other_end >= start
        ]
        if not buddies:
            continue

        n_requests = random.choices([0, 1, 2, 3, 4], weights=[15, 35, 25, 15, 10])[0]
        for target_trip_id, target_start in random.sample(
            buddies, min(n_requests, len(buddies))
        ):
            pair = tuple(sorted((trip_id, target_trip_id)))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            status = random.choices(
                ("pending", "accepted", "rejected"),
                weights=(35, 50, 15),
            )[0]

            # people match before they travel, and never in the future
            days_together = datetime.combine(max(start, target_start), datetime.min.time())
            created_at = min(reference_time, days_together) - timedelta(
                days=random.randint(8, 60),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            responded_at = None
            if status != "pending":
                responded_at = created_at + timedelta(hours=random.randint(1, 24 * 7))

            yield (
                trip_id,
                target_trip_id,
                status,
                created_at.isoformat(sep=" "),
                responded_at.isoformat(sep=" ") if responded_at else None,
            )


def populate_matches(
    seed: int = 1923,
    reference_time: datetime | None = None,
) -> int:
    random.seed(seed)
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = (
        "COPY Match "
        "(requester_trip_id, target_trip_id, status, created_at, responded_at) "
        "FROM STDIN"
    )

    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT trip_id, user_id, destination_id, start_date, end_date FROM Trip "
                "WHERE visibility = 'public' ORDER BY trip_id"
            )
            public_trips = [tuple(r.values()) for r in cur]

            if len(public_trips) < 2:
                raise RuntimeError(
                    "Not enough public trips to form matches — run populate_trips() first."
                )
            if len({t[1] for t in public_trips}) < 2:
                raise RuntimeError(
                    "All public trips belong to the same user — cannot form matches."
                )

            logger.info(
                "Loaded %d public trips (%d users) for match generation",
                len(public_trips),
                len({t[1] for t in public_trips}),
            )

            with cur.copy(sql) as copy:
                for row in gen_matches(public_trips, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Match")
        raise

    return count


ACTIVITY_TITLES = (
    "Sunset photo walk",
    "Street food crawl",
    "Guided museum tour",
    "Historical walking tour",
    "Hiking day trip",
    "Local cooking class",
    "Coffee and city stroll",
    "Wine tasting evening",
    "Bike ride around town",
    "Language exchange meetup",
    "Beach volleyball",
    "Rooftop sunset drinks",
    "Kayaking trip",
    "Neighborhood art tour",
    "Sunrise yoga",
    "Local brewery tour",
    "Farmers market visit",
    "Sunset sailing",
)

MEETING_POINTS = (
    "Central train station",
    "City hall main entrance",
    "Main square fountain",
    "Tourist information center",
    "Old town clock tower",
    "Central bus stop",
    "Pier by the harbor",
    "National museum steps",
)


def get_user_trips(cur) -> dict[int, list[tuple[int, date, date]]]:
    """Map each user to their trips: (destination_id, start_date, end_date)."""
    cur.execute(
        "SELECT user_id, destination_id, start_date, end_date "
        "FROM Trip ORDER BY user_id, trip_id"
    )
    out: dict[int, list[tuple[int, date, date]]] = {}
    for r in cur:
        out.setdefault(r["user_id"], []).append(
            (r["destination_id"], r["start_date"], r["end_date"])
        )
    return out


def gen_activities(
    user_trips: dict[int, list[tuple[int, date, date]]],
    fake: Faker,
    reference_time: datetime,
) -> Iterator[tuple]:
    for user_id, trips in user_trips.items():
        n_activities = random.choices([0, 1, 2, 3], weights=(50, 30, 15, 5))[0]
        for _ in range(n_activities):
            # an activity takes place in the city and on a day of one of the organizer's trips
            destination_id, trip_start, trip_end = random.choice(trips)
            day = trip_start + timedelta(days=random.randint(0, (trip_end - trip_start).days))
            start_time = datetime.combine(day, datetime.min.time()) + timedelta(
                hours=random.randint(9, 18),
                minutes=random.choice((0, 15, 30, 45)),
            )

            if random.random() < 0.15:
                status = "cancelled"
            else:
                status = "active" if start_time > reference_time else "completed"

            # 70% of activities have a known end_time; the rest are open-ended.
            if random.random() < 0.7:
                end_time = start_time + timedelta(hours=random.randint(1, 4))
            else:
                end_time = None

            # Created before both now() and start_time.
            created_at = min(start_time, reference_time) - timedelta(
                days=random.randint(1, 30),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )

            title = random.choice(ACTIVITY_TITLES)
            description = (
                fake.paragraph(nb_sentences=3)[:1000] if random.random() < 0.8 else None
            )
            meeting_point = (
                random.choice(MEETING_POINTS) if random.random() < 0.6 else None
            )

            if random.random() < 0.4:
                estimated_cost = None
            else:
                low, high = random.choices(
                    [(0, 50), (50, 200), (200, 1000)],
                    weights=(30, 50, 20),
                )[0]
                estimated_cost = round(random.uniform(low, high), 2)

            max_participants = random.randint(
                *random.choices(
                    [(2, 6), (7, 15), (16, 50)],
                    weights=(50, 35, 15),
                )[0]
            )

            yield (
                user_id,
                destination_id,
                title,
                description,
                start_time.isoformat(sep=" "),
                end_time.isoformat(sep=" ") if end_time else None,
                meeting_point,
                estimated_cost,
                max_participants,
                status,
                created_at.isoformat(sep=" "),
            )


def populate_activities(
    seed: int = 1923,
    reference_time: datetime | None = None,
) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = (
        "COPY Activity "
        "(organizer_id, destination_id, title, description, start_time, end_time, "
        "meeting_point, estimated_cost, max_participants, status, created_at) "
        "FROM STDIN"
    )

    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            user_trips = get_user_trips(cur)

            if not user_trips:
                raise RuntimeError(
                    "No trips found — run populate_trips() first so organizers "
                    "have a destination to host activities at."
                )

            logger.info("Loaded trips for %d organizing users", len(user_trips))

            with cur.copy(sql) as copy:
                for row in gen_activities(user_trips, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Activity")
        raise

    return count


def get_dest_users(cur) -> dict[int, list[int]]:
    """Map destination_id -> distinct user_ids who have a trip there."""
    cur.execute("SELECT DISTINCT user_id, destination_id FROM Trip")
    out: dict[int, list[int]] = {}
    for r in cur:
        out.setdefault(r["destination_id"], []).append(r["user_id"])
    return out


def get_activities(cur) -> list[tuple]:
    cur.execute(
        "SELECT activity_id, organizer_id, destination_id, max_participants, "
        "       start_time, created_at, status "
        "FROM Activity ORDER BY activity_id"
    )
    return [
        (
            r["activity_id"],
            r["organizer_id"],
            r["destination_id"],
            r["max_participants"],
            r["start_time"],
            r["created_at"],
            r["status"],
        )
        for r in cur
    ]


def gen_activity_participants(
    activities: list[tuple],
    dest_users: dict[int, list[int]],
    all_user_ids: list[int],
    reference_time: datetime,
) -> Iterator[tuple]:
    for (
        activity_id,
        organizer_id,
        destination_id,
        max_participants,
        start_time,
        created_at,
        activity_status,
    ) in activities:
        # the organizer always takes part, like in the app
        yield (organizer_id, activity_id, created_at.isoformat(sep=" "), "joined")

        capacity = max_participants - 1
        if capacity <= 0:
            continue

        target_count = int(capacity * random.uniform(0.4, 1.0))
        if target_count <= 0:
            continue

        # Preferred pool: users with a trip to the same destination.
        same_dest = [u for u in dest_users.get(destination_id, []) if u != organizer_id]
        if len(same_dest) >= target_count:
            participants = random.sample(same_dest, target_count)
        else:
            participants = list(same_dest)
            remaining = target_count - len(participants)
            excluded = set(same_dest) | {organizer_id}
            pool = [u for u in all_user_ids if u not in excluded]
            participants.extend(random.sample(pool, min(remaining, len(pool))))

        window_start = created_at
        window_end = min(start_time, reference_time)
        delta_seconds = int((window_end - window_start).total_seconds())

        for user_id in participants:
            if delta_seconds > 0:
                joined_at = window_start + timedelta(
                    seconds=random.randint(0, delta_seconds)
                )
            else:
                joined_at = window_start

            if activity_status == "completed":
                status = random.choices(
                    ("joined", "left", "cancelled"), weights=(92, 6, 2)
                )[0]
            elif activity_status == "cancelled":
                status = random.choices(
                    ("cancelled", "joined", "left"), weights=(70, 20, 10)
                )[0]
            else:  # active
                status = random.choices(
                    ("joined", "left", "cancelled"), weights=(80, 15, 5)
                )[0]

            yield (user_id, activity_id, joined_at.isoformat(sep=" "), status)


def populate_activity_participants(
    seed: int = 1923,
    reference_time: datetime | None = None,
) -> int:
    random.seed(seed)
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = (
        "COPY ActivityParticipant (user_id, activity_id, joined_at, status) "
        "FROM STDIN"
    )

    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            activities = get_activities(cur)
            dest_users = get_dest_users(cur)
            cur.execute('SELECT user_id FROM "User" ORDER BY user_id')
            all_user_ids = [r["user_id"] for r in cur]

            if not activities:
                raise RuntimeError(
                    "Activity table is empty — run populate_activities() first."
                )
            if not all_user_ids:
                raise RuntimeError("User table is empty — run populate_users() first.")

            logger.info(
                "Loaded %d activities, %d users, %d destination-user mappings",
                len(activities),
                len(all_user_ids),
                sum(len(v) for v in dest_users.values()),
            )

            with cur.copy(sql) as copy:
                for row in gen_activity_participants(
                    activities, dest_users, all_user_ids, reference_time
                ):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate ActivityParticipant")
        raise

    return count


def gen_user_interests(
    user_ids: list[int],
    interest_ids: list[int],
) -> Iterator[tuple[int, int]]:
    for user_id in user_ids:
        n = random.choices(
            [0, 1, 2, 3, 4, 5, 6],
            weights=[8, 18, 28, 22, 14, 7, 3],
        )[0]
        if n == 0:
            continue
        k = min(n, len(interest_ids))
        for interest_id in random.sample(interest_ids, k):
            yield (user_id, interest_id)


def populate_user_interests(seed: int = 1923) -> int:
    random.seed(seed)

    sql = "COPY UserInterest (user_id, interest_id) FROM STDIN"

    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            cur.execute('SELECT user_id FROM "User" ORDER BY user_id')
            user_ids = [r["user_id"] for r in cur]

            cur.execute("SELECT interest_id FROM Interest ORDER BY interest_id")
            interest_ids = [r["interest_id"] for r in cur]

            if not user_ids:
                raise RuntimeError("User table is empty — run populate_users() first.")
            if not interest_ids:
                raise RuntimeError(
                    "Interest table is empty — run populate_interests() first."
                )

            logger.info(
                "Loaded %d users and %d interests for UserInterest generation",
                len(user_ids),
                len(interest_ids),
            )

            with cur.copy(sql) as copy:
                for row in gen_user_interests(user_ids, interest_ids):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate UserInterest")
        raise

    return count


CHAT_DAYS = 30  # people write in the first weeks after they match


def get_matches_with_owners(cur) -> list[tuple]:
    cur.execute(
        "SELECT m.match_id, m.responded_at, "
        "       t1.user_id AS requester_user_id, "
        "       t2.user_id AS target_user_id "
        "FROM Match m "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "WHERE m.status = 'accepted' "  # the chat opens only after the request is accepted
        "ORDER BY m.match_id"
    )
    return [
        (
            r["match_id"],
            r["responded_at"],
            r["requester_user_id"],
            r["target_user_id"],
        )
        for r in cur
    ]


def gen_messages(
    matches: list[tuple], fake: Faker, reference_time: datetime
) -> Iterator[tuple]:
    for match_id, matched_at, req_uid, tgt_uid in matches:
        if req_uid == tgt_uid:
            continue  # our Match gen forbids this, but be defensive

        n = random.choices(
            [0, 1, 2, 3, 4, 5, 6, 8, 10],
            weights=(3, 10, 12, 15, 15, 12, 10, 8, 15),
        )[0]
        if n == 0:
            continue

        chat_end = min(reference_time, matched_at + timedelta(days=CHAT_DAYS))
        delta_seconds = int((chat_end - matched_at).total_seconds())
        if delta_seconds <= 0:
            continue

        # Sorted offsets to messages arrive in natural order over time.
        offsets = sorted(random.randint(0, delta_seconds) for _ in range(n))

        for offset in offsets:
            sender_id = random.choice([req_uid, tgt_uid])
            sent_at = matched_at + timedelta(seconds=offset)

            age_days = (reference_time - sent_at).total_seconds() / 86400
            if age_days > 7:
                is_read = random.random() < 0.92
            elif age_days > 1:
                is_read = random.random() < 0.70
            else:
                is_read = random.random() < 0.35

            if random.random() < 0.75:
                content = fake.sentence(nb_words=random.randint(5, 15))
            else:
                content = fake.paragraph(nb_sentences=random.randint(1, 2))

            yield (match_id, sender_id, content, sent_at.isoformat(sep=" "), is_read)


def populate_messages(seed: int = 1923, reference_time: datetime | None = None) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = "COPY Message (match_id, sender_id, content, sent_at, is_read) FROM STDIN"
    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            matches = get_matches_with_owners(cur)
            if not matches:
                raise RuntimeError(
                    "No accepted matches — run populate_matches() first."
                )
            logger.info("Loaded %d accepted matches for message generation", len(matches))

            with cur.copy(sql) as copy:
                for row in gen_messages(matches, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Message")
        raise
    return count


def get_finished_match_pairs(cur) -> list[tuple[int, int, datetime]]:
    """Accepted matches where both trips are over, with the day the second one ended."""
    cur.execute(
        "SELECT t1.user_id AS requester_user_id, "
        "       t2.user_id AS target_user_id, "
        "       GREATEST(t1.end_date, t2.end_date)::timestamp AS ended_at "
        "FROM Match m "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "WHERE m.status = 'accepted' "
        "  AND t1.end_date < CURRENT_DATE AND t2.end_date < CURRENT_DATE "
        "ORDER BY m.match_id"
    )
    return [(r["requester_user_id"], r["target_user_id"], r["ended_at"]) for r in cur]


def gen_reviews(
    pairs: list[tuple[int, int, datetime]],
    fake: Faker,
    reference_time: datetime,
) -> Iterator[tuple]:
    seen: set[tuple[int, int]] = set()
    for user_a, user_b, ended_at in pairs:
        if user_a == user_b:
            continue
        for reviewer, reviewed in ((user_a, user_b), (user_b, user_a)):
            if (reviewer, reviewed) in seen:
                continue
            if random.random() > 0.8:  # ~80% review rate per direction
                continue
            seen.add((reviewer, reviewed))

            # written some time after the trips, the day they end is not enough
            window_start = ended_at + timedelta(days=1)
            delta = int((reference_time - window_start).total_seconds())
            created_at = window_start + timedelta(seconds=random.randint(0, max(delta, 0)))

            # People who actually met tend to rate positively.
            rating = random.choices([1, 2, 3, 4, 5], weights=(2, 6, 12, 35, 45))[0]

            comment = (
                fake.sentence(nb_words=random.randint(6, 20))[:1000]
                if random.random() < 0.7
                else None
            )

            yield (reviewer, reviewed, rating, comment, created_at.isoformat(sep=" "))


def populate_reviews(seed: int = 1923, reference_time: datetime | None = None) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = "COPY Review (reviewer_id, reviewed_user_id, rating, comment, created_at) FROM STDIN"
    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            pairs = get_finished_match_pairs(cur)
            if not pairs:
                raise RuntimeError(
                    "No accepted matches — bump the 'accepted' weight in populate_matches() "
                    "or accept that Review will be empty."
                )
            logger.info("Loaded %d finished matches for reviews", len(pairs))

            with cur.copy(sql) as copy:
                for row in gen_reviews(pairs, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Review")
        raise
    return count


def get_reportable_messages(cur) -> list[tuple[int, int, int]]:
    """(message_id, sender_id, reader_id): only the reader of a message can report it."""
    cur.execute(
        "SELECT msg.message_id, msg.sender_id, "
        "       CASE WHEN msg.sender_id = t1.user_id THEN t2.user_id "
        "            ELSE t1.user_id END AS reader_id "
        "FROM Message msg "
        "JOIN Match m ON m.match_id = msg.match_id "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "ORDER BY msg.message_id"
    )
    return [tuple(r.values()) for r in cur]


def get_admin_ids(cur) -> list[int]:
    cur.execute("SELECT user_id FROM \"User\" WHERE role = 'admin' ORDER BY user_id")
    return [r["user_id"] for r in cur]


REPORT_REASONS = (
    "spam",
    "harassment",
    "inappropriate_content",
    "fake_profile",
    "other",
)
REASON_WEIGHTS = (40, 20, 20, 15, 5)


def gen_reports(
    all_user_ids: list[int],
    admin_ids: list[int],
    messages: list[tuple[int, int, int]],
    fake: Faker,
    reference_time: datetime,
    count: int,
) -> Iterator[tuple]:
    if len(all_user_ids) < 2:
        return

    # a few travelers get several reports, so the urgent list (Q-05) has something to show
    troublemakers = random.sample(all_user_ids, min(20, len(all_user_ids)))
    seen: set[tuple[int, int]] = set()

    while len(seen) < count:
        reported_message_id = None
        if messages and random.random() < 0.4:
            reported_message_id, reported_user_id, reporter_id = random.choice(messages)
        else:
            reporter_id, reported_user_id = random.sample(all_user_ids, 2)
            if random.random() < 0.5:
                reported_user_id = random.choice(troublemakers)

        # one report per person, nobody reports themselves
        if reporter_id == reported_user_id or (reporter_id, reported_user_id) in seen:
            continue
        seen.add((reporter_id, reported_user_id))

        reason = random.choices(REPORT_REASONS, weights=REASON_WEIGHTS)[0]
        status = random.choices(
            ("open", "resolved", "dismissed"), weights=(60, 25, 15)
        )[0]

        if status == "open":
            handled_by = None
            admin_notes = None
        else:
            handled_by = random.choice(admin_ids) if admin_ids else None
            admin_notes = (
                fake.sentence(nb_words=12)[:1000] if random.random() < 0.7 else None
            )

        description = (
            fake.sentence(nb_words=15)[:1000] if random.random() < 0.6 else None
        )

        created_at = reference_time - timedelta(
            days=random.randint(0, 180),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )

        yield (
            reporter_id,
            reported_user_id,
            reported_message_id,
            reason,
            description,
            status,
            admin_notes,
            handled_by,
            created_at.isoformat(sep=" "),
        )


def populate_reports(
    seed: int = 1923,
    reference_time: datetime | None = None,
    count: int = 300,
) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = (
        "COPY Report (reporter_id, reported_user_id, reported_message_id, "
        "             reason, description, status, admin_notes, handled_by, created_at) "
        "FROM STDIN"
    )
    inserted = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            cur.execute('SELECT user_id FROM "User" ORDER BY user_id')
            all_user_ids = [r["user_id"] for r in cur]
            admin_ids = get_admin_ids(cur)
            messages = get_reportable_messages(cur)

            if len(all_user_ids) < 2:
                raise RuntimeError("User table needs at least 2 rows.")
            if not admin_ids:
                raise RuntimeError(
                    "No admins exist — populate_users() should have produced some; "
                    "check the role weights in gen_users()."
                )

            logger.info(
                "Loaded %d users (%d admins), %d messages",
                len(all_user_ids),
                len(admin_ids),
                len(messages),
            )

            with cur.copy(sql) as copy:
                for row in gen_reports(
                    all_user_ids,
                    admin_ids,
                    messages,
                    fake,
                    reference_time,
                    count,
                ):
                    copy.write_row(row)
                    inserted += 1
    except psycopg.Error:
        logger.exception("Failed to populate Report")
        raise
    return inserted


def get_trip_group_chats(cur) -> dict[int, tuple[set[int], datetime]]:
    """Map trip_id -> (member_user_ids, time the last member joined) for accepted matches."""
    cur.execute("""SELECT m.requester_trip_id, m.target_trip_id, 
                t1.user_id AS requester_user_id, 
                t2.user_id AS target_user_id, 
                COALESCE(m.responded_at, m.created_at) AS matched_at 
         FROM Match m 
         JOIN Trip t1 ON t1.trip_id = m.requester_trip_id 
         JOIN Trip t2 ON t2.trip_id = m.target_trip_id 
         WHERE m.status = 'accepted' 
         ORDER BY m.match_id
        """)
    groups: dict[int, tuple[set[int], datetime]] = {}
    for r in cur:
        for trip_id in (r["requester_trip_id"], r["target_trip_id"]):
            members, complete_at = groups.get(trip_id, (set(), r["matched_at"]))
            members.add(r["requester_user_id"])
            members.add(r["target_user_id"])
            complete_at = max(complete_at, r["matched_at"])
            groups[trip_id] = (members, complete_at)
    return groups


def gen_trip_messages(
    groups: dict[int, tuple[set[int], datetime]],
    fake: Faker,
    reference_time: datetime,
) -> Iterator[tuple]:
    for trip_id, (member_set, complete_at) in groups.items():
        members = sorted(member_set)
        if len(members) < 3:  # with 2 people there is only the private chat
            continue

        n = random.choices(
            [0, 1, 2, 3, 5, 8, 12],
            weights=(10, 15, 20, 20, 15, 12, 8),
        )[0]
        if n == 0:
            continue

        window_start = complete_at
        chat_end = min(reference_time, window_start + timedelta(days=CHAT_DAYS))
        delta_seconds = int((chat_end - window_start).total_seconds())
        if delta_seconds <= 0:
            continue

        offsets = sorted(random.randint(0, delta_seconds) for _ in range(n))
        for offset in offsets:
            sender_id = random.choice(members)
            sent_at = window_start + timedelta(seconds=offset)
            if random.random() < 0.75:
                content = fake.sentence(nb_words=random.randint(5, 15))
            else:
                content = fake.paragraph(nb_sentences=random.randint(1, 2))
            yield (trip_id, sender_id, content, sent_at.isoformat(sep=" "))


def populate_trip_messages(
    seed: int = 1923,
    reference_time: datetime | None = None,
) -> int:
    random.seed(seed)
    Faker.seed(seed)
    fake = Faker()
    reference_time = (reference_time or datetime.now()).replace(microsecond=0)

    sql = "COPY TripMessage (trip_id, sender_id, content, sent_at) FROM STDIN"
    count = 0
    try:
        with get_db_connection() as conn, conn.cursor() as cur:
            groups = get_trip_group_chats(cur)
            if not groups:
                raise RuntimeError(
                    "No trips with accepted matches — cannot populate TripMessage."
                )
            logger.info(
                "Loaded %d trip group chats for TripMessage generation", len(groups)
            )

            with cur.copy(sql) as copy:
                for row in gen_trip_messages(groups, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate TripMessage")
        raise
    return count


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    seed = int(os.getenv("SEED", "1923"))

    print(f"Country: {populate_countries()}")
    print(f"Destination: {populate_destinations()}")
    print(
        f"User: {populate_users(count=int(os.getenv('NUM_USERS', '10000')), seed=seed)}"
    )
    print(f"Trip: {populate_trips(seed=seed, popularity_exponent=1.5)}")
    print(f"UserInterest: {populate_user_interests(seed=seed)}")
    print(f"Match: {populate_matches(seed=seed)}")
    print(f"Activity: {populate_activities(seed=seed)}")
    print(f"ActivityParticipant: {populate_activity_participants(seed=seed)}")
    print(f"Message: {populate_messages(seed=seed)}")
    print(f"Review: {populate_reviews(seed=seed)}")
    print(f"Report: {populate_reports(seed=seed)}")
    print(f"TripMessage: {populate_trip_messages(seed=seed)}")
