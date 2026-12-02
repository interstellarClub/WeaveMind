from enum import StrEnum


class PrivacyLevel(StrEnum):
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


def most_restrictive(*levels: PrivacyLevel) -> PrivacyLevel:
    rank = {
        PrivacyLevel.L0: 0,
        PrivacyLevel.L1: 1,
        PrivacyLevel.L2: 2,
        PrivacyLevel.L3: 3,
    }
    return max(levels, key=lambda level: rank[level])
