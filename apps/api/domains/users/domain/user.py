from dataclasses import dataclass
from secrets import choice
from string import ascii_uppercase, digits

from domains.users.domain.errors import InvalidDisplayNameError, InvalidPublicIdError

FIRST_USER_ID = 10_000_000
MAX_USER_ID = 2**63 - 1
TAG_LENGTH = 6
TAG_ALPHABET = ascii_uppercase + digits

ADJECTIVES = (
    "졸린", "씩씩한", "느긋한", "수줍은", "엉뚱한", "신나는", "다정한", "날쌘",
    "명랑한", "조용한", "부지런한", "호기심 많은", "용감한", "장난꾸러기", "배고픈", "멋진",
)
ANIMALS = (
    "생쥐", "황소", "호랑이", "토끼", "용", "뱀", "조랑말", "양", "원숭이", "수탉", "강아지", "멧돼지",
)


def generate_name() -> str:
    return f"{choice(ADJECTIVES)} {choice(ANIMALS)}"


def generate_tag() -> str:
    return "".join(choice(TAG_ALPHABET) for _ in range(TAG_LENGTH))


def normalize_tag(tag: str) -> str:
    if len(tag) != TAG_LENGTH or not tag.isascii() or not tag.isalnum():
        raise InvalidPublicIdError()
    return tag.upper()


def normalize_name(value: str) -> str:
    name = value.strip()
    if not name or "#" in name or "/" in name or "\x00" in name:
        raise InvalidDisplayNameError()
    return name


def split_public_id(value: str) -> tuple[str, str]:
    name, _, tag = value.strip().rpartition("#")
    if not name or "#" in name:
        raise InvalidPublicIdError()
    return name, normalize_tag(tag)


@dataclass(frozen=True)
class User:
    id: int
    display_name: str
    tag: str

    def __post_init__(self):
        if not FIRST_USER_ID <= self.id <= MAX_USER_ID:
            raise ValueError("사용자 ID 범위를 벗어났습니다.")
        if normalize_name(self.display_name) != self.display_name:
            raise InvalidDisplayNameError()
        object.__setattr__(self, "tag", normalize_tag(self.tag))

    @property
    def public_id(self) -> str:
        return f"{self.display_name}#{self.tag}"
