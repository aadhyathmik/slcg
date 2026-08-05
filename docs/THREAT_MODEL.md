# Threat Model

**Scope.** SLCG exposes read-only PostgreSQL schema introspection to an AI agent
over MCP. This document states what it defends, what it does not, and why the
central control is placed where it is.

## The core question

> If this tool is fully compromised — the agent is adversarial, the prompt is
> poisoned, the client is malicious — what is the worst that happens, and what
> stops it?

**Worst case:** the attacker can read schema metadata and (if a sampling tool is
added later) read data the `slcg_readonly` role can `SELECT`. **What stops
escalation:** the role holds no `INSERT`/`UPDATE`/`DELETE`/DDL/`EXECUTE`
privilege and cannot create objects, alter roles, or run server programs. Writes
and code execution are impossible by *grant*, not by *inspection*.

## Trust boundaries

```
untrusted: the LLM, its prompt, any content the agent reads, the MCP client
    |  (all of this can attempt arbitrary SQL)
    v
[ slcg_readonly role ]  <-- the trust boundary. Enforced by PostgreSQL.
    |
trusted-ish: the database, constrained to read-only for this role
```

The design assumption is that **everything above the role is untrusted**. The
role is the boundary. This is why enforcement lives at the database, not in
application code that could be bypassed by the very injection it's meant to stop.

## Control philosophy: privilege, not pattern-matching

Filtering the agent's SQL string ("block anything matching `/drop|delete/i`") is
rejected outright. It is the SQL-injection arms race with an LLM as the untrusted
input, and it fails to the first payload that arrives via data the agent reads
(indirect prompt injection). SLCG's control is a role that *cannot* write. Two
layers, in order of importance:

1. **Load-bearing:** least-privilege role — `SELECT`/`CONNECT`/`USAGE` only,
   `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
2. **Defense in depth:** `default_transaction_read_only = on` at the role and
   session level, and a `statement_timeout`. If layer 2 were removed, layer 1
   still holds; that is the test in `test_disabling_readonly_still_cannot_write`.

## Mapping to OWASP LLM / MCP risks

| Risk | How it applies here | Mitigation |
| --- | --- | --- |
| **Prompt injection (direct & indirect)** | A payload in a data row or prompt tries to make the agent emit a destructive query | Role has no write privilege; the query cannot land regardless of how it was produced. `test_injected_row_payload_cannot_trigger_write` |
| **Excessive agency** | Agent given more power than the task needs | No `run_sql` tool at all; only three read-only introspection tools |
| **Improper output / insecure tool design** | A "read-only" tool that isn't | Read-only proven at the privilege layer, with an adversarial suite |
| **Sensitive information disclosure** | Reading data beyond intent | Scoped to `SELECT`; deploy against a role granted only the needed tables. (Column/row redaction is out of scope for this version — see Limitations.) |
| **Supply-chain / lookalike tools** | A swapped-in malicious server | Out of scope: SLCG does not defend the client's server registry |
| **Command execution / exfiltration** | `COPY ... TO PROGRAM` runs an OS command | Denied: role lacks `pg_execute_server_program`. `test_copy_to_program_exfil_is_denied` |
| **Privilege escalation** | Role grants itself more power | Denied: `NOCREATEROLE`, cannot `ALTER ROLE ... SUPERUSER`. `test_alter_role_self_escalation_is_denied` |

## Limitations (stated honestly — this is not a complete DLP product)

- **Data-level redaction is out of scope** in this version. If a column holds
  PII and the role can `SELECT` it, the agent can read it. Restrict the grant, or
  add a redaction layer, if that matters for your data. This is deliberately not
  claimed.
- **It does not secure the MCP client** — a malicious or swapped server, or a
  compromised client, is outside the boundary.
- **It is Postgres-only.** The enforcement approach generalizes to any RDBMS with
  real role privileges, but that is not implemented here.
- **Availability:** `statement_timeout` bounds expensive scans, but a read-only
  role can still issue heavy `SELECT`s. Rate limiting is not included.

## Why this framing

In regulated systems, a policy statement ("agents must not write to production")
is not a control — a control is a mechanism that makes the prohibited action
*impossible*, and that is auditable. A least-privilege database role is exactly
that: separation of duties and least privilege, enforced and provable, rather
than intended and hoped for.
