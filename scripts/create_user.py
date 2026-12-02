import argparse
import asyncio

from app.repositories.sql.session import SessionLocal
from app.services.auth_service import create_user


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    async with SessionLocal() as db:
        user = await create_user(
            db,
            username=args.username,
            password=args.password,
            display_name=args.name,
        )
    print(f"created {user.id} ({user.username})")


if __name__ == "__main__":
    asyncio.run(main())

