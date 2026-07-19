import requests
import requests.exceptions
from typing import List, Dict, Optional
from datetime import datetime


class VKApiClient:
    """Метод для запросов к VK API"""
    VK_API_VERSION = "5.199"
    VK_API_URL = "https://api.vk.com/method/"

    def __init__(self, token: str):
        self.token = token

    def _request(self, method: str, params: Dict) -> Optional[Dict]:
        """Метод для запросов к VK API"""
        try:
            params["access_token"] = self.token
            params["v"] = self.VK_API_VERSION

            response = requests.get(f"{self.VK_API_URL}{method}", params=params, timeout=10)
            response.raise_for_status()

            data = response.json()

            if "error" in data:
                print(f"Ошибка VK API ({method}): {data['error'].get('error_msg', 'Неизвестная ошибка')}")
                return None

            return data

        except requests.exceptions.Timeout:
            print(f"Превышено время ожидания ответа от VK API ({method})")
            return None
        except requests.exceptions.RequestException as e:
            print(f"Сетевая ошибка при запросе к VK API ({method}): {e}")
            return None
        except ValueError:
            print(f"Ошибка парсинга JSON-ответа от VK API ({method})")
            return None

    def get_user_info(self, user_id: int) -> Optional[Dict]:
        """Получаем информацию о пользователе"""
        params = {
            "user_ids": user_id,
            "fields": "bdate,sex,city,domain"
        }
        response = self._request("users.get", params)

        if response and response.get("response"):
            user = response["response"][0]
            return {
                "vk_id": user["id"],
                "name": user.get("first_name", "Неизвестно"),
                "last_name": user.get("last_name", "Неизвестно"),
                "age": self._parse_age(user.get("bdate", "")),
                "gender": user.get("sex", 0),
                "city": user.get("city", {}).get("title", ""),
                "profile_link": f"https://vk.com/{user.get('domain', user['id'])}"
            }
        return None

    def _parse_age(self, bdate: str) -> Optional[int]:
        """Ищем возраст из даты рождения"""
        if not bdate:
            return None
        try:
            parts = bdate.split('.')
            if len(parts) == 3:
                birth_year = int(parts[2])
                current_year = datetime.now().year
                return current_year - birth_year
        except (ValueError, IndexError):
            pass
        return None

    def search_users(self, age: int, gender: int, city: str, offset: int = 0) -> List[Dict]:
        """Поиск пользователей"""
        search_gender = 1 if gender == 2 else 2

        params = {
            "count": 50,
            "offset": offset,
            "age_from": max(14, age - 5),
            "age_to": age + 5,
            "sex": search_gender,
            "has_photo": 1,
            "fields": "id,first_name,last_name,domain,city"
        }

        if city:
            city_id = self._get_city_id(city)
            if city_id:
                params["city"] = city_id

        response = self._request("users.search", params)

        if response and response.get("response"):
            users = response["response"].get("items", [])
            return [{
                "vk_id": u["id"],
                "name": u.get("first_name", ""),
                "last_name": u.get("last_name", ""),
                "profile_link": f"https://vk.com/{u.get('domain', u['id'])}",
                "city": u.get("city", {}).get("title", city)
            } for u in users]
        return []

    def _get_city_id(self, city_name: str) -> Optional[int]:
        """Получаем ID города по названию"""
        params = {
            "q": city_name,
            "count": 1
        }
        response = self._request("database.getCities", params)
        if response and response.get("response"):
            cities = response["response"].get("items", [])
            if cities:
                return cities[0]["id"]
        return None

    def get_top_photos(self, user_id: int, count: int = 3) -> List[Dict]:
        """Получаем топ 3 фото пользователя по лайкам"""
        params = {
            "owner_id": user_id,
            "album_id": "profile",
            "extended": 1,
            "photo_sizes": 1,
            "count": 25
        }
        response = self._request("photos.get", params)

        photos = []
        if response and response.get("response"):
            items = response["response"].get("items", [])
            items.sort(key=lambda x: x.get("likes", {}).get("count", 0), reverse=True)

            for photo in items[:count]:
                sizes = photo.get("sizes", [])
                if not sizes:
                    continue

                max_size = max(sizes, key=lambda s: s.get("height", 0) * s.get("width", 0))
                photos.append({
                    "photo_url": max_size["url"],
                    "likes": photo.get("likes", {}).get("count", 0),
                    "photo_vk_id": f"photo{user_id}_{photo['id']}"
                })
        return photos