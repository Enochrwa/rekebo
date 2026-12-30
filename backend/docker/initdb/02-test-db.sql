-- A second database so tests can run inside the compose stack (local development only).
CREATE DATABASE rekebo_test OWNER rekebo_migrator;
\connect rekebo_test
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
