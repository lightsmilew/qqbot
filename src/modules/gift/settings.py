# -*- coding: utf-8 -*-
"""礼包模块开关（由 config 提供，供机器人使用）"""

from config import GIFT_MODULE_ENABLED, GIFT_BOT_COMMANDS_ENABLED, GIFT_AUTO_CLAIM_ENABLED


def gift_bot_available() -> bool:
    """QQ 侧 /gift 指令是否可用"""
    return bool(GIFT_MODULE_ENABLED and GIFT_BOT_COMMANDS_ENABLED)


def gift_auto_claim_available() -> bool:
    """是否启用每日定时自动领取全部绑定"""
    return bool(GIFT_MODULE_ENABLED and GIFT_AUTO_CLAIM_ENABLED)
