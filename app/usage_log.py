import logging

from app.db import SessionLocal
from app.tables import RequestLog

logger = logging.getLogger(__name__)


async def save_request_log(**fields) -> None:
    """Write one row to request_logs. Never raises: a failed log must not break anything."""
    try:
        async with SessionLocal() as session:
            session.add(RequestLog(**fields))
            await session.commit()
    except Exception as error:
        logger.warning("Could not save request log (%s)", error)
