#!/usr/bin/env python3
"""VELTRIX AI Local Backend Stack Supervisor.

Starts and supervises:
1. Embedded PostgreSQL 16 + pgvector (`pgserver`)
2. Embedded Redis 6.2 (`redislite`)
3. Alembic schema migrations (`head`, including `veltrix_0001_saas`)
4. Super-admin & demo seed account (`admin@veltrix.ai`)
5. FastAPI Uvicorn API server on `0.0.0.0:8000`
"""

import asyncio
import os
import signal
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pgserver
import redislite

ROOT_DIR = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT_DIR / ".runtime"


async def _seed_default_accounts() -> None:
    """Create idempotent VELTRIX super-admin & demo customer accounts if not already present."""
    from sqlalchemy import select

    from api.db import db_client
    from api.db.models import UserModel
    from api.services.organization_bootstrap import ensure_organization_bootstrapped
    from api.utils.auth import hash_password
    from api.veltrix.models import VeltrixWorkspaceMemberModel
    from api.veltrix.services.billing_engine import ensure_org_wallet_and_profile

    admin_email = os.getenv("VELTRIX_ADMIN_EMAIL", "admin@veltrix.ai").strip().lower()
    admin_password = os.getenv("VELTRIX_ADMIN_PASSWORD", "VeltrixAdmin2026!")

    existing = await db_client.get_user_by_email(admin_email)
    if existing is None:
        user = await db_client.create_user_with_email(
            email=admin_email,
            password_hash=hash_password(admin_password),
            name="VELTRIX Super Admin",
        )
        org, _ = await db_client.get_or_create_organization_by_provider_id(
            org_provider_id=f"org_{user.provider_id}", user_id=user.id
        )
        await db_client.add_user_to_organization(user.id, org.id)
        await db_client.update_user_selected_organization(user.id, org.id)
        await ensure_organization_bootstrapped(org.id, created_by=user.provider_id)

        async with db_client.async_session() as session:
            async with session.begin():
                u_row = await session.get(UserModel, user.id)
                if u_row:
                    u_row.is_superuser = True
                await ensure_org_wallet_and_profile(
                    session,
                    organization_id=org.id,
                    workspace_name="VELTRIX HQ Workspace",
                    owner_user_id=user.id,
                )
                session.add(
                    VeltrixWorkspaceMemberModel(
                        organization_id=org.id,
                        user_id=user.id,
                        display_name="VELTRIX Super Admin",
                        role="owner",
                        status="active",
                    )
                )
        print(f"[VELTRIX] Provisioned super-admin account: {admin_email}", flush=True)
    else:
        async with db_client.async_session() as session:
            async with session.begin():
                u_row = await session.get(UserModel, existing.id)
                if u_row and not u_row.is_superuser:
                    u_row.is_superuser = True


def main() -> int:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    pg_dir = RUNTIME_DIR / "pgdata"
    redis_db = RUNTIME_DIR / "redis.db"
    storage_dir = RUNTIME_DIR / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    print("[VELTRIX] Starting embedded PostgreSQL 16 + pgvector...", flush=True)
    pg = pgserver.get_server(str(pg_dir))
    uri = pg.get_uri()
    parsed = urllib.parse.urlparse(uri)
    qs = urllib.parse.parse_qs(parsed.query)
    pg_host = qs.get("host", ["localhost"])[0]
    if parsed.port:
        database_url = f"postgresql+asyncpg://postgres:@{pg_host}:{parsed.port}/postgres"
    else:
        database_url = (
            f"postgresql+asyncpg://postgres:@/postgres?host={urllib.parse.quote(pg_host)}"
        )

    redis_port = int(os.getenv("VELTRIX_REDIS_PORT", "16379"))
    print(f"[VELTRIX] Starting embedded Redis on 127.0.0.1:{redis_port}...", flush=True)
    rds = redislite.Redis(
        str(redis_db),
        serverconfig={"port": str(redis_port), "bind": "127.0.0.1"},
    )
    rds.ping()
    redis_url = f"redis://127.0.0.1:{redis_port}/0"

    env = os.environ.copy()
    env.setdefault("ENVIRONMENT", "local")
    env.setdefault("DEPLOYMENT_MODE", "oss")
    env.setdefault("AUTH_PROVIDER", "local")
    env.setdefault("ENABLE_SIGNUP", "true")
    env.setdefault("STORAGE_BACKEND", "local")
    env.setdefault("LOCAL_STORAGE_DIR", str(storage_dir))
    env.setdefault("VELTRIX_ENFORCE_WALLET", "true")
    env.setdefault("VELTRIX_ENABLE_SANDBOX_PAYMENTS", "true")
    env.setdefault("OSS_JWT_SECRET", "veltrix-ai-jwt-secret-key-2026-production-grade")
    env.setdefault("BACKEND_API_ENDPOINT", "")
    env.setdefault("UI_APP_URL", "http://localhost:3000")
    env.setdefault("LOG_LEVEL", "INFO")
    env["DATABASE_URL"] = database_url
    env["REDIS_URL"] = redis_url
    env["PYTHONPATH"] = f"{ROOT_DIR}:{ROOT_DIR / 'pipecat' / 'src'}"

    os.environ.update(env)
    sys.path.insert(0, str(ROOT_DIR))
    sys.path.insert(0, str(ROOT_DIR / "pipecat" / "src"))

    print("[VELTRIX] Applying Alembic database migrations...", flush=True)
    alembic_bin = Path(sys.executable).parent / "alembic"
    mig = subprocess.run(
        [str(alembic_bin), "upgrade", "head"],
        cwd=str(ROOT_DIR / "api"),
        env=env,
    )
    if mig.returncode != 0:
        print("[VELTRIX] Migration failed!", file=sys.stderr, flush=True)
        rds.close()
        pg.cleanup()
        return mig.returncode

    print("[VELTRIX] Seeding platform defaults & super-admin...", flush=True)
    async def _ensure_pg_enums_and_seed() -> None:
        from sqlalchemy import text
        from api.db import db_client
        async with db_client.engine.connect() as conn:
            await conn.execution_options(isolation_level="AUTOCOMMIT")
            await conn.execute(text("ALTER TYPE storage_backend ADD VALUE IF NOT EXISTS 'local'"))
            await conn.execute(text("ALTER TYPE recording_storage_backend ADD VALUE IF NOT EXISTS 'local'"))
        await _seed_default_accounts()

    asyncio.run(_ensure_pg_enums_and_seed())

    api_port = int(os.getenv("VELTRIX_API_PORT", "8000"))
    print(f"[VELTRIX] Starting FastAPI server on 0.0.0.0:{api_port}...", flush=True)
    uvicorn_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.app:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(api_port),
        ],
        cwd=str(ROOT_DIR),
        env=env,
    )

    def _shutdown(signum, _frame):
        print(f"[VELTRIX] Shutting down (signal {signum})...", flush=True)
        if uvicorn_proc.poll() is None:
            uvicorn_proc.terminate()
            try:
                uvicorn_proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                uvicorn_proc.kill()
        try:
            rds.close()
        except Exception:
            pass
        try:
            pg.cleanup()
        except Exception:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    return uvicorn_proc.wait()


if __name__ == "__main__":
    raise SystemExit(main())
