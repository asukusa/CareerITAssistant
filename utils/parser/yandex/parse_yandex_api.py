import asyncio
import re
from typing import Any

import aiohttp
from bs4 import BeautifulSoup

from utils.parser.base import BaseVacancyParser, NormalizedVacancy


INITIAL_URL = (
    "https://yandex.ru/jobs/api/publications"
    "?public_professions=analyst-developer"
    "&public_professions=backend-developer"
    "&public_professions=ml-developer"
    "&public_professions=mob-app-developer"
    "&public_professions=tester"
    "&public_professions=system-developer"
    "&public_professions=frontend-developer"
    "&public_professions=dev-ops"
    "&public_professions=ml-researcher"
    "&public_professions=full-stack-developer"
    "&public_professions=database-developer"
    "&public_professions=desktop-developer"
    "&public_professions=mob-app-developer-android"
    "&public_professions=it-dc"
    "&public_professions=information-security"
    "&public_professions=product-manager"
    "&public_professions=tech-manager"
    "&public_professions=project-manager"
    "&public_professions=category-manager"
    "&public_professions=project-manager-business"
    "&public_professions=analyst"
    "&public_professions=system-analyst"
    "&public_professions=designer"
    "&public_professions=designer-uxui"
    "&public_professions=ux-researcher"
    "&public_professions=network-engineer"
    "&public_professions=sys-admin"
    "&public_professions=database-admin"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://yandex.ru/jobs/",
    "Origin": "https://yandex.ru",
}


class YandexParser(BaseVacancyParser):
    source_name = "yandex"
    source_display_name = "Яндекс"

    def _get_base_url(self) -> str:
        return "https://yandex.ru/jobs"

    async def fetch_vacancies(self) -> list[dict[str, Any]]:
        all_vacancies: list[dict[str, Any]] = []
        current_url = INITIAL_URL
        page_count = 0

        async with aiohttp.ClientSession(headers=HEADERS) as session:
            while True:
                page_count += 1
                print(f"    API page {page_count}...")

                try:
                    async with session.get(current_url) as response:
                        if response.status != 200:
                            print(f"   [-] HTTP {response.status}")
                            break

                        data = await response.json()
                        results = data.get("results", [])

                        if not results:
                            print("    Больше нет вакансий.")
                            break

                        print(f"   [+] {len(results)} вакансий на странице")

                        for idx, vac in enumerate(results, 1):
                            slug = vac.get("publication_slug_url")
                            if slug:
                                await asyncio.sleep(0.5)
                                desc_text = await self._fetch_details(
                                    session, slug,
                                )
                                if desc_text:
                                    vac = self._split_description(
                                        desc_text, vac,
                                    )
                                    print(
                                        f"      [{idx}/{len(results)}] "
                                        f" {vac.get('title')}"
                                    )
                                else:
                                    print(
                                        f"      [{idx}/{len(results)}] "
                                        f"[i] Нет текста: {vac.get('title')}"
                                    )

                            all_vacancies.append(vac)

                        next_link = data.get("next")
                        if not next_link:
                            break

                        cursor_match = re.search(r"cursor=([^&]+)", next_link)
                        if cursor_match:
                            cursor = cursor_match.group(1)
                            current_url = (
                                f"{INITIAL_URL}&cursor={cursor}&page_size=20"
                            )
                        else:
                            break

                        await asyncio.sleep(1)

                except Exception as e:
                    print(f"   [-] Ошибка: {e}")
                    break

        return all_vacancies

    def normalize(self, raw: dict[str, Any]) -> NormalizedVacancy:
        vacancy_details = raw.get("vacancy", {}) or {}
        cities_list = vacancy_details.get("cities", [])
        city = cities_list[0]["name"] if cities_list else None

        specialization = (
            raw.get("short_summary")
            or raw.get("description_summary_text")
        )
        parts = [
            raw.get("description_tasks_text", ""),
            raw.get("description_requirements_text", ""),
            raw.get("description_plus_text", ""),
        ]
        description_parts = [p.strip() for p in parts if p and p.strip()]
        description_text = "\n\n".join(description_parts) or None

        slug = raw.get("publication_slug_url")
        url = f"https://yandex.ru/jobs/vacancies/{slug}" if slug else None

        return NormalizedVacancy(
            external_id=str(raw.get("id", "")),
            title=raw.get("title", "Без названия"),
            specialization=specialization,
            city=city,
            salary_min=None,
            salary_max=None,
            url=url,
            description_text=description_text,
            raw_data=raw,
        )

    @staticmethod
    async def _fetch_details(
        session: aiohttp.ClientSession,
        slug: str,
    ) -> str | None:
        url = f"https://yandex.ru/jobs/vacancies/{slug}"
        try:
            async with session.get(url) as response:
                if response.status != 200:
                    return None

                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")

                desc_block = soup.find(
                    "div",
                    {"class": re.compile(r"description|VacancyContent")},
                )

                if desc_block:
                    text = desc_block.get_text(separator=" ", strip=True)
                else:
                    for tag in soup(
                        ["script", "style", "header", "footer", "nav"],
                    ):
                        tag.decompose()
                    text = soup.get_text(separator=" ", strip=True)

                return re.sub(r"\s+", " ", text).strip()

        except Exception as e:
            print(f"   [i] Ошибка загрузки {slug}: {e}")
            return None

    @staticmethod
    def _split_description(
        description_text: str,
        vac: dict[str, Any],
    ) -> dict[str, Any]:
        sections = [
            ("description_summary_text", "Какие задачи вас ждут", "Чем предстоит заниматься"),
            ("description_tasks_text", "Мы ждем, что вы", None),
            ("description_requirements_text", "Будет плюсом, если вы", None),
            ("description_plus_text", "Что мы предлагаем", None),
        ]

        remaining = description_text
        for key, pattern, alt_pattern in sections:
            match = re.search(pattern, remaining)
            if not match and alt_pattern:
                match = re.search(alt_pattern, remaining)

            if match:
                vac[key] = remaining[: match.start()].strip()
                remaining = remaining[match.end():].strip()
            else:
                vac[key] = None

        return vac


if __name__ == "__main__":
    import sys
    import selectors

    parser = YandexParser()
    if sys.platform == "win32":
        asyncio.run(
            parser.run(),
            loop_factory=lambda: asyncio.SelectorEventLoop(
                selectors.SelectSelector()
            ),
        )
    else:
        asyncio.run(parser.run())