"""生成查词位置标识，并由查词次数和后续接触次数计算提示色深度。"""

import hashlib
import json


def location_key(kind, material_id, version, section, block, start, end):
    identity = json.dumps([kind, material_id, version, section, block, start, end],
                          ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(identity.encode()).hexdigest()


def shadow_level(lookups, encounters):
    """由查词次数定初始色阶，再按之后读到且未重查的不同原文位置数减淡。"""
    if encounters >= 15:
        return 0
    level = sum(lookups >= threshold for threshold in (3, 5, 10))
    return max(0, level - int(encounters >= 5))
