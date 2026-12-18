from dotenv import load_dotenv
from sqlalchemy import create_engine
import logging
import os

load_dotenv()

gis_host = os.getenv("GIS_DB_HOST")
gis_dbname = os.getenv("GIS_DB_NAME")
gis_user = os.getenv("GIS_DB_USER")
gis_password = os.getenv("GIS_DB_PASSWORD")
gis_port = os.getenv("GIS_DB_PORT")

log = logging.getLogger(__name__)

_gis_engine = None
_app_engine = None

app_host = os.getenv("DB_HOST")
app_dbname = os.getenv("DB_NAME")
app_user = os.getenv("DB_USER")
app_password = os.getenv("DB_PASS")
app_port = os.getenv("DB_PORT")


def get_gis_engine():
    global _gis_engine
    if _gis_engine is None:
        _gis_engine = create_engine(
            f"postgresql://{gis_user}:{gis_password}@{gis_host}:{gis_port}/{gis_dbname}",
            connect_args={"connect_timeout": 10},
        )
    return _gis_engine


def get_app_engine():
    global _app_engine
    if _app_engine is None:
        _app_engine = create_engine(
            f"postgresql://{app_user}:{app_password}@{app_host}:{app_port}/{app_dbname}",
            connect_args={"connect_timeout": 10},
        )
    return _app_engine
