"""Motor de base de datos async (SQLAlchemy 2.0 + asyncpg)."""
from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from zascarr.config import get_settings
from zascarr.utils.credenciales import resolver_url_bd


class Base(DeclarativeBase):
    pass


settings = get_settings()

database_url = resolver_url_bd(settings.database_url)

engine = create_async_engine(
    database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=True,
    echo=settings.debug,
)


def _conectar(dialecto, _registro, args, opciones):
    """Abre la conexión; un fallo de red sale como `OperationalError`, igual que los de PostgreSQL.

    `asyncpg` lanza el `OSError` tal cual (rechazada, nombre que no resuelve, sin respuesta) y
    SQLAlchemy solo convierte los errores del controlador. Se hace aquí, y no con un manejador de
    `OSError` en la web, para no confundir la base con un disco que no se puede leer.
    """
    try:
        return dialecto.connect(*args, **opciones)
    except OSError as exc:
        raise dialecto.loaded_dbapi.OperationalError(
            f"no se pudo abrir la conexión ({type(exc).__name__})") from exc


def traducir_fallos_de_conexion(motor: AsyncEngine) -> None:
    event.listen(motor.sync_engine, "do_connect", _conectar)


traducir_fallos_de_conexion(engine)

async_session_factory = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency injection para FastAPI."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
