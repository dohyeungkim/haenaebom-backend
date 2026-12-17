"""한국어 문장 도우미."""


def josa(word: str, with_batchim: str, without_batchim: str) -> str:
    """'아메리카노' + 를, '포장' + 을 처럼 받침에 맞는 조사를 붙인다."""
    last = word.rstrip()[-1:] or "가"
    if "가" <= last <= "힣":
        has = (ord(last) - 0xAC00) % 28 != 0
    else:
        has = last in "013678"  # 영, 일, 삼, 육, 칠, 팔
    return word + (with_batchim if has else without_batchim)


def count(n: int, unit: str, with_batchim: str = "", without_batchim: str = "") -> str:
    """'2잔을' / '2개를' / '1개가' 처럼 수와 단위에 받침에 맞는 조사를 붙인다."""
    return josa(f"{n}{unit}", with_batchim, without_batchim)


def quoted(word: str, with_batchim: str, without_batchim: str) -> str:
    """'포장'을 / '아메리카노'를 처럼 따옴표 안 단어 기준으로 조사를 붙인다."""
    particle = josa(word, with_batchim, without_batchim)[len(word):]
    return f"'{word}'{particle}"
