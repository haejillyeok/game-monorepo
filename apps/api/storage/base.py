from sqlalchemy import Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    created_at: Mapped[str] = mapped_column(Text, server_default=func.current_timestamp())
    updated_at: Mapped[str] = mapped_column(
        Text, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )
    deleted_at: Mapped[str | None] = mapped_column(Text)
