"""Aşama: project — her hesapta projeyi bulur/oluşturur ve URL'sini kaydeder."""
import config
from stages import select_accounts

NAME = "project"


def accounts():
    return select_accounts(NAME)


def task_for(acc: dict) -> dict:
    return {"type": "project", "project_name": config.HEDEF_PROJE}


def url_for(acc: dict) -> str:
    return config.FLOW_URL
