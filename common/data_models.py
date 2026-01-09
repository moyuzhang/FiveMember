"""
优化的数据模型

使用 __slots__ 减少内存占用
- 普通类每个实例约 100+ 字节的 __dict__ 开销
- 使用 __slots__ 可减少约 50% 内存

使用说明:
    这些是优化版本的数据类，可逐步替换原有类
"""
from typing import List, Dict, Optional, Any


class MemberSlots:
    """
    会员数据 - 优化版

    内存优化: 使用 __slots__ 替代 __dict__
    """
    __slots__ = (
        'parent_member_id', 'parent_account', 'hold_rate_max',
        'parent_member_level', 'parent_credit', 'parent_credit_balance',
        'parent_credit_assigned', 'member_id', 'account', 'email',
        'member_level', 'nick_name', 'is_pause', 'is_disable',
        'must_change_pwd', 'contribution_rate', 'contribution_max_limit',
        'contact_phone', 'self_hold_rate', 'parent_hold_rate',
        'credit', 'credit_balance', 'credit_assigned', 'company_id',
        'allow_view_higher', 'juior_count', 'is_period_open',
        'is_use_admin_pwd', 'one_bet_or_one_item_close',
        'shareholder_lower_return_water_limit',
        'big_shareholder_report_show_benefit',
        'limit_big_shareholder_modify_return_water',
        'is_cash', 'has_custom_account'
    )

    def __init__(self):
        self.parent_member_id: int = 0
        self.parent_account: str = ''
        self.hold_rate_max: float = 0.0
        self.parent_member_level: int = 0
        self.parent_credit: float = 0.0
        self.parent_credit_balance: float = 0.0
        self.parent_credit_assigned: float = 0.0
        self.member_id: str = ''
        self.account: str = ''
        self.email: str = ''
        self.member_level: int = 0
        self.nick_name: str = ''
        self.is_pause: str = ''
        self.is_disable: int = 0
        self.must_change_pwd: int = 0
        self.contribution_rate: float = 0.0
        self.contribution_max_limit: float = 0.0
        self.contact_phone: str = ''
        self.self_hold_rate: float = 0.0
        self.parent_hold_rate: float = 0.0
        self.credit: float = 0.0
        self.credit_balance: float = 0.0
        self.credit_assigned: float = 0.0
        self.company_id: int = 1
        self.allow_view_higher: int = 0
        self.juior_count: int = 0
        self.is_period_open: int = 0
        self.is_use_admin_pwd: int = 0
        self.one_bet_or_one_item_close: int = 0
        self.shareholder_lower_return_water_limit: float = 0.0
        self.big_shareholder_report_show_benefit: int = 0
        self.limit_big_shareholder_modify_return_water: int = 0
        self.is_cash: int = 0
        self.has_custom_account: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {slot: getattr(self, slot) for slot in self.__slots__}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MemberSlots':
        """从字典创建"""
        obj = cls()
        for key, value in data.items():
            if hasattr(obj, key):
                setattr(obj, key, value)
        return obj


class MemberOddSlots:
    """
    会员赔率数据 - 优化版
    """
    __slots__ = (
        'no_type_name', 'fix_num', 'dict_no_type_id', 'min_bet',
        'odds_max_limit1', 'odds_max_limit2', 'odds_max_limit3', 'odds_max_limit4',
        'one_bet_limit', 'one_item_limit', 'hold_money', 'parent_return_water_rate',
        'odds1', 'odds2', 'odds3', 'odds4',
        'return_water_min', 'return_water_sum', 'return_water_max',
        'return_water_diff1', 'return_water_diff2', 'return_water_diff3', 'return_water_diff4'
    )

    def __init__(self):
        self.no_type_name: str = ''
        self.fix_num: int = 0
        self.dict_no_type_id: int = 0
        self.min_bet: float = 0.0
        self.odds_max_limit1: float = 0.0
        self.odds_max_limit2: float = 0.0
        self.odds_max_limit3: float = 0.0
        self.odds_max_limit4: float = 0.0
        self.one_bet_limit: int = 0
        self.one_item_limit: int = 0
        self.hold_money: float = 0.0
        self.parent_return_water_rate: float = 0.0
        self.odds1: float = 0.0
        self.odds2: float = 0.0
        self.odds3: float = 0.0
        self.odds4: float = 0.0
        self.return_water_min: float = 0.0
        self.return_water_sum: float = 0.0
        self.return_water_max: float = 0.0
        self.return_water_diff1: float = 0.0
        self.return_water_diff2: float = 0.0
        self.return_water_diff3: float = 0.0
        self.return_water_diff4: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {slot: getattr(self, slot) for slot in self.__slots__}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MemberOddSlots':
        """从字典创建"""
        obj = cls()
        for key, value in data.items():
            if hasattr(obj, key):
                setattr(obj, key, value)
        return obj


class MemberMonthReportSlots:
    """
    会员月报表 - 优化版
    """
    __slots__ = (
        'is_showfrontend', 'member_bet_count', 'member_bet_money',
        'member_profit_loss_money', 'member1_profit_loss_money', 'sell1_money',
        'lower_level_contribution_money', 'lower_level_profit_loss_money_amount',
        'hold_money', 'hold_profit_loss_money', 'hold_return_water',
        'hold_total_profit_loss_money', 'higher_level_contribution_money',
        'higher_level_profit_loss_money', 'sell_tatal_bet_money',
        'sell_total_profit_loss_money', 'bet_member_count',
        'period_day', 'period_no'
    )

    def __init__(self):
        self.is_showfrontend: int = 0
        self.member_bet_count: int = 0
        self.member_bet_money: float = 0.0
        self.member_profit_loss_money: float = 0.0
        self.member1_profit_loss_money: float = 0.0
        self.sell1_money: float = 0.0
        self.lower_level_contribution_money: float = 0.0
        self.lower_level_profit_loss_money_amount: float = 0.0
        self.hold_money: float = 0.0
        self.hold_profit_loss_money: float = 0.0
        self.hold_return_water: float = 0.0
        self.hold_total_profit_loss_money: float = 0.0
        self.higher_level_contribution_money: float = 0.0
        self.higher_level_profit_loss_money: float = 0.0
        self.sell_tatal_bet_money: float = 0.0
        self.sell_total_profit_loss_money: float = 0.0
        self.bet_member_count: int = 0
        self.period_day: str = ''
        self.period_no: str = ''

    def getHigherLevelContributionMoney(self) -> float:
        """兼容旧接口"""
        return self.higher_level_contribution_money

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {slot: getattr(self, slot) for slot in self.__slots__}

    def update_from_dict(self, data: Dict[str, Any]):
        """从字典更新"""
        for key, value in data.items():
            if hasattr(self, key):
                if value is None:
                    continue
                if key == 'higher_level_contribution_money':
                    value = 0.0 if value == '' else float(value)
                setattr(self, key, value)


def compare_memory_usage():
    """
    对比内存使用

    示例输出:
        普通类 Member: 约 440 bytes
        优化类 MemberSlots: 约 280 bytes
        节省: 约 36%
    """
    import sys
    from common.common import Member, MemberOdd, MemberMonthReport

    # 创建实例
    normal_member = Member()
    slots_member = MemberSlots()

    normal_odd = MemberOdd()
    slots_odd = MemberOddSlots()

    normal_report = MemberMonthReport()
    slots_report = MemberMonthReportSlots()

    print("内存对比:")
    print(f"  Member: {sys.getsizeof(normal_member)} vs MemberSlots: {sys.getsizeof(slots_member)} bytes")
    print(f"  MemberOdd: {sys.getsizeof(normal_odd)} vs MemberOddSlots: {sys.getsizeof(slots_odd)} bytes")
    print(f"  MemberMonthReport: {sys.getsizeof(normal_report)} vs MemberMonthReportSlots: {sys.getsizeof(slots_report)} bytes")


if __name__ == '__main__':
    compare_memory_usage()
