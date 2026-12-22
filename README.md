# Travel Buddy

Travel Buddy matches travelers who are going to the same city on overlapping dates, so they can
meet, chat and plan activities together.

We match trips, not people: a match always connects two trips to the same city whose dates overlap.

Course project for ITU Computer Engineering BBF 302E Database Systems, by team Özkardeşler SQL.

## What you can do

- Add trips with dates, travel style, budget and privacy
- See who else is in the same city on the same days, sorted by shared interests
- Send, accept, decline or cancel match requests
- Chat one to one after a match, or in a group chat when 3 or more travelers are matched on a trip
- Create activities and approve who joins
- Review a traveler after both trips have ended
- Report users or messages; admins review the reports and manage the data

## Built with

- Python 3.12 and Flask 3
- PostgreSQL 16, raw SQL with psycopg 3 (no ORM)
- Jinja templates, HTML, CSS and a little JavaScript
- Leaflet and MapLibre for the maps
- Docker Compose

## Setup
You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Git.

1. Clone the project:

   ```
   git clone https://github.com/ArdaOzcan/travel-buddy.git
   cd travel-buddy
   ```

2. Copy the example settings. On Windows:

   ```
   copy .env.example .env
   ```

   On macOS or Linux:

   ```
   cp .env.example .env
   ```

   Then open `.env` and change `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (it signs the session cookie).
   Do not commit this file.

3. Start everything. The tables are created on the first start:

   ```
   docker compose up -d --build
   ```

4. Fill the database with sample data. Run this once, on an empty database:

   ```
   docker compose exec web python scripts/populate.py
   ```

5. Open the app:

   | What | Address |
   | --- | --- |
   | Travel Buddy | http://localhost:5000 |
   | Adminer (database viewer) | http://localhost:5050 |

   In Adminer choose PostgreSQL, server `db`, and use the user, password and database name from `.env`.

### Accounts

The sample users have fake passwords, so nobody can log in with them. Sign up at
http://localhost:5000/register to get your own account.

To make an account an admin, run this in Adminer (SQL command) with your own e-mail:

```sql
UPDATE "User" SET role = 'admin' WHERE email = 'you@example.com';
```
Log out and log in again to see the Admin link in the menu.

### Start over

This deletes all data and creates the tables again:

```
docker compose down -v
docker compose up -d --build
docker compose exec web python scripts/populate.py
```

## Project structure

```
app/                Flask application, one file (blueprint) per topic
  templates/        Jinja pages
  static/           CSS, fonts, map code and map libraries
sql/                CREATE TABLE files and indexes, run in order on the first start
  queries/          complex queries, CRUD examples and constraint tests
scripts/populate.py fills the tables with sample data
data/               city list used by populate.py
compose.yaml        database, web app and Adminer
```

## Database
13 tables: Country, Destination, Interest, User, UserInterest, Trip, Match, Message, Activity,
ActivityParticipant, Review, Report, TripMessage.

### Complex queries

| Query | What it finds | Where to see it | Code |
| --- | --- | --- | --- |
| Q-01 | Travelers whose trips overlap with yours | `/buddies` | `app/buddies.py` |
| Q-02 | Public trips to one city, the best fit for you first | `/destination/<id>` | `app/destination.py` |
| Q-03 | Best rated travelers with at least 3 reviews | `/top-travelers` | `app/profile.py` |
| Q-04 | Most popular cities for upcoming trips | `/recommendations` | `app/recommendations.py` |
| Q-05 | Users with the most serious open reports | `/admin/reports` | `app/admin.py` |

### Constraint tests

This file tries to break the rules of the tables one by one. The errors it prints are expected, and
it rolls everything back at the end:

```
docker compose exec db psql -U postgres -d travel_buddy -f /docker-entrypoint-initdb.d/queries/constraint_verification.sql
```

If you changed `POSTGRES_USER` or `POSTGRES_DB` in `.env`, use those names here.

## Team

| Member | GitHub | Tables |
| --- | --- | --- |
| Mert Yaşar (leader) | [merttyasar](https://github.com/merttyasar) | User, ActivityParticipant, Review, TripMessage |
| Arda Özcan | [ArdaOzcan](https://github.com/ArdaOzcan) | Destination, Match |
| Sungur Kayra İşler | [itu-itis24-islers24](https://github.com/itu-itis24-islers24) | Country, Message, Activity |
| Ahmet İlkay Topçu | [moriatrys](https://github.com/moriatrys) | Interest, UserInterest |
| Özgür Özcan | [itu-itis24-ozcanoz23](https://github.com/itu-itis24-ozcanoz23) | Trip, Report |

## Data and map sources

- Cities: [World Cities Database](https://www.kaggle.com/datasets/juanmah/world-cities) by SimpleMaps
- Users, trips and messages are made up with Faker
- Maps: [OpenFreeMap](https://openfreemap.org), data from OpenStreetMap contributors
- Licenses of the map libraries are in `app/static/vendor`
