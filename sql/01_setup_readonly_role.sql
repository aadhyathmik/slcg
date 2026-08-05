-- ============================================================================
-- SLCG read-only role  --  the entire security thesis lives in this file.
-- ============================================================================
--
-- The guarantee "the AI can look but never touch" is NOT enforced by the
-- application inspecting SQL strings. It is enforced HERE, by PostgreSQL, at
-- the privilege layer. The MCP server connects as this role and is therefore
-- *incapable* of mutating data or schema, regardless of what SQL reaches the
-- database -- including SQL smuggled in via prompt injection.
--
-- This is the difference between a read-only mode you *claim* and one you can
-- *prove*. See docs/THREAT_MODEL.md.
--
-- Usage:
--   psql -v db=mydb -v role_pw="'a-strong-password'" -f 01_setup_readonly_role.sql
-- ============================================================================

-- 1. The role itself: a login role with no dangerous attributes.
--    NOSUPERUSER  -> cannot bypass all permission checks
--    NOCREATEDB   -> cannot create databases
--    NOCREATEROLE -> cannot create/alter other roles (no self-escalation)
--    NOREPLICATION / NOBYPASSRLS -> no replication stream, no RLS bypass
DO $$
BEGIN
   IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'slcg_readonly') THEN
      CREATE ROLE slcg_readonly
         LOGIN
         NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
   END IF;
END
$$;

-- 2. Pin the role to read-only transactions by default. Even a forgotten
--    explicit transaction starts read-only for this role.
ALTER ROLE slcg_readonly SET default_transaction_read_only = on;
-- Keep runaway/expensive scans bounded (defense in depth, not core to the thesis).
ALTER ROLE slcg_readonly SET statement_timeout = '10s';

-- 3. Grant ONLY the ability to connect and to read.
GRANT CONNECT ON DATABASE :db TO slcg_readonly;
GRANT USAGE  ON SCHEMA public TO slcg_readonly;
GRANT SELECT ON ALL TABLES    IN SCHEMA public TO slcg_readonly;

-- 4. Ensure future tables are readable too, but nothing more.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO slcg_readonly;

-- 5. Explicitly deny everything dangerous. Most of these are not granted by
--    default, but stating them makes the security posture auditable and
--    survives a careless future GRANT.
REVOKE CREATE ON SCHEMA public FROM slcg_readonly;      -- no new objects
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM slcg_readonly;  -- reset...
GRANT  SELECT ON ALL TABLES IN SCHEMA public TO   slcg_readonly;  -- ...then read only
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM slcg_readonly;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM slcg_readonly;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM slcg_readonly;

-- Note deliberately NOT relied upon: string-filtering the agent's SQL.
-- If the only thing standing between an agent and a DROP is a regex, you have
-- rebuilt SQL injection with an LLM as the untrusted input. Don't.
