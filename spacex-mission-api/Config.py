"""
Config.py

All environment-level settings loaded from .env file.
"""

import os
from dotenv import load_dotenv

load_dotenv()

#  PostgreSQL 
DB_USER     = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = os.getenv("DB_PORT", "5432")
DB_NAME     = os.getenv("DB_NAME", "mission_tasks")

DATABASE_URL = (
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

#  Redis 
REDIS_HOST     = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT     = int(os.getenv("REDIS_PORT", 6379))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)
REDIS_DB       = int(os.getenv("REDIS_DB", 0))

# SpaceX API
SPACEX_BASE_URL  = os.getenv("SPACEX_BASE_URL", "https://api.spacexdata.com/v3")
SPACEX_CACHE_TTL = int(os.getenv("SPACEX_CACHE_TTL", 300))