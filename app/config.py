import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    NOCOBD_SERVER = os.getenv("NOCOBD_SERVER")
    NOCOBD_API_TOKEN = os.getenv("NOCOBD_API_TOKEN")

    BUFFER_1C_TABLE_ID = os.getenv("BUFFER_1C_TABLE_ID")
    DATA_1C_TABLE_ID = os.getenv("DATA_1C_TABLE_ID")
    PIVOT_TABLE_ID = os.getenv("PIVOT_TABLE_ID")

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")