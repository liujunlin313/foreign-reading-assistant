import hashlib
import json


def location_key(kind, material_id, version, section, block, start, end):
    identity = json.dumps([kind, material_id, version, section, block, start, end],
                          ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(identity.encode()).hexdigest()


def shadow_level(lookups, encounters):
    if encounters >= 15:
        return 0
    level = sum(lookups >= threshold for threshold in (3, 5, 10))
    return max(0, level - int(encounters >= 5))
