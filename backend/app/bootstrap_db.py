"""开发启动前的数据库 schema 自检入口"""

import asyncio

from app.schema_guard import ensure_database_schema


def main() -> None:
    asyncio.run(ensure_database_schema())


if __name__ == "__main__":
    main()
