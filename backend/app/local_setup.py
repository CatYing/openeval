from sqlalchemy import create_engine, text

from app.object_storage import ObjectStorage
from app.settings import Settings


def ensure_database(database_url: str) -> str:
    # 数据库不存在时创建，返回数据库名
    base_url, database_name = database_url.rsplit("/", 1)
    engine = create_engine(f"{base_url}/postgres", isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": database_name}
        ).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    engine.dispose()
    return database_name


def ensure_bucket(storage: ObjectStorage) -> None:
    existing = [bucket["Name"] for bucket in storage.client.list_buckets()["Buckets"]]
    if storage.bucket not in existing:
        storage.client.create_bucket(Bucket=storage.bucket)


def main() -> None:
    settings = Settings()
    database_name = ensure_database(settings.database_url)
    ensure_bucket(ObjectStorage(settings))
    print(f"数据库 {database_name} 与 bucket {settings.s3_bucket} 已就绪")


if __name__ == "__main__":
    main()
