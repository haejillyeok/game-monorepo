from sqlalchemy import CheckConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column

from storage.base import Base


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[str] = mapped_column(
        Text(collation="NOCASE"),
        CheckConstraint("length(tag) = 6 AND tag NOT GLOB '*[^A-Z0-9]*' AND instr(tag, char(0)) = 0"),
        unique=True,
    )
    display_name: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "trim(display_name, char(9, 10, 11, 12, 13, 28, 29, 30, 31, 32, 133, 160, 5760, "
            "8192, 8193, 8194, 8195, 8196, 8197, 8198, 8199, 8200, 8201, 8202, 8232, 8233, 8239, 8287, 12288)) <> ''"
        ),
    )
