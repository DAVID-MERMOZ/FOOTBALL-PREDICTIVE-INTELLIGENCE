# FPI security and development notes

## Repository visibility
This repository is intentionally public. Do not commit credentials, private customer data, API responses containing secrets, or local environment files.

## Access model
- Tables in the initial schema have Row Level Security enabled.
- `anon` and `authenticated` have no table privileges until a deliberate client-access policy is reviewed and added.
- The trusted backend may use the Supabase `service_role` credential. This credential bypasses RLS: it must remain server-side and must never be included in Streamlit client code, a browser bundle, a public Actions log, or committed files.
- The migration is intended for a dedicated FPI Supabase project only. Do not apply it to BPI or another database.

## Learning gate
The database trigger rejects enabling learning unless:
1. at least 100 rows in `match_results` are marked verified;
2. an evaluation is explicitly referenced;
3. that evaluation passed and reports a sample size of at least 100.

This database check is a guardrail, not a complete validation pipeline. Verified results must represent unique, completed matches and be checked for quality before evaluation approval. No automatic model training is wired into this scaffold.

## Before deployment
1. Create a separate Supabase project for FPI.
2. Review the migrations and run them against a disposable/local database first.
3. Enable and test RLS policies for any client-facing access; keep tables private by default.
4. Run Supabase Security Advisor and database tests.
5. Store all keys in deployment secrets/environment variables.
