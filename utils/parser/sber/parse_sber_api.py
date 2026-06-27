import asyncio
import re
import sys
import selectors
from typing import Any

import aiohttp

from utils.parser.base import BaseVacancyParser, NormalizedVacancy


BASE_URL = (
    "https://rabota.sber.ru/public/app-candidate-public-api-gateway"
    "/api/v1/publications"
    "?profAreas=39d29fd5-1a53-43ae-ab6f-1eda9ce5db58"
    "&profAreas=9b07fbb7-3259-4eb5-839c-ea14b08ad51a"
    "&profAreas=9afd3453-85ef-489f-a996-66ad1e848ab8"
    "&profAreas=948a8e95-75fa-4184-9f10-a1fed94864f6"
    "&profAreas=4de1303d-73de-4d67-8427-101c045f4cf6"
    "&profAreas=30fc5235-e53a-428c-9ba3-d1237f15520e"
    "&profAreas=21b7434a-43e7-4841-920d-29433b91e19d"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Referer": "https://rabota.sber.ru/search/",
}

_RE_CITY_PREFIX = re.compile(r"^г\s+")
_RE_SPEC_PREFIX = re.compile(r"^IT:\s*")


class SberParser(BaseVacancyParser):
    source_name = "sber"
    source_display_name = "Сбербанк"

    def _get_base_url(self) -> str:
        return "https://rabota.sber.ru"

    async def fetch_vacancies(self) -> list[dict[str, Any]]:
        all_vacancies: list[dict[str, Any]] = []
        skip = 0
        take = 100

        async with aiohttp.ClientSession(headers=HEADERS) as session:
            while True:
                url = f"{BASE_URL}&skip={skip}&take={take}"
                try:
                    async with session.get(
                        url, timeout=aiohttp.ClientTimeout(total=30), ssl=False,
                    ) as response:
                        if response.status != 200:
                            print(f"   [-] HTTP {response.status} at skip={skip}")
                            break

                        data = await response.json()
                        if not data or "data" not in data:
                            print(f"   [i] Неожиданный ответ at skip={skip}")
                            break

                        vacs = data["data"].get("vacancies", [])
                        total = data["data"].get("total", 0)

                        if not vacs:
                            break

                        it_vacs = [
                            v for v in vacs
                            if "IT:" in v.get("specialization", "")
                        ]
                        all_vacancies.extend(it_vacs)

                        print(
                            f"    Обработано {skip + len(vacs)}/{total}, "
                            f"IT: {len(it_vacs)}"
                        )

                        if skip + len(vacs) >= total:
                            break

                        skip += take
                        await asyncio.sleep(0.1)

                except Exception as e:
                    print(f"   [-] Ошибка запроса at skip={skip}: {e}")
                    break

        return all_vacancies


    def normalize(self, raw: dict[str, Any]) -> NormalizedVacancy:
        city_raw = raw.get("city", "") or ""
        city = _RE_CITY_PREFIX.sub("", city_raw).strip() or None

        spec_raw = raw.get("specialization", "") or ""
        specialization = _RE_SPEC_PREFIX.sub("", spec_raw).strip() or None

        duties = raw.get("duties") or ""
        requirements = raw.get("requirements") or ""
        description_parts = [p.strip() for p in [duties, requirements] if p.strip()]
        description_text = "\n\n".join(description_parts) or None

        req_id = raw.get("requisitionId", "")
        url = f"https://rabota.sber.ru/search/vacancy/{req_id}" if req_id else None

        return NormalizedVacancy(
            external_id=str(req_id),
            title=raw.get("title", "Без названия"),
            specialization=specialization,
            city=city,
            salary_min=raw.get("salary_min"),
            salary_max=raw.get("salary_max"),
            url=url,
            description_text=description_text,
            raw_data=raw,
            published_at=raw.get("publishedAt"),
        )


if __name__ == "__main__":
    parser = SberParser()
    if sys.platform == "win32":
        asyncio.run(
            parser.run(),
            loop_factory=lambda: asyncio.SelectorEventLoop(
                selectors.SelectSelector()
            ),
        )
    else:
        asyncio.run(parser.run())
