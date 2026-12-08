from __future__ import annotations

import csv
import logging
import os
import random
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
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


def gen_destinations(country_ids: dict[str, int]) -> Iterator[tuple]:
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"World cities CSV not found: {CSV_PATH}")

    rows: list[tuple[int, str, str | None, Decimal, Decimal, int]] = []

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

    seen: set[tuple[int, str]] = set()
    for country_id, name, region, lat, lng, _population in rows:
        key = (country_id, name)
        if key in seen:
            continue
        seen.add(key)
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
            random.choice(roles),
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


def gen_trips(
    user_ids: list[int],
    destination_ids: list[int],
    reference_date: date | None = None,
) -> Iterator[tuple]:
    styles = ("budget", "backpacking", "comfort", "adventure", "luxury")
    style_weights = (35, 25, 25, 10, 5)

    # Rough per-style budget bands; index matches `styles`.
    budget_bands = {
        "budget": (200, 800),
        "backpacking": (150, 600),
        "comfort": (800, 2_500),
        "adventure": (500, 1_500),
        "luxury": (3_000, 15_000),
    }

    today = reference_date or date.today()

    for user_id in user_ids:
        n_trips = random.choices([0, 1, 2, 3, 4], weights=[35, 40, 15, 7, 3])[0]
        for _ in range(n_trips):
            destination_id = random.choice(destination_ids)
            start_date = today + timedelta(days=random.randint(-730, 730))
            end_date = start_date + timedelta(days=random.randint(0, 30))

            style = random.choices(styles, weights=style_weights)[0]

            if random.random() < 0.30:
                budget = None
            else:
                low, high = budget_bands[style]
                budget = round(random.uniform(low, high), 2)

            visibility = random.choices(("public", "private"), weights=(75, 25))[0]

            yield (
                user_id,
                destination_id,
                start_date.isoformat(),
                end_date.isoformat(),
                budget,
                style,
                visibility,
            )


def populate_trips(
    seed: int = 1923,
    reference_date: date | None = None,
) -> int:
    random.seed(seed)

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
                "SELECT destination_id FROM Destination ORDER BY destination_id"
            )
            destination_ids = [r["destination_id"] for r in cur]

            if not user_ids:
                raise RuntimeError("User table is empty — run populate_users() first.")
            if not destination_ids:
                raise RuntimeError(
                    "Destination table is empty — run populate_destinations() first."
                )

            logger.info(
                "Loaded %d users and %d destinations for trip generation",
                len(user_ids),
                len(destination_ids),
            )

            with cur.copy(sql) as copy:
                for row in gen_trips(user_ids, destination_ids, reference_date):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception('Failed to populate "Trip"')
        raise

    return count


def gen_matches(
    public_trips: list[tuple[int, int]],
    reference_time: datetime,
) -> Iterator[tuple]:
    if len(public_trips) < 2:
        return

    seen_pairs: set[tuple[int, int]] = set()

    for trip_id, user_id in public_trips:
        # Most trips get zero requests; a few popular ones get several.
        n_requests = random.choices([0, 1, 2, 3], weights=[60, 30, 8, 2])[0]
        made = 0
        attempts = 0
        while made < n_requests and attempts < n_requests * 20:
            attempts += 1
            target_trip_id, target_user_id = random.choice(public_trips)
            if target_trip_id == trip_id:
                continue
            if target_user_id == user_id:
                continue
            pair = tuple(sorted((trip_id, target_trip_id)))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            made += 1

            status = random.choices(
                ("pending", "accepted", "rejected"),
                weights=(60, 25, 15),
            )[0]

            if status == "pending":
                # Pending matches tend to be recent.
                created_at = reference_time - timedelta(
                    days=random.randint(0, 30),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
                responded_at = None
            else:
                # Enough lead time that created_at + window <= reference_time.
                created_at = reference_time - timedelta(
                    days=random.randint(7, 365),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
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
                "SELECT trip_id, user_id FROM Trip "
                "WHERE visibility = 'public' ORDER BY trip_id"
            )
            public_trips = [(r["trip_id"], r["user_id"]) for r in cur]

            if len(public_trips) < 2:
                raise RuntimeError(
                    "Not enough public trips to form matches — run populate_trips() first."
                )
            if len({u for _, u in public_trips}) < 2:
                raise RuntimeError(
                    "All public trips belong to the same user — cannot form matches."
                )

            logger.info(
                "Loaded %d public trips (%d users) for match generation",
                len(public_trips),
                len({u for _, u in public_trips}),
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


def get_user_destinations(cur) -> dict[int, list[int]]:
    """Map each user with at least one trip to the destinations they've visited."""
    cur.execute("SELECT user_id, destination_id FROM Trip ORDER BY user_id, trip_id")
    out: dict[int, list[int]] = {}
    for r in cur:
        out.setdefault(r["user_id"], []).append(r["destination_id"])
    return out


def gen_activities(
    user_destinations: dict[int, list[int]],
    fake: Faker,
    reference_time: datetime,
) -> Iterator[tuple]:
    statuses = ("active", "completed", "cancelled")
    status_weights = (60, 25, 15)

    for user_id, destinations in user_destinations.items():
        n_activities = random.choices([0, 1, 2, 3], weights=(50, 30, 15, 5))[0]
        for _ in range(n_activities):
            destination_id = random.choice(destinations)

            status = random.choices(statuses, weights=status_weights)[0]
            if status == "active":
                start_time = reference_time + timedelta(
                    days=random.randint(0, 60),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
            elif status == "completed":
                start_time = reference_time - timedelta(
                    days=random.randint(1, 365),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
            else:  # cancelled
                start_time = reference_time + timedelta(
                    days=random.randint(-30, 30),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )

            # 70% of activities have a known end_time; the rest are open-ended.
            if random.random() < 0.7:
                end_time = start_time + timedelta(
                    hours=random.randint(1, 8),
                    minutes=random.randint(0, 59),
                )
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
            user_destinations = get_user_destinations(cur)

            if not user_destinations:
                raise RuntimeError(
                    "No trips found — run populate_trips() first so organizers "
                    "have a destination to host activities at."
                )

            logger.info("Loaded trips for %d organizing users", len(user_destinations))

            with cur.copy(sql) as copy:
                for row in gen_activities(user_destinations, fake, reference_time):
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


def get_matches_with_owners(cur) -> list[tuple]:
    cur.execute(
        "SELECT m.match_id, m.status, m.created_at, "
        "       t1.user_id AS requester_user_id, "
        "       t2.user_id AS target_user_id "
        "FROM Match m "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "ORDER BY m.match_id"
    )
    return [
        (
            r["match_id"],
            r["status"],
            r["created_at"],
            r["requester_user_id"],
            r["target_user_id"],
        )
        for r in cur
    ]


def gen_messages(
    matches: list[tuple], fake: Faker, reference_time: datetime
) -> Iterator[tuple]:
    for match_id, match_status, match_created_at, req_uid, tgt_uid in matches:
        if req_uid == tgt_uid:
            continue  # our Match gen forbids this, but be defensive

        if match_status == "accepted":
            n = random.choices(
                [0, 1, 2, 3, 4, 5, 6, 8, 10],
                weights=(3, 10, 12, 15, 15, 12, 10, 8, 15),
            )[0]
        elif match_status == "pending":
            n = random.choices([0, 1, 2, 3, 4], weights=(10, 35, 30, 15, 10))[0]
        else:  # rejected
            n = random.choices([0, 1, 2, 3], weights=(20, 40, 25, 15))[0]

        if n == 0:
            continue

        delta_seconds = int((reference_time - match_created_at).total_seconds())
        if delta_seconds <= 0:
            continue

        # Sorted offsets → messages arrive in natural order over time.
        offsets = sorted(random.randint(0, delta_seconds) for _ in range(n))

        for offset in offsets:
            sender_id = random.choice([req_uid, tgt_uid])
            sent_at = match_created_at + timedelta(seconds=offset)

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
                    "Match table is empty — run populate_matches() first."
                )
            logger.info("Loaded %d matches for message generation", len(matches))

            with cur.copy(sql) as copy:
                for row in gen_messages(matches, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Message")
        raise
    return count


def get_accepted_match_pairs(cur) -> list[tuple[int, int, datetime]]:
    cur.execute(
        "SELECT t1.user_id AS requester_user_id, "
        "       t2.user_id AS target_user_id, "
        "       COALESCE(m.responded_at, m.created_at) AS matched_at "
        "FROM Match m "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "WHERE m.status = 'accepted' "
        "ORDER BY m.match_id"
    )
    return [(r["requester_user_id"], r["target_user_id"], r["matched_at"]) for r in cur]


def gen_reviews(
    pairs: list[tuple[int, int, datetime]],
    fake: Faker,
    reference_time: datetime,
) -> Iterator[tuple]:
    seen: set[tuple[int, int]] = set()
    for user_a, user_b, matched_at in pairs:
        if user_a == user_b:
            continue
        for reviewer, reviewed in ((user_a, user_b), (user_b, user_a)):
            if (reviewer, reviewed) in seen:
                continue
            if random.random() > 0.6:  # ~60% review rate per direction
                continue
            seen.add((reviewer, reviewed))

            window_start = min(matched_at, reference_time)
            delta = int((reference_time - window_start).total_seconds())
            created_at = (
                window_start + timedelta(seconds=random.randint(0, delta))
                if delta > 0
                else window_start
            )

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
            pairs = get_accepted_match_pairs(cur)
            if not pairs:
                raise RuntimeError(
                    "No accepted matches — bump the 'accepted' weight in populate_matches() "
                    "or accept that Review will be empty."
                )
            logger.info("Loaded %d accepted-match pairs for reviews", len(pairs))

            with cur.copy(sql) as copy:
                for row in gen_reviews(pairs, fake, reference_time):
                    copy.write_row(row)
                    count += 1
    except psycopg.Error:
        logger.exception("Failed to populate Review")
        raise
    return count


def get_messages_by_pair(cur) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """(user_a, user_b) sorted → [(message_id, sender_id), ...]."""
    cur.execute(
        "SELECT msg.message_id, msg.sender_id, "
        "       t1.user_id AS user_a, t2.user_id AS user_b "
        "FROM Message msg "
        "JOIN Match m ON m.match_id = msg.match_id "
        "JOIN Trip t1 ON t1.trip_id = m.requester_trip_id "
        "JOIN Trip t2 ON t2.trip_id = m.target_trip_id "
        "ORDER BY msg.message_id"
    )
    out: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for r in cur:
        key = tuple(sorted((r["user_a"], r["user_b"])))
        out.setdefault(key, []).append((r["message_id"], r["sender_id"]))
    return out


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
    messages_by_pair: dict[tuple[int, int], list[tuple[int, int]]],
    fake: Faker,
    reference_time: datetime,
    count: int,
) -> Iterator[tuple]:
    if len(all_user_ids) < 2:
        return

    for _ in range(count):
        reporter_id, reported_user_id = random.sample(all_user_ids, 2)

        # Try to attach a message sent by reported_user in a match both are in.
        reported_message_id = None
        if random.random() < 0.5:
            key = tuple(sorted((reporter_id, reported_user_id)))
            candidates = [
                mid
                for mid, sid in messages_by_pair.get(key, [])
                if sid == reported_user_id
            ]
            if candidates:
                reported_message_id = random.choice(candidates)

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
            messages_by_pair = get_messages_by_pair(cur)

            if len(all_user_ids) < 2:
                raise RuntimeError("User table needs at least 2 rows.")
            if not admin_ids:
                raise RuntimeError(
                    "No admins exist — populate_users() should have produced some; "
                    "check the role weights in gen_users()."
                )

            logger.info(
                "Loaded %d users (%d admins), %d pair-bucketed messages",
                len(all_user_ids),
                len(admin_ids),
                len(messages_by_pair),
            )

            with cur.copy(sql) as copy:
                for row in gen_reports(
                    all_user_ids,
                    admin_ids,
                    messages_by_pair,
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
    print(f"Trip: {populate_trips(seed=seed)}")
    print(f"UserInterest: {populate_user_interests(seed=seed)}")
    print(f"Match: {populate_matches(seed=seed)}")
    print(f"Activity: {populate_activities(seed=seed)}")
    print(f"ActivityParticipant: {populate_activity_participants(seed=seed)}")
    print(f"Message: {populate_messages(seed=seed)}")
    print(f"Review: {populate_reviews(seed=seed)}")
    print(f"Report: {populate_reports(seed=seed)}")
