-- Dev/CI provisioning (runs once on first container start). Production: same via Ansible.
CREATE ROLE rekebo_migrator LOGIN PASSWORD 'rekebo_dev_only' CREATEROLE;
CREATE ROLE rekebo_app LOGIN PASSWORD 'rekebo_dev_only' NOBYPASSRLS;
CREATE ROLE rekebo_admin LOGIN PASSWORD 'rekebo_dev_only' BYPASSRLS;
ALTER DATABASE rekebo OWNER TO rekebo_migrator;
\connect rekebo
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
