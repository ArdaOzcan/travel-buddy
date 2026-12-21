-- Constraint tests: Country and Message   Owner: Sungur Kayra İşler
-- Run inside psql:  \i /docker-entrypoint-initdb.d/queries/sungur_constraint_tests.sql
-- Every statement below is wrong on purpose. Each one must fail with an ERROR.

\echo '--- 1) Lower-case ISO code -> CHECK chk_country_iso2'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('Italy', 'it', 'ITA');

\echo '--- 2) Same ISO2 code twice -> UNIQUE uq_country_iso2'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('Turkey Copy', 'TR', 'TRX');

\echo '--- 3) Two-letter ISO3 code -> CHECK chk_country_iso3'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ('Spain', 'ES', 'ES');

\echo '--- 4) Same country name twice -> UNIQUE uq_country_name'
INSERT INTO Country (name, iso2_code, iso3_code)
VALUES ((SELECT name FROM Country WHERE iso2_code = 'TR'), 'TX', 'TXX');

\echo '--- 5) Delete a country that still has destinations -> FK RESTRICT'
DELETE FROM Country WHERE iso2_code = 'TR';

\echo '--- 6) Blank message text -> CHECK chk_message_content_not_empty'
INSERT INTO Message (match_id, sender_id, content)
VALUES (1, 1, '   ');

\echo '--- 7) Message for a match that does not exist -> FK fk_message_match'
INSERT INTO Message (match_id, sender_id, content)
VALUES (999999, 1, 'Hello');

\echo '--- 8) Message without text -> NOT NULL'
INSERT INTO Message (match_id, sender_id)
VALUES (1, 1);
