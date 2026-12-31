import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


def _clean(v):
    """Float noise (0.029999999329447743 type) ko saaf karo — config
    file/dashboard me clean values dikhein."""
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


def save_config(d):
    with open(CONFIG_PATH, "w") as f:
        json.dump(_clean(d), f, indent=2)
