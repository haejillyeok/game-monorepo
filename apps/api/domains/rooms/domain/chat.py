import re

PROFANITY = re.compile(
    r"씨발|시발(?!점|역)|씨팔|씹새끼|개새끼|병신|좆같|지랄|꺼져|ㅅㅂ|ㅂㅅ|fuck|shit",
    re.IGNORECASE,
)


def mask_profanity(text: str) -> str:
    return PROFANITY.sub("***", text)
