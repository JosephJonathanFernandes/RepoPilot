# Held-Out Failure Analysis (`v0.3.0-rc1`)

**Code under test:** `v0.3.0-rc1` (`d7e920d`)  
**Dataset:** 23 held-out repositories (`research/heldout/corpus.json`, `research/heldout/ground_truth.json`)  
**Mode:** Deterministic only (`--no-llm`)

## 1. Ground-Truth Verification (`colinhacks/zod`, `gorilla/mux`, and Convention Alignment)

- **`colinhacks/zod` (`43ef1883`):** Verified `package.json` (`"workspaces": ["packages/*"]`, `"test": "nub exec --node vitest run"`). Matches `Monorepo`, `entry_point: null`, `run_command: null`, `framework: null`.
- **`gorilla/mux` (`db9d1d00`):** Verified root directory (`mux.go`, `go.mod`, `Makefile`). Matches `Library`, `entry_point: mux.go`, `run_command: null`, `framework: null`.
- **Entry-point convention alignment (`72dcf6d`):** In the 22-repo dev set, Cargo workspace `tokio-rs/tokio` has `entry_point: "tokio/src/lib.rs"`. In `research/heldout/ground_truth.json`, Cargo workspaces `serde-rs/serde` and `actix/actix-web` were initially marked `null` and were aligned to `"serde/src/lib.rs"` and `"actix-web/src/lib.rs"` (commit `72dcf6d`), then both `v0.2.0` and `v0.3.0-rc1` were re-graded identically.

## 2. All 5 Non-Null Run-Command Repositories

| Repo | Predicted | Ground Truth | Cause | Notes |
| --- | --- | --- | --- | --- |
| `pytest-dev/pytest` | `py.test` | `pytest` | `ambiguous truth` | `pyproject.toml` `[project.scripts]` declares both `py.test` and `pytest`; `py.test` appeared first. |
| `BurntSushi/ripgrep` | `cargo run --bin core` | `cargo run` | `rule gap` | `Cargo.toml` defines `[[bin]] name = "rg" path = "crates/core/main.rs"`; `run_instructions.py` derived `--bin core` from the parent directory name instead of `[[bin]].name` or `cargo run`. |
| `django/djangoproject.com` | `foreman start` | `make run` | `ambiguous truth` | README / `Procfile` documents `foreman start` alongside `Makefile` `run` target. |
| `vercel/commerce` | `pnpm install` | `pnpm dev` | `rule gap` | README `Run` / `Getting Started` code block contained `pnpm install`, which ranked ahead of `package.json` `scripts.dev`. |
| `louislam/uptime-kuma` | `npm run dev` | `npm start` | `ambiguous truth` | `package.json` defines both `dev` and `start`; `dev` was selected first. |

## 3. Libraries & Monorepos Where `run_command` Should Abstain (`gt = null`)

| Repo | Predicted | Ground Truth | Cause | Notes |
| --- | --- | --- | --- | --- |
| `encode/httpx` | `httpx` | `null` | `rule gap` | `[project.scripts]` defines optional `httpx` CLI; library-first package with `httpx/__init__.py` did not abstain. |
| `pydantic/pydantic` | `python pydantic/main.py` | `null` | `rule gap` | `pydantic/main.py` matched conventional `main.py` (`python_script`), bypassing library abstention. |
| `axios/axios` | `npm run docs:dev` | `null` | `rule gap` | `"dev" in script_name` matched `docs:dev` in `package.json`. |
| `fastify/fastify` | `mkdir my-app` | `null` | `rule gap` | README `Usage` / `Quick Start` block contained shell setup `mkdir my-app`. |
| `vitejs/vite` | `pnpm run dev` | `null` | `rule gap` | Monorepo root `package.json` `dev` script was emitted as a run command. |
| `colinhacks/zod` | `pnpm run dev` | `null` | `rule gap` | Monorepo root `package.json` `dev` script was emitted as a run command. |
| `trpc/trpc` | `pnpm run clean-dev` | `null` | `rule gap` | `"dev" in script_name` matched `clean-dev` in monorepo root `package.json`. |
| `serde-rs/serde` | `cargo build` | `null` | `rule gap` | `benchmark_runner.py` falls back to `run_instructions["build"][0]` when `run` is empty. |
| `actix/actix-web` | `cargo build` | `null` | `rule gap` | Same `benchmark_runner.py` fallback to `build[0]` when `run` is empty. |
| `google/gson` | `mvn clean verify` | `null` | `rule gap` | README `Usage` / `Build` code block captured `mvn clean verify` as a run command. |
| `apache/commons-lang` | `mvn compile` | `null` | `rule gap` | `benchmark_runner.py` fallback to `build[0]` when `run` is empty. |

## 4. Every Entry-Point Miss

| Repo | Predicted | Ground Truth | Cause | Notes |
| --- | --- | --- | --- | --- |
| `pydantic/pydantic` | `pydantic/main.py` | `pydantic/__init__.py` | `rule gap` | Submodule `pydantic/main.py` matched conventional `main.py` and outranked `pydantic/__init__.py`. |
| `google/gson` | `metrics/src/main/java/.../BagOfPrimitivesDeserializationBenchmark.java` | `null` | `rule gap` | `metrics/` is not skipped by `_is_test_or_example`, and benchmark `main` methods were not excluded. |
| `fastapi/full-stack-fastapi-template` | `backend/app/main.py` | `null` | `ambiguous truth` | Root is a full-stack monorepo (`null`), while `backend/app/main.py` is the backend service entry point. |
| `codecentric/spring-boot-admin` | `spring-boot-admin-samples/.../SpringBootAdminEurekaApplication.java` | `null` | `rule gap` | `spring-boot-admin-samples/` is not skipped as a sample/example directory. |
| `pocketbase/pocketbase` | `plugins/jsvm/internal/types/types.go` | `pocketbase.go` | `rule gap` | Nested codegen `package main` (`go_main`) outranked root library/package file `pocketbase.go`. |

## 5. Every Contradicted Claim (16 Total in Re-Graded `v0.3.0-rc1`)

1. `encode/httpx` | `architecture` | pred=`BACKEND_API` | gt=`LIBRARY` (`rule gap` — `httpx` has `api`/`models`-like or `httpx` script signals).
2. `pydantic/pydantic` | `entry_point` | pred=`pydantic/main.py` | gt=`pydantic/__init__.py` (`rule gap`).
3. `pydantic/pydantic` | `architecture` | pred=`BACKEND_API` | gt=`LIBRARY` (`rule gap` — `pydantic/main.py` triggered `has_runnable_entry`).
4. `pytest-dev/pytest` | `run_command` | pred=`py.test` | gt=`pytest` (`ambiguous truth`).
5. `cli/cli` | `architecture` | pred=`BACKEND_API` | gt=`CLI_SCRIPT` (`rule gap` — `api/` directory triggered `backend_dirs` ahead of `CLI_SCRIPT`).
6. `serde-rs/serde` | `architecture` | pred=`LIBRARY` | gt=`MONOREPO` (`rule gap` — Cargo workspace `MONOREPO` pattern ranked after `LIBRARY` or missed).
7. `BurntSushi/ripgrep` | `run_command` | pred=`cargo run --bin core` | gt=`cargo run` (`rule gap`).
8. `actix/actix-web` | `architecture` | pred=`LIBRARY` | gt=`MONOREPO` (`rule gap` — Cargo workspace `MONOREPO` pattern ranked after `LIBRARY`).
9. `google/gson` | `architecture` | pred=`CLI_SCRIPT` | gt=`LIBRARY` (`rule gap` — benchmark `main` in `metrics/` triggered `CLI_SCRIPT`).
10. `django/djangoproject.com` | `run_command` | pred=`foreman start` | gt=`make run` (`ambiguous truth`).
11. `django/djangoproject.com` | `architecture` | pred=`CLI_SCRIPT` | gt=`BACKEND_API` (`rule gap` — `Django` not in `RUNNABLE_BACKEND_FRAMEWORKS` in `architecture.py`).
12. `vercel/commerce` | `run_command` | pred=`pnpm install` | gt=`pnpm dev` (`rule gap`).
13. `codecentric/spring-boot-admin` | `architecture` | pred=`BACKEND_API` | gt=`MONOREPO` (`rule gap` — Maven multi-module `<modules>` not treated as `MONOREPO` when `BACKEND_API` matched sample app).
14. `pocketbase/pocketbase` | `entry_point` | pred=`plugins/jsvm/internal/types/types.go` | gt=`pocketbase.go` (`rule gap`).
15. `pocketbase/pocketbase` | `architecture` | pred=`CLI_SCRIPT` | gt=`BACKEND_API` (`rule gap` — `apis/` directory or `Cobra` triggered `CLI_SCRIPT`).
16. `louislam/uptime-kuma` | `run_command` | pred=`npm run dev` | gt=`npm start` (`ambiguous truth`).

## 6. Framework Misses (1 Total on Known Fields)

- `fastapi/full-stack-fastapi-template` | `framework` | pred=`None` | gt=`FastAPI` (`rule gap` — `fastapi` is declared in `backend/pyproject.toml`, not root `pyproject.toml`).
