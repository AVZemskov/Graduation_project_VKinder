from config import Config
from vk_api_client import VKApiClient
import db
from bot import VKinderBot


def main():
    vk_client = VKApiClient(Config.VK_USER_TOKEN)

    bot = VKinderBot(Config.VK_GROUP_TOKEN, vk_client, db)
    bot.run()


if __name__ == "__main__":
    main()