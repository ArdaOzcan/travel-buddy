from __future__ import annotations

import logging
import os
import random
from collections.abc import Iterator

import psycopg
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


def gen_users(fake: Faker, count: int) -> Iterator[tuple]:
    roles = ("user", "user", "user", "user", "admin")
    statuses = ("active", "active", "active", "passive", "suspended")
    genders = ("female", "male", "other", "prefer_not_to_say")
    travel_styles = ("budget", "backpacking", "comfort", "luxury", "adventure")
    languages = ("English", "Turkish", "Polish", "German", "Spanish", "French", "Italian")

    for i in range(count):
        email = f"{fake.user_name().lower()}.{i}@{fake.free_email_domain().lower()}"[:255]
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


def populate_users(count: int = 10_000, seed: int = 42) -> int:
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    n_users = int(os.getenv("NUM_USERS", "10000"))
    n_seed = int(os.getenv("SEED", "1923"))
    total = populate_users(count=n_users, seed=n_seed)
    print(f'Inserted {total} rows into "User".')
