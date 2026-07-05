import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import random
import time
import traceback
from typing import Dict, Optional


class VKinderBot:
    def __init__(self, group_token: str, vk_api_client, db_module):
        self.group_token = group_token
        self.vk = vk_api.VkApi(token=group_token)
        self.longpoll = VkBotLongPoll(self.vk, self._get_group_id())
        self.vk_api_client = vk_api_client
        self.db = db_module
        self.search_cache = {}
        self.current_candidate_index = {}

    def _get_group_id(self):
        """Получает ID группы"""
        try:
            response = self.vk.method("groups.getById")
            if isinstance(response, list) and len(response) > 0:
                return response[0]["id"]
            elif isinstance(response, dict) and "groups" in response:
                return response["groups"][0]["id"]
            else:
                raise Exception("Не удалось получить ID группы")
        except Exception as e:
            print(f" Ошибка получения ID группы: {e}")
            raise

    def _send_message(self, user_id: int, message: str, keyboard=None, attachment=None):
        """Отправляет сообщение пользователю"""
        try:
            params = {
                "user_id": user_id,
                "message": message,
                "random_id": random.randint(1, 2 ** 31)
            }
            if keyboard:
                params["keyboard"] = keyboard.get_keyboard()
            if attachment:
                params["attachment"] = attachment
            self.vk.method("messages.send", params)
        except Exception as e:
            print(f"❌ Ошибка отправки сообщения: {e}")

    def _get_main_keyboard(self):
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button("🔍 Найти", color=VkKeyboardColor.POSITIVE)
        keyboard.add_button("⭐ Избранные", color=VkKeyboardColor.PRIMARY)
        keyboard.add_line()
        keyboard.add_button("🚫 Чёрный список", color=VkKeyboardColor.SECONDARY)
        return keyboard

    def _get_action_keyboard(self):
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button("👍 В избранное", color=VkKeyboardColor.POSITIVE)
        keyboard.add_button("🚫 В чёрный список", color=VkKeyboardColor.NEGATIVE)
        keyboard.add_line()
        keyboard.add_button("➡️ Следующий", color=VkKeyboardColor.PRIMARY)
        keyboard.add_button("🏠 Главное меню", color=VkKeyboardColor.SECONDARY)
        return keyboard

    def _format_candidate_message(self, candidate: Dict, photos: list) -> tuple:
        message = f"{candidate['name']} {candidate['last_name']}\n"
        message += f"Ссылка: {candidate['profile_link']}\n"
        message += f"Город: {candidate.get('city', 'Не указан')}"
        attachment = ",".join([photo["photo_vk_id"] for photo in photos[:3]])
        return message, attachment

    def start_search(self, user_id: int, user_info: Dict):
        try:
            self._send_message(user_id, "🔍 Ищу подходящих кандидатов...", self._get_main_keyboard())

            candidates = self.vk_api_client.search_users(
                age=user_info.get("age") or 25,
                gender=user_info.get("gender", 0),
                city=user_info.get("city", "")
            )

            filtered = []
            for cand in candidates:
                if cand["vk_id"] == user_id:
                    continue
                if self.db.is_in_blacklist(user_id, cand["vk_id"]):
                    continue
                filtered.append(cand)

            if not filtered:
                self._send_message(user_id, "😔 Не найдено подходящих кандидатов. Попробуйте позже.",
                                   self._get_main_keyboard())
                return

            self.search_cache[user_id] = filtered
            self.current_candidate_index[user_id] = 0
            self._show_candidate(user_id)
        except Exception as e:
            print(f"❌ Ошибка в start_search: {e}")
            traceback.print_exc()
            self._send_message(user_id, "⚠️ Произошла ошибка при поиске.", self._get_main_keyboard())

    def _show_candidate(self, user_id: int):
        try:
            if user_id not in self.search_cache:
                self._send_message(user_id, "Начните новый поиск кнопкой 'Найти'", self._get_main_keyboard())
                return

            candidates = self.search_cache[user_id]
            index = self.current_candidate_index.get(user_id, 0)

            while index < len(candidates):
                candidate = candidates[index]
                self.current_candidate_index[user_id] = index

                photos = self.vk_api_client.get_top_photos(candidate["vk_id"])

                if photos:
                    self.db.save_user_photos(candidate["vk_id"], photos)
                    message, attachment = self._format_candidate_message(candidate, photos)
                    self._send_message(user_id, message, self._get_action_keyboard(), attachment)
                    return

                index += 1

            self._send_message(user_id, "🏁 Подходящие кандидаты закончились! Начните новый поиск.",
                               self._get_main_keyboard())
        except Exception as e:
            print(f"❌ Ошибка в _show_candidate: {e}")
            traceback.print_exc()

    def next_candidate(self, user_id: int):
        try:
            if user_id in self.current_candidate_index:
                self.current_candidate_index[user_id] += 1
            self._show_candidate(user_id)
        except Exception as e:
            print(f"❌ Ошибка в next_candidate: {e}")

    def add_to_favorites(self, user_id: int):
        try:
            if user_id not in self.search_cache:
                self._send_message(user_id, "Начните поиск, чтобы добавлять в избранное", self._get_main_keyboard())
                return

            candidates = self.search_cache[user_id]
            index = self.current_candidate_index.get(user_id, 0)

            if index < len(candidates):
                candidate = candidates[index]
                result = self.db.add_to_favorites(
                    user_id,
                    candidate["vk_id"],
                    candidate.get("name", ""),
                    candidate.get("last_name", ""),
                    candidate.get("city", "")
                )
                if result:
                    self._send_message(user_id, f"✅ {candidate['name']} добавлен в избранное!",
                                       self._get_action_keyboard())
                else:
                    favorites = self.db.get_favorites(user_id)
                    vk_ids_in_fav = [f['vk_id'] for f in favorites]
                    if candidate["vk_id"] in vk_ids_in_fav:
                        self._send_message(user_id, "⚠️ Этот пользователь уже в избранном",
                                           self._get_action_keyboard())
                    else:
                        self._send_message(user_id, "⚠️ Не удалось добавить в избранное",
                                           self._get_action_keyboard())
        except Exception as e:
            print(f"❌ Ошибка в add_to_favorites: {e}")
            traceback.print_exc()

    def add_to_blacklist(self, user_id: int):
        try:
            if user_id not in self.search_cache:
                self._send_message(user_id, "Начните поиск, чтобы добавлять в чёрный список",
                                   self._get_main_keyboard())
                return

            candidates = self.search_cache[user_id]
            index = self.current_candidate_index.get(user_id, 0)

            if index < len(candidates):
                candidate = candidates[index]
                result = self.db.add_to_blacklist(
                    user_id,
                    candidate["vk_id"],
                    candidate.get("name", ""),
                    candidate.get("last_name", ""),
                    candidate.get("city", "")
                )
                if result:
                    self._send_message(user_id, f"🚫 {candidate['name']} добавлен в чёрный список",
                                       self._get_action_keyboard())
                    self.next_candidate(user_id)
                else:
                    is_blocked = self.db.is_in_blacklist(user_id, candidate["vk_id"])
                    if is_blocked:
                        self._send_message(user_id, "⚠️ Этот пользователь уже в чёрном списке",
                                           self._get_action_keyboard())
                    else:
                        self._send_message(user_id, "⚠️ Не удалось добавить в чёрный список",
                                           self._get_action_keyboard())
        except Exception as e:
            print(f"❌ Ошибка в add_to_blacklist: {e}")
            traceback.print_exc()

    def show_favorites(self, user_id: int):
        try:
            favorites = self.db.get_favorites(user_id)

            if not favorites:
                self._send_message(user_id, "⭐ У вас пока нет избранных", self._get_main_keyboard())
                return

            message = "⭐ Ваши избранные:\n\n"
            for fav in favorites:
                message += f"• {fav['user_name']} {fav['user_last']}\n"
                message += f"  {fav['profile_link']}\n\n"

            self._send_message(user_id, message, self._get_main_keyboard())
        except Exception as e:
            print(f"❌ Ошибка в show_favorites: {e}")
            traceback.print_exc()
            self._send_message(user_id, "⚠️ Произошла ошибка при получении списка избранных.",
                               self._get_main_keyboard())

    def show_blacklist(self, user_id: int):
        """Показывает чёрный список"""
        try:
            blacklist = self.db.get_blacklist(user_id)

            if not blacklist:
                self._send_message(user_id, "🚫 Ваш чёрный список пуст", self._get_main_keyboard())
                return

            message = "🚫 Ваш чёрный список:\n\n"
            for blocked in blacklist:
                message += f"• {blocked['user_name']} {blocked['user_last']}\n"
                message += f"  {blocked['profile_link']}\n\n"

            self._send_message(user_id, message, self._get_blacklist_keyboard())
        except Exception as e:
            print(f"❌ Ошибка в show_blacklist: {e}")
            traceback.print_exc()
            self._send_message(user_id, "⚠️ Произошла ошибка при получении чёрного списка.",
                               self._get_main_keyboard())

    def _get_blacklist_keyboard(self):
        """Клавиатура для чёрного списка"""
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button("🏠 Главное меню", color=VkKeyboardColor.SECONDARY)
        return keyboard

    def run(self):
        """Запуск бота с автопереподключением"""
        print("🤖 Бот запущен и ждёт сообщений...")

        while True:
            try:
                for event in self.longpoll.listen():
                    try:
                        if event.type == VkBotEventType.MESSAGE_NEW:
                            user_id = event.obj.message["from_id"]
                            text = event.obj.message.get("text", "").lower().strip()

                            payload = event.obj.message.get("payload")
                            if payload:
                                import json
                                try:
                                    payload_data = json.loads(payload)
                                    if "command" in payload_data:
                                        text = payload_data["command"].lower().strip()
                                except:
                                    pass

                            print(f"💬 От пользователя {user_id}: текст='{text}', repr={repr(text)}, payload={payload}")

                            if "найти" in text:
                                print(f"🔍 Нажата кнопка 'Найти' пользователем {user_id}")

                                try:
                                    user_info = self.vk_api_client.get_user_info(user_id)
                                    print(f"📋 user_info = {user_info}")
                                except Exception as e:
                                    print(f"❌ Ошибка get_user_info: {e}")
                                    traceback.print_exc()
                                    user_info = None

                                if not user_info:
                                    print("⚠️ user_info пустой, отправляем ошибку")
                                    self._send_message(user_id, "❌ Не удалось получить информацию о вас.",
                                                       self._get_main_keyboard())
                                    continue

                                try:
                                    print(f"📝 Вызываем add_user с аргументами: vk_id={user_info['vk_id']}, name={user_info['name']}, last={user_info['last_name']}, age={user_info.get('age')}, gender={user_info.get('gender', 0)}, city={user_info.get('city', '')}")
                                    self.db.add_user(
                                        user_info["vk_id"],
                                        user_info["name"],
                                        user_info["last_name"],
                                        user_info.get("age"),
                                        user_info.get("gender", 0),
                                        user_info.get("city", "")
                                    )
                                    print(f"✅ Пользователь {user_id} зарегистрирован в БД")
                                except Exception as e:
                                    print(f"❌ Ошибка регистрации в БД: {e}")
                                    traceback.print_exc()

                                try:
                                    print(f"🔎 Запускаем start_search...")
                                    self.start_search(user_id, user_info)
                                    print(f"✅ start_search завершён")
                                except Exception as e:
                                    print(f"❌ Ошибка в start_search: {e}")
                                    traceback.print_exc()

                            elif "избранные" in text:
                                self.show_favorites(user_id)

                            elif "в избранное" in text:
                                self.add_to_favorites(user_id)


                            elif "чёрный список" in text or "черный список" in text:
                                if "в " in text:
                                    self.add_to_blacklist(user_id)
                                else:
                                    self.show_blacklist(user_id)

                            elif "следующий" in text:
                                self.next_candidate(user_id)

                            elif "главное меню" in text or "меню" in text:
                                self._send_message(user_id, " Главное меню", self._get_main_keyboard())

                            else:
                                self._send_message(
                                    user_id,
                                    "👋 Привет! Я бот для знакомств ВКонтакте.\n\n"
                                    "🔍 Нажми 'Найти', чтобы начать поиск\n"
                                    "⭐ Нажми 'Избранные', чтобы посмотреть сохранённых людей\n"
                                    "🚫 Нажми 'Чёрный список' для управления чёрным списком",
                                    self._get_main_keyboard()
                                )

                    except Exception as e:
                        print(f"❌ Ошибка в обработке события: {e}")
                        traceback.print_exc()

            except Exception as e:
                print(f" Соединение разорвано: {e}")
                print("🔄 Переподключение через 5 секунд...")
                time.sleep(5)
                try:
                    self.longpoll = VkBotLongPoll(self.vk, self._get_group_id())
                except Exception as e2:
                    print(f"❌ Ошибка переподключения: {e2}")
                    time.sleep(10)

