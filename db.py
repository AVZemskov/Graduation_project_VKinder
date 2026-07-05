import os
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from typing import List, Dict, Optional

load_dotenv()


def get_connection():
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost").strip(),
        dbname=os.getenv("DB_NAME", "vkinder_bot").strip().lower(),
        user=os.getenv("DB_USER", "postgres").strip(),
        password=os.getenv("DB_PASS", "").strip(),
        port=str(os.getenv("DB_PORT", "5432")).strip(),
        client_encoding='UTF8'
    )
    return conn


def add_user(vk_id: int, user_name: str, user_last: str, age: int, gender: int, city: str) -> None:
    """Регистрируем пользователя или обновляем его данные."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            profile_link = f"https://vk.com/id{vk_id}"
            cur.execute("""
                INSERT INTO users (vk_id, user_name, user_last, age, gender, city, profile_link)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (vk_id) DO UPDATE SET
                    user_name = EXCLUDED.user_name,
                    user_last = EXCLUDED.user_last,
                    age = EXCLUDED.age,
                    gender = EXCLUDED.gender,
                    city = EXCLUDED.city,
                    profile_link = EXCLUDED.profile_link;
            """, (vk_id, user_name, user_last, age, gender, city, profile_link))
            conn.commit()
    finally:
        conn.close()


def get_user_by_vk_id(vk_id: int) -> Optional[dict]:
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM users WHERE vk_id = %s;", (vk_id,))
            return cur.fetchone()
    finally:
        conn.close()


def add_to_favorites(user_vk_id: int, favorite_vk_id: int, favorite_name: str = "", favorite_last: str = "", favorite_city: str = "") -> bool:
    """Добавляем пользователя в избранное. Автоматически добавляет кандидата в users, если его нет."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (user_vk_id,))
            user_result = cur.fetchone()
            if not user_result:
                print(f"❌ Пользователь {user_vk_id} не найден в БД")
                return False
            user_id = user_result[0]

            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (favorite_vk_id,))
            fav_result = cur.fetchone()

            if not fav_result:
                print(f"📝 Кандидат {favorite_vk_id} не в БД, добавляем...")
                profile_link = f"https://vk.com/id{favorite_vk_id}"
                cur.execute("""
                    INSERT INTO users (vk_id, user_name, user_last, age, gender, city, profile_link)
                    VALUES (%s, %s, %s, NULL, NULL, %s, %s)
                    RETURNING userID
                """, (favorite_vk_id, favorite_name, favorite_last, favorite_city, profile_link))
                favorite_id = cur.fetchone()[0]
            else:
                favorite_id = fav_result[0]

            cur.execute("""
                SELECT 1 FROM favorites WHERE user_id = %s AND favorites_user_id = %s
            """, (user_id, favorite_id))
            if cur.fetchone():
                print(f"ℹ️ Пользователь {favorite_vk_id} уже в избранном")
                return False

            cur.execute("""
                INSERT INTO favorites (user_id, favorites_user_id) 
                VALUES (%s, %s)
            """, (user_id, favorite_id))
            conn.commit()
            print(f"✅ Добавлен в избранное: user_id={user_id}, favorite_id={favorite_id}")
            return True
    except Exception as e:
        conn.rollback()
        print(f"❌ Ошибка add_to_favorites: {e}")
        return False
    finally:
        conn.close()


def save_user_photos(user_vk_id: int, photos: List[Dict]) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (user_vk_id,))
            user_result = cur.fetchone()
            if not user_result:
                return

            user_id = user_result[0]

            cur.execute("DELETE FROM user_photo WHERE userID = %s", (user_id,))

            for photo in photos:
                cur.execute("""
                    INSERT INTO user_photo (userID, photo_url, photo_likes_count, photo_vk_id)
                    VALUES (%s, %s, %s, %s)
                """, (user_id, photo["photo_url"], photo["likes"], photo["photo_vk_id"]))
            conn.commit()
    finally:
        conn.close()


def get_favorites(user_vk_id: int) -> List[Dict]:
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT u.vk_id, u.user_name, u.user_last, u.profile_link
                FROM favorites f
                JOIN users u ON f.favorites_user_id = u.userID
                JOIN users current ON f.user_id = current.userID
                WHERE current.vk_id = %s
                ORDER BY f.added_at DESC
            """, (user_vk_id,))
            return cur.fetchall()
    finally:
        conn.close()


def is_in_blacklist(user_vk_id: int, candidate_vk_id: int) -> bool:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 1 FROM blacklist b
                JOIN users u1 ON b.user_id = u1.userID
                JOIN users u2 ON b.blocked_user_id = u2.userID
                WHERE u1.vk_id = %s AND u2.vk_id = %s
            """, (user_vk_id, candidate_vk_id))
            return cur.fetchone() is not None
    finally:
        conn.close()


def add_to_blacklist(user_vk_id: int, blocked_vk_id: int, blocked_name: str = "", blocked_last: str = "", blocked_city: str = "") -> bool:
    """Добавляем пользователя в черный список. Автоматически добавляет в users, если его нет."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (user_vk_id,))
            user_result = cur.fetchone()
            if not user_result:
                print(f"❌ Пользователь {user_vk_id} не найден в БД")
                return False
            user_id = user_result[0]

            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (blocked_vk_id,))
            blocked_result = cur.fetchone()

            if not blocked_result:
                print(f"📝 Кандидат {blocked_vk_id} не в БД, добавляем...")
                profile_link = f"https://vk.com/id{blocked_vk_id}"
                cur.execute("""
                    INSERT INTO users (vk_id, user_name, user_last, age, gender, city, profile_link)
                    VALUES (%s, %s, %s, NULL, NULL, %s, %s)
                    RETURNING userID
                """, (blocked_vk_id, blocked_name, blocked_last, blocked_city, profile_link))
                blocked_id = cur.fetchone()[0]
            else:
                blocked_id = blocked_result[0]

            cur.execute("""
                SELECT 1 FROM blacklist WHERE user_id = %s AND blocked_user_id = %s
            """, (user_id, blocked_id))
            if cur.fetchone():
                print(f"ℹ️ Пользователь {blocked_vk_id} уже в чёрном списке")
                return False  # Уже в ЧС

            cur.execute("""
                INSERT INTO blacklist (user_id, blocked_user_id)
                VALUES (%s, %s)
            """, (user_id, blocked_id))
            conn.commit()
            print(f"✅ Добавлен в ЧС: user_id={user_id}, blocked_id={blocked_id}")
            return True
    except Exception as e:
        conn.rollback()
        print(f"❌ Ошибка add_to_blacklist: {e}")
        return False
    finally:
        conn.close()


def get_blacklist(user_vk_id: int) -> List[Dict]:
    """Получаем список чёрного списка пользователя"""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT u.vk_id, u.user_name, u.user_last, u.profile_link, b.blocked_at
                FROM blacklist b
                JOIN users u ON b.blocked_user_id = u.userID
                JOIN users current ON b.user_id = current.userID
                WHERE current.vk_id = %s
                ORDER BY b.blocked_at DESC
            """, (user_vk_id,))
            return cur.fetchall()
    finally:
        conn.close()


def remove_from_blacklist(user_vk_id: int, blocked_vk_id: int) -> bool:
    """Удаляем пользователя из чёрного списка"""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (user_vk_id,))
            user_result = cur.fetchone()

            cur.execute("SELECT userID FROM users WHERE vk_id = %s", (blocked_vk_id,))
            blocked_result = cur.fetchone()

            if not user_result or not blocked_result:
                return False

            cur.execute("""
                DELETE FROM blacklist 
                WHERE user_id = %s AND blocked_user_id = %s
            """, (user_result[0], blocked_result[0]))
            conn.commit()
            return cur.rowcount > 0
    finally:
        conn.close()


