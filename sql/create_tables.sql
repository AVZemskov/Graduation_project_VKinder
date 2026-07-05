
-- Пользователи
CREATE TABLE IF NOT EXISTS users(
userID SERIAL PRIMARY KEY,
vk_id BIGINT UNIQUE NOT NULL,
user_name VARCHAR(100) NOT NULL,
user_last VARCHAR(100) NOT NULL,
age INT,
gender SMALLINT,
city VARCHAR(100) NULL,
profile_link VARCHAR(500)
);

-- Галерея фотографий
CREATE TABLE IF NOT EXISTS user_photo(
user_photoID SERIAL PRIMARY KEY,
userID INT REFERENCES users(userID) ON DELETE CASCADE,
photo_url TEXT,
photo_likes_count INT,
photo_vk_id VARCHAR(100)
);

-- Избранные
CREATE TABLE IF NOT EXISTS favorites(
favoritesID SERIAL PRIMARY KEY,
user_id INT REFERENCES users(userID) ON DELETE CASCADE,
favorites_user_id INT REFERENCES users(userID) ON DELETE CASCADE,
added_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
UNIQUE(user_id, favorites_user_id)
);

-- Чёрный список
CREATE TABLE IF NOT EXISTS blacklist(
    blacklistID SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(userID) ON DELETE CASCADE,
    blocked_user_id INT REFERENCES users(userID) ON DELETE CASCADE,
    blocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, blocked_user_id)
);

-- Индексы для скорости
CREATE INDEX IF NOT EXISTS idx_users_vk_id ON users(vk_id);
CREATE INDEX IF NOT EXISTS idx_users_city_gender ON users(city, gender);