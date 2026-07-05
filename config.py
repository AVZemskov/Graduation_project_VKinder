import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    VK_USER_TOKEN = os.getenv("VK_USER_TOKEN")
    VK_GROUP_TOKEN = os.getenv("VK_GROUP_TOKEN")