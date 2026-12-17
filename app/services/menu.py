"""연습용 메뉴 데이터. 미션·채점·시범·힌트의 유일한 근거.

언어마다 Menu를 하나씩 만든다. 이름·설명·옵션 글자만 그 언어로 바뀌고, id·카테고리·옵션 값·단위 같은 키는
언어와 상관없이 같다 (시범 target 'category:커피', 'option:temp:ice' 등이 언어에 따라 바뀌지 않게).
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import Query

from app.config import get_settings
from app.services.i18n import Lang, Ko, texts

DEFAULT_MENU_PATH = Path(__file__).resolve().parent.parent / "data" / "menu.json"


@dataclass
class MenuItem:
    id: str
    name: str
    price: int
    category: str
    description: str
    allergens: list[str]
    caffeine: bool
    options: dict[str, list[str]]  # 옵션 이름 → 이 메뉴에서 가능한 값
    unit: str = "잔"  # 세는 단위 (디저트는 '개')


def _tr(node: dict, lang: str, key: str, default: str = "") -> str:
    """node[lang][key]가 있으면 그 언어, 없으면 한국어(node[key])."""
    if lang != "ko":
        v = (node.get(lang) or {}).get(key)
        if v is not None:
            return v
    return node.get(key, default)


class Menu:
    def __init__(self, raw: dict, lang: Lang = "ko"):
        self.lang = lang
        self.t: Ko = texts(lang)
        words = raw.get(lang, {}) if lang != "ko" else {}
        self.category_names: dict[str, str] = words.get("categories", {})
        allergen_names: dict[str, str] = words.get("allergens", {})
        self.option_defs: dict[str, dict] = {
            name: {
                "label": _tr(d, lang, "label"),
                **({"question": _tr(d, lang, "question")} if "question" in d else {}),
                **({"default": d["default"]} if "default" in d else {}),
                "values": {v: {"label": _tr(vd, lang, "label"), "adj": _tr(vd, lang, "adj"),
                               **({"price": vd["price"]} if vd.get("price") else {})}
                           for v, vd in d["values"].items()},
            }
            for name, d in raw["option_defs"].items()
        }
        self.items: dict[str, MenuItem] = {
            it["id"]: MenuItem(
                id=it["id"], name=_tr(it, lang, "name"), price=int(it["price"]), category=it.get("category", ""),
                description=_tr(it, lang, "description"),
                allergens=[allergen_names.get(a, a) for a in it.get("allergens", [])],
                caffeine=bool(it.get("caffeine", False)), options=it.get("options", {}),
                unit=it.get("unit", "잔"),
            )
            for it in raw["items"]
        }

    @property
    def categories(self) -> list[str]:
        seen: list[str] = []
        for i in self.items.values():
            if i.category and i.category not in seen:
                seen.append(i.category)
        return seen

    def category_label(self, category: str) -> str:
        return self.category_names.get(category, category)

    def public(self) -> dict:
        """GET /menu 응답. categories·category는 키(한국어 그대로), 보여 줄 이름은 category_labels."""
        return {
            "lang": self.lang,
            "categories": self.categories,
            "category_labels": {c: self.category_label(c) for c in self.categories},
            "option_defs": self.option_defs,
            "items": [
                {"id": i.id, "name": i.name, "category": i.category, "price": i.price,
                 "description": i.description, "allergens": i.allergens, "caffeine": i.caffeine,
                 "options": i.options, "unit": i.unit}
                for i in self.items.values()
            ],
        }

    def for_prompt(self) -> list[dict]:
        return [
            {"id": i.id, "name": i.name, "category": self.category_label(i.category), "unit": i.unit, "price": i.price,
             "description": i.description,
             "allergens": i.allergens, "caffeine": i.caffeine,
             "options": {k: [self.value_label(k, v) + (self.t.price_note(p) if (p := self.value_price(k, v)) else "")
                             for v in vs] for k, vs in i.options.items()}}
            for i in self.items.values()
        ]

    # ---------- 옵션 ----------

    def normalize_options(self, item: MenuItem, options: dict | None) -> dict[str, str]:
        """허용되지 않은 옵션은 버리고, 값이 하나뿐이거나 기본값이 있으면 채운다."""
        result: dict[str, str] = {}
        for name, allowed in item.options.items():
            value = (options or {}).get(name)
            if isinstance(value, str) and value in allowed:
                result[name] = value
            elif len(allowed) == 1:
                result[name] = allowed[0]
            elif (default := self.option_defs.get(name, {}).get("default")) in allowed:
                result[name] = default
        return result

    def unit(self, menu_id: str) -> str:
        return self.items[menu_id].unit

    def value_label(self, option: str, value: str) -> str:
        return self.option_defs.get(option, {}).get("values", {}).get(value, {}).get("label", value)

    def value_price(self, option: str, value: str) -> int:
        """옵션 값의 추가 금액(원)."""
        return int(self.option_defs.get(option, {}).get("values", {}).get(value, {}).get("price", 0))

    def option_label(self, option: str) -> str:
        return self.option_defs.get(option, {}).get("label", option)

    def display_name(self, item: MenuItem, options: dict[str, str]) -> str:
        """예: '따뜻한 아메리카노', '차가운 덜 단 바닐라라떼'. 선택지가 없는 옵션은 생략."""
        adjs = []
        for name, value in options.items():
            if len(item.options.get(name, [])) <= 1:
                continue
            adj = self.option_defs.get(name, {}).get("values", {}).get(value, {}).get("adj")
            if adj:
                adjs.append(adj)
        return " ".join([*adjs, item.name])


@lru_cache
def _raw_menu() -> dict:
    path = get_settings().menu_path or DEFAULT_MENU_PATH
    return json.loads(Path(path).read_text(encoding="utf-8"))


@lru_cache
def load_menu(lang: Lang = "ko") -> Menu:
    return Menu(_raw_menu(), lang)


def get_menu(lang: Lang = Query("ko", description="학습자에게 보여 줄 언어 (ko 한국어 / en 영어)")) -> Menu:
    return load_menu(lang)
