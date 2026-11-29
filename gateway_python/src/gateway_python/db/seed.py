import asyncio
import hashlib
import os
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from gateway_python.db.models import Group, Role, ServicePrincipal, User
from gateway_python.db.session import AsyncSessionLocal, Base, engine


def hash_api_secret(raw_secret: str) -> str:
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


async def get_or_create_role(session: AsyncSession, name: str, description: str) -> Role:
    result = await session.execute(select(Role).where(Role.name == name))
    role = result.scalar_one_or_none()
    if not role:
        role = Role(name=name, description=description)
        session.add(role)
        await session.flush()
    return role


async def get_or_create_group(
    session: AsyncSession, name: str, description: str, roles: list[Role]
) -> Group:
    result = await session.execute(select(Group).where(Group.name == name))
    group = result.scalar_one_or_none()
    if not group:
        group = Group(name=name, description=description, roles=roles)
        session.add(group)
        await session.flush()
    return group


async def seed_database() -> None:
    # Create tables if they do not exist yet
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@sieve.local")
    basic_email = os.getenv("SEED_BASIC_EMAIL", "isura@sieve.local")
    sp_client_id = os.getenv("SEED_SERVICE_CLIENT_ID", "sp_rust_gateway")
    sp_secret = os.getenv("SEED_SERVICE_SECRET", "sk-dev-admin-key")

    async with AsyncSessionLocal() as session:
        # 1. Roles
        role_admin = await get_or_create_role(session, "admin", "Full gateway administration")
        role_pro = await get_or_create_role(session, "pro", "Access to frontier models and higher quotas")
        role_basic = await get_or_create_role(session, "basic", "Standard chat access")

        # 2. Groups
        grp_platform_ops = await get_or_create_group(
            session, "platform-ops", "Core gateway operators", [role_admin, role_pro]
        )
        grp_standard_users = await get_or_create_group(
            session, "standard-users", "Default user group", [role_basic]
        )

        # 3. Users
        res_admin = await session.execute(select(User).where(User.email == admin_email))
        if not res_admin.scalar_one_or_none():
            session.add(
                User(
                    email=admin_email,
                    display_name="SIEVE Admin",
                    tier="admin",
                    roles=[role_admin],
                    groups=[grp_platform_ops],
                )
            )

        res_basic = await session.execute(select(User).where(User.email == basic_email))
        if not res_basic.scalar_one_or_none():
            session.add(
                User(
                    email=basic_email,
                    display_name="Isura Developer",
                    tier="free",
                    roles=[],
                    groups=[grp_standard_users],
                )
            )

        # 4. Service Principal (for machine-to-machine / Rust Layer 0 calls)
        res_sp = await session.execute(
            select(ServicePrincipal).where(ServicePrincipal.client_id == sp_client_id)
        )
        if not res_sp.scalar_one_or_none():
            session.add(
                ServicePrincipal(
                    name="Rust Layer 0 Edge Gateway",
                    client_id=sp_client_id,
                    hashed_secret=hash_api_secret(sp_secret),
                    tier="admin",
                    roles=[role_admin],
                )
            )

        await session.commit()
        print("Database seeded successfully with Roles, Groups, Users, and Service Principals.")


if __name__ == "__main__":
    asyncio.run(seed_database())