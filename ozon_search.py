"""
Приложение для поиска товаров на Ozon.ru.

Выполняет поиск по запросу и возвращает первые 20 ссылок
на найденные товары.
"""

import re
import json
import sys
import urllib.parse
from typing import Optional

import requests
from bs4 import BeautifulSoup


OZON_BASE_URL = "https://www.ozon.ru"
OZON_SEARCH_URL = f"{OZON_BASE_URL}/search/"
MAX_RESULTS = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def search_ozon(query: str, max_results: int = MAX_RESULTS) -> list[str]:
    """
    Ищет товары на Ozon по текстовому запросу.

    Args:
        query: Поисковый запрос.
        max_results: Максимальное количество ссылок (по умолчанию 20).

    Returns:
        Список URL-адресов найденных товаров.
    """
    params = {"text": query, "from_global": "true"}
    url = f"{OZON_SEARCH_URL}?{urllib.parse.urlencode(params)}"

    print(f"Поиск: {query}")
    print(f"URL:   {url}")
    print()

    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        response = session.get(url, timeout=15)
        response.raise_for_status()
    except requests.exceptions.ConnectionError:
        print("Ошибка: не удалось подключиться к ozon.ru")
        return []
    except requests.exceptions.Timeout:
        print("Ошибка: превышено время ожидания ответа")
        return []
    except requests.exceptions.HTTPError as e:
        print(f"Ошибка HTTP: {e}")
        return []

    html = response.text
    links = _extract_product_links(html)

    unique_links = list(dict.fromkeys(links))
    return unique_links[:max_results]


def _extract_product_links(html: str) -> list[str]:
    """
    Извлекает ссылки на товары из HTML-страницы результатов поиска.

    Использует несколько стратегий извлечения:
    1. Поиск ссылок через BeautifulSoup (тег <a> с href на /product/).
    2. Поиск ссылок через регулярное выражение в JSON-данных страницы.
    3. Поиск через регулярное выражение по всему HTML.
    """
    links: list[str] = []

    # Стратегия 1: парсинг HTML через BeautifulSoup
    links.extend(_extract_via_bs4(html))

    # Стратегия 2: извлечение из встроенных JSON-данных
    if len(links) < MAX_RESULTS:
        links.extend(_extract_from_json(html))

    # Стратегия 3: регулярное выражение по всему HTML
    if len(links) < MAX_RESULTS:
        links.extend(_extract_via_regex(html))

    return links


def _extract_via_bs4(html: str) -> list[str]:
    """Извлечение ссылок через BeautifulSoup."""
    soup = BeautifulSoup(html, "lxml")
    links = []

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        link = _normalize_product_link(href)
        if link:
            links.append(link)

    return links


def _extract_from_json(html: str) -> list[str]:
    """Извлечение ссылок из JSON-данных, встроенных в HTML."""
    links = []

    # Ozon встраивает данные в теги <script> в формате JSON
    json_pattern = re.compile(
        r'<script[^>]*>\s*(?:window\.__NUXT__|'
        r'window\.__.*?STATE__|'
        r'window\.initState|'
        r'{"state"|'
        r'{"widgets")'
        r'.*?</script>',
        re.DOTALL,
    )

    for match in json_pattern.finditer(html):
        block = match.group(0)
        product_links = re.findall(
            r'"/product/([^"?#]+)"', block
        )
        for slug in product_links:
            link = f"{OZON_BASE_URL}/product/{slug}"
            links.append(link)

    return links


def _extract_via_regex(html: str) -> list[str]:
    """Извлечение ссылок через регулярное выражение."""
    links = []

    # Ищем все вхождения /product/<slug>
    pattern = re.compile(r'["\'](/product/[a-zA-Z0-9\-]+\-\d+/?)["\']')
    for match in pattern.finditer(html):
        path = match.group(1)
        link = _normalize_product_link(path)
        if link:
            links.append(link)

    return links


def _normalize_product_link(href: str) -> Optional[str]:
    """
    Нормализует ссылку на товар.

    Принимает абсолютный или относительный URL,
    возвращает полный URL товара или None.
    """
    if not href:
        return None

    # Убираем query-параметры для чистоты ссылки
    path = href.split("?")[0].split("#")[0]

    # Проверяем, что это ссылка на товар
    if "/product/" not in path:
        return None

    # Извлекаем путь к товару
    match = re.search(r"/product/([a-zA-Z0-9\-]+\-\d+)/?", path)
    if not match:
        # Пробуем без обязательного числового ID
        match = re.search(r"/product/([a-zA-Z0-9\-]+)/?", path)
        if not match:
            return None

    slug = match.group(1)
    return f"{OZON_BASE_URL}/product/{slug}/"


def print_results(links: list[str], query: str) -> None:
    """Выводит результаты поиска."""
    if not links:
        print("Товары не найдены.")
        print()
        print("Возможные причины:")
        print("  - Ozon блокирует автоматические запросы")
        print("  - Нет товаров по данному запросу")
        print("  - Проблемы с сетевым подключением")
        return

    print(f"Найдено ссылок: {len(links)}")
    print("-" * 60)
    for i, link in enumerate(links, 1):
        print(f"{i:2d}. {link}")
    print("-" * 60)


def main() -> None:
    """Точка входа приложения."""
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = input("Введите поисковый запрос: ").strip()
        if not query:
            print("Ошибка: пустой запрос")
            sys.exit(1)

    links = search_ozon(query)
    print_results(links, query)


if __name__ == "__main__":
    main()
