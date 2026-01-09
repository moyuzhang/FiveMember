import json

from data import TestData
from utils import Util


class Member:
    def __init__(self, parent=None):
        self.parent_member_id: int = 0
        self.parent_account: str = ''
        self.hold_rate_max: float = 0.00000  #总成数
        self.parent_member_level: int = 0
        self.parent_credit: float = 0.00000
        self.parent_credit_balance: float = 0.00000
        self.parent_credit_assigned: float = 0.00000
        self.member_id: str = ''
        self.account: str = ''
        self.email: str = ''
        self.member_level: int = 0
        self.nick_name: str = ''
        self.is_pause: str = ''
        self.is_disable: int = 0
        self.must_change_pwd: int = 0
        self.contribution_rate: float = 0.00000
        self.contribution_max_limit: float = 0.00000
        self.contact_phone: str = ''
        self.self_hold_rate: float = 0.00000   #自己吃
        self.parent_hold_rate: float = 0.00000 #上级吃
        self.credit: float = 0.00000
        self.credit_balance: float = 0.00000
        self.credit_assigned: float = 0.00000
        self.company_id: int = 1
        self.allow_view_higher: int = 0
        self.juior_count: int = 0
        self.is_period_open: int = 0
        self.is_use_admin_pwd: int = 0
        self.one_bet_or_one_item_close: int = 0
        self.shareholder_lower_return_water_limit: float = 0.00000
        self.big_shareholder_report_show_benefit: int = 0
        self.limit_big_shareholder_modify_return_water: int = 0
        self.is_cash: int = 0
        self.has_custom_account: int = 0
    def toJson(self) -> dict:
        return {
            "parent_member_id": self.parent_member_id,
            "parent_account": self.parent_account,
            "hold_rate_max": self.hold_rate_max,
            "parent_member_level": self.parent_member_level,
            "parent_credit": self.parent_credit,
            "parent_credit_balance": self.parent_credit_balance,
            "parent_credit_assigned": self.parent_credit_assigned,
            "member_id": self.member_id,
            "account": self.account,
            "email": self.email,
            "member_level": self.member_level,
            "nick_name": self.nick_name,
            "is_pause": self.is_pause,
            "is_disable": self.is_disable,
            "must_change_pwd": self.must_change_pwd,
            "contribution_rate": self.contribution_rate,
            "contribution_max_limit": self.contribution_max_limit,
            "contact_phone": self.contact_phone,
            "self_hold_rate": self.self_hold_rate,
            "parent_hold_rate": self.parent_hold_rate,
            "credit": self.credit,
            "credit_balance": self.credit_balance,
            "credit_assigned": self.credit_assigned,
            "company_id": self.company_id,
            "allow_view_higher": self.allow_view_higher,
            "juior_count": self.juior_count,
            "is_period_open": self.is_period_open,
            "is_use_admin_pwd": self.is_use_admin_pwd,
            "one_bet_or_one_item_close": self.one_bet_or_one_item_close,
            "shareholder_lower_return_water_limit": self.shareholder_lower_return_water_limit,
            "big_shareholder_report_show_benefit": self.big_shareholder_report_show_benefit,
            "limit_big_shareholder_modify_return_water": self.limit_big_shareholder_modify_return_water,
            "is_cash": self.is_cash,
            "has_custom_account": self.has_custom_account
        }

class MemberOdd:
    def __init__(self, parent=None):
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


    '''转Json'''

    def toJson(self):
        return {
            "no_type_name": self.no_type_name,
            "fix_num": self.fix_num,
            "dict_no_type_id": self.dict_no_type_id,
            "min_bet": self.min_bet,
            "odds_max_limit1": self.odds_max_limit1,
            "odds_max_limit2": self.odds_max_limit2,
            "odds_max_limit3": self.odds_max_limit3,
            "odds_max_limit4": self.odds_max_limit4,
            "one_bet_limit": self.one_bet_limit,
            "one_item_limit": self.one_item_limit,
            "hold_money": self.hold_money,
            "parent_return_water_rate": self.parent_return_water_rate,
            "odds1": self.odds1,
            "odds2": self.odds2,
            "odds3": self.odds3,
            "odds4": self.odds4,
            "return_water_min": self.return_water_min,
            "return_water_sum": self.return_water_sum,
            "return_water_max": self.return_water_max,
            "return_water_diff1": self.return_water_diff1,
            "return_water_diff2": self.return_water_diff2,
            "return_water_diff3": self.return_water_diff3,
            "return_water_diff4": self.return_water_diff4,
        }

class MemberMonthReport:
    def __init__(self, parent=None):
        self._is_showfrontend: int = 0
        self._member_bet_count: int = 0
        self._member_bet_money: float = 0.0
        self._member_profit_loss_money: float = 0.0
        self._member1_profit_loss_money: float = 0.0
        self._sell1_money: float = 0.0
        self._lower_level_contribution_money: float = 0.0
        self._lower_level_profit_loss_money_amount: float = 0.0
        self._hold_money: float = 0.0
        self._hold_profit_loss_money: float = 0.0
        self._hold_return_water: float = 0.0
        self._hold_total_profit_loss_money: float = 0.0
        self._higher_level_contribution_money: float = 0.0
        self._higher_level_profit_loss_money: float = 0.0
        self._sell_tatal_bet_money: float = 0.0
        self._sell_total_profit_loss_money: float = 0.0
        self._bet_member_count: int = 0
        self._period_day: str = 0
        self._period_no: str = 0

    def setIsShowfrontend(self, is_showfrontend: int):
        self._is_showfrontend = is_showfrontend
    def setMemberBetCount(self, member_bet_count: int):
        self._member_bet_count = member_bet_count
    def setMemberBetMoney(self, member_bet_money: float):
        self._member_bet_money = member_bet_money
    def setMemberProfitLossMoney(self, member_profit_loss_money: float):
        self._member_profit_loss_money = member_profit_loss_money

    def setMember1ProfitLossMoney(self, member1_profit_loss_money: float):
        self._member1_profit_loss_money = member1_profit_loss_money
    def setSell1Money(self, sell1_money: float):
        self._sell1_money = sell1_money

    def setLowerLevelContributionMoney(self, lower_level_contribution_money: float):
        self._lower_level_contribution_money = lower_level_contribution_money

    def setLowerLevelProfitLossMoneyAmount(self, lower_level_profit_loss_money_amount: float):
        self._lower_level_profit_loss_money_amount = lower_level_profit_loss_money_amount

    def setHoldMoney(self, hold_money: float):
        self._hold_money = hold_money

    def setHoldProfitLossMoney(self, hold_profit_loss_money: float):
        self._hold_profit_loss_money = hold_profit_loss_money

    def setHoldReturnWater(self, hold_return_water: float):
        self._hold_return_water = hold_return_water

    def setHoldTotalProfitLossMoney(self, hold_total_profit_loss_money: float):
        self._hold_total_profit_loss_money = hold_total_profit_loss_money

    def setHigherLevelContributionMoney(self, higher_level_contribution_money: float):
        self._higher_level_contribution_money = higher_level_contribution_money

    def setHigherLevelProfitLossMoney(self, higher_level_profit_loss_money: float):
        self._higher_level_profit_loss_money = higher_level_profit_loss_money

    def setSellTatalBetMoney(self, sell_tatal_bet_money: float):
        self._sell_tatal_bet_money = sell_tatal_bet_money

    def setSellTotalProfitLossMoney(self, sell_total_profit_loss_money: float):
        self._sell_total_profit_loss_money = sell_total_profit_loss_money

    def setBetMemberCount(self, bet_member_count: int):
        self._bet_member_count = bet_member_count

    def setPeriodDay(self, period_day: str):
        self._period_day = period_day

    def setPeriodNo(self, period_no: str):
        self._period_no = period_no

    def getIsShowfrontend(self) -> int:
        return self._is_showfrontend

    def getMemberBetCount(self) -> int:
        return self._member_bet_count

    def getMemberBetMoney(self) -> float:
        return self._member_bet_money

    def getMemberProfitLossMoney(self) -> float:
        return self._member_profit_loss_money

    def getMember1ProfitLossMoney(self) -> float:
        return self._member1_profit_loss_money

    def getSell1Money(self) -> float:
        return self._sell1_money

    def getLowerLevelContributionMoney(self) -> float:
        return self._lower_level_contribution_money

    def getLowerLevelProfitLossMoneyAmount(self) -> float:
        return self._lower_level_profit_loss_money_amount

    def getHoldMoney(self) -> float:
        return self._hold_money

    def getHoldProfitLossMoney(self) -> float:
        return self._hold_profit_loss_money

    def getHoldReturnWater(self) -> float:
        return self._hold_return_water

    def getHoldTotalProfitLossMoney(self) -> float:
        return self._hold_total_profit_loss_money

    def getHigherLevelContributionMoney(self) -> float:
        return self._higher_level_contribution_money

    def getHigherLevelProfitLossMoney(self) -> float:
        return self._higher_level_profit_loss_money

    def getSellTatalBetMoney(self) -> float:
        return self._sell_tatal_bet_money

    def getSellTotalProfitLossMoney(self) -> float:
        return self._sell_total_profit_loss_money

    def getBetMemberCount(self) -> int:
        return self._bet_member_count

    def getPeriodDay(self) -> str:
        return self._period_day

    def getPeriodNo(self) -> str:
        return self._period_no

    def to_dict(self) -> dict:
        return {
            "is_showfrontend": self.getIsShowfrontend(),
            "member_bet_count": self.getMemberBetCount(),
            "member_bet_money": self.getMemberBetMoney(),
            "member_profit_loss_money": self.getMemberProfitLossMoney(),
            "member1_profit_loss_money": self.getMember1ProfitLossMoney(),
            "sell1_money": self.getSell1Money(),
            "lower_level_contribution_money": self.getLowerLevelContributionMoney(),
            "lower_level_profit_loss_money_amount": self.getLowerLevelProfitLossMoneyAmount(),
            "hold_money": self.getHoldMoney(),
            "hold_profit_loss_money": self.getHoldProfitLossMoney(),
            "hold_return_water": self.getHoldReturnWater(),
            "hold_total_profit_loss_money": self.getHoldTotalProfitLossMoney(),
            "higher_level_contribution_money": self.getHigherLevelContributionMoney(),
            "higher_level_profit_loss_money": self.getHigherLevelProfitLossMoney(),
            "sell_tatal_bet_money": self.getSellTatalBetMoney(),
            "sell_total_profit_loss_money": self.getSellTotalProfitLossMoney(),
            "bet_member_count": self.getBetMemberCount(),
            "period_day": self.getPeriodDay(),
            "period_no": self.getPeriodNo()
        }

    def update_from_json(self, json_data: dict):
        self.setIsShowfrontend(json_data.get("is_showfrontend"))
        self.setMemberBetCount(json_data.get("member_bet_count"))
        self.setMemberBetMoney(json_data.get("member_bet_money"))
        self.setMemberProfitLossMoney(json_data.get("member_profit_loss_money"))
        self.setMember1ProfitLossMoney(json_data.get("member1_profit_loss_money"))
        self.setSell1Money(json_data.get("sell1_money"))
        self.setLowerLevelContributionMoney(json_data.get("lower_level_contribution_money"))
        self.setLowerLevelProfitLossMoneyAmount(json_data.get("lower_level_profit_loss_money_amount"))
        self.setHoldMoney(json_data.get("hold_money"))
        self.setHoldProfitLossMoney(json_data.get("hold_profit_loss_money"))
        self.setHoldReturnWater(json_data.get("hold_return_water"))
        self.setHoldTotalProfitLossMoney(json_data.get("hold_total_profit_loss_money"))
        higherLevelContributionMoney = 0 if json_data.get("higher_level_contribution_money") == '' else float(json_data.get("higher_level_contribution_money"))
        self.setHigherLevelContributionMoney(higherLevelContributionMoney)
        self.setHigherLevelProfitLossMoney(json_data.get("higher_level_profit_loss_money"))
        self.setSellTatalBetMoney(json_data.get("sell_tatal_bet_money"))
        self.setSellTotalProfitLossMoney(json_data.get("sell_total_profit_loss_money"))
        self.setBetMemberCount(json_data.get("bet_member_count"))
        self.setPeriodDay(json_data.get("period_day"))
        self.setPeriodNo(json_data.get("period_no"))

class AccountTreeItem:
    def __init__(self, parent=None):
        self.parentItem = parent
        self.childItems = []
        self.childItemData = {}
        self.account: str = ''
        self.member_id: str = '0'
        self.member_level: str = ''
        self.credit: str = ''
        self.credit_balance: str = ''
        self.credit_assigned: str = ''
        self.is_period_open: str = ''
        self.is_cash: str = ''
        self.company_id: str = ''
        self.nick_name: str = ''
        self.parent_id: str = '0'
        self.parent_member_level: str = ''
        self.self_hold_rate: str = ''
        self.parent_hold_rate: str = ''
        self.total_hold_rate: str = ''
        self.updated_on: str = ''
        self.ip_address: str = ''
        self.ip_address_extension: str = ''
        self.update_by: str = ''
        self.is_disable: str = '0'
        self.is_pause: str = '0'
        self.sms_status: str = ''
        self.ga_status: str = ''
        self.is_bind: str = ''
        self.has_custom_account: str = ''
        self.limit_big_shareholder_modify_return_water: float = 0.0
        self.big_shareholder_report_show_benefit: int = 1
        self.shareholder_lower_return_water_limit: int = 0
        self.one_bet_or_one_item_close: int = 0
        self.is_use_admin_pwd: int = 0
        self.juior_count: int = 0
        self.allow_view_higher: int = 0
        self.contact_phone: str = ''
        self.contribution_max_limit: float = 0.0
        self.contribution_rate: float = 0.0
        self.must_change_pwd: int = 0
        self.email: str = ''
        self.parent_credit_assigned: float = 0.0
        self.parent_credit_balance: float = 0.0
        self.parent_credit: float = 0.0
        self.parent_member_level: int = 0
        self.hold_rate_max: float = 0.0
        self.parent_account: str = ''
        self.parent_member_id: str = ''
        self.domain: str = ''
        self.member: Member = None
        self.Odds: list[MemberOdd] = []
        self.MemberMonthReport = MemberMonthReport()
        self._isSys = True
        self.actionId: str = ''
        self.Remarks: str = ''
        self.isNewlyAdded = False

    def getIsPause(self):
        try:
            ispause = self.member.is_pause if self.member else self.is_pause
            return int(ispause)
        except Exception as e:
            return 0
    def getIsDisable(self):
        try:
            is_disable = self.member.is_disable if self.member else self.is_disable
            return int(is_disable)
        except Exception as e:
            return 0
    def getOdds(self):
        return self.Odds
    def _OddstoJson(self) -> dict:
        list = []
        for item in self.Odds:
            list.append(item.toJson())
        return list
    def setIsSys(self, value: bool):
        self._isSys = value
    def getIsSys(self):
        return self._isSys
    def setisSysRecursive(self, is_sys_value):
        self.setIsSys(is_sys_value)
        for child in self.childItems:
            child.setisSysRecursive(is_sys_value)
    def toJson(self) -> dict:
        return {
            "account": self.account,
            "member_id": self.member_id,
            "member_level": self.member_level,
            "credit": self.credit,
            "credit_balance": self.credit_balance,
            "credit_assigned": self.credit_assigned,
            "is_period_open": self.is_period_open,
            "is_cash": self.is_cash,
            "company_id": self.company_id,
            "nick_name": self.nick_name,
            "parent_id": self.parent_id,
            "self_hold_rate": self.self_hold_rate,
            "parent_hold_rate": self.parent_hold_rate,
            "total_hold_rate": self.total_hold_rate,
            "updated_on": self.updated_on,
            "ip_address": self.ip_address,
            "ip_address_extension": self.ip_address_extension,
            "update_by": self.update_by,
            "is_disable": self.is_disable,
            "is_pause": self.is_pause,
            "sms_status": self.sms_status,
            "ga_status": self.ga_status,
            "is_bind": self.is_bind,
            "has_custom_account": self.has_custom_account,
            "limit_big_shareholder_modify_return_water": self.limit_big_shareholder_modify_return_water,
            "big_shareholder_report_show_benefit": self.big_shareholder_report_show_benefit,
            "shareholder_lower_return_water_limit": self.shareholder_lower_return_water_limit,
            "one_bet_or_one_item_close": self.one_bet_or_one_item_close,
            "is_use_admin_pwd": self.is_use_admin_pwd,
            "juior_count": self.juior_count,
            "allow_view_higher": self.allow_view_higher,
            "contact_phone": self.contact_phone,
            "contribution_max_limit": self.contribution_max_limit,
            "contribution_rate": self.contribution_rate,
            "must_change_pwd": self.must_change_pwd,
            "email": self.email,
            "parent_credit_assigned": self.parent_credit_assigned,
            "parent_credit_balance": self.parent_credit_balance,
            "parent_credit": self.parent_credit,
            "hold_rate_max": self.hold_rate_max,
            "parent_account": self.parent_account,
            "parent_member_id": self.parent_member_id,
            "domain": self.domain,
            "Member": self.member.toJson() if self.member is not None else {},
            "Odds": self._OddstoJson(),
            'children': [child.toJson() for child in self.childItems]
        }
    def to_json(self):
        return json.dumps(self.toJson(), ensure_ascii=False, indent=4)
    def getTopic(self) -> str:
        return f'{self.domain}{self.account}'
    def appendChild(self, item, isChecked=True):
        if isinstance(item, AccountTreeItem):
            if isChecked:
                if item.parent_id == self.member_id and f'{item.domain}-{item.member_id}'\
                        not in self.childItemData.keys():
                    item.parentItem = self
                    self.childItemData[f'{item.domain}-{item.member_id}'] = item
                    self.childItems.append(item)
            else:
                item.parentItem = self
                self.childItems.append(item)
                self.childItemData[f'{item.domain}-{item.member_id}'] = item

    #修改member_id
    def updateMemberId(self, old_member_id, new_member_id):
        children = self.childItemData.get(old_member_id, None)
        if children:
            self.childItemData.pop(old_member_id)
            self.childItemData[new_member_id] = children

    def findChildForKey(self, key: str):
        return self.childItemData.get(key, None)

    def accountExists(self, account: str):
        for item in self.childItems:
            if item.account == account:
                return True
        return False
    def child(self, row):
        return self.childItems[row]
    def childCount(self):
        return len(self.childItems)
    def columnCount(self):
        return 24
    def data(self, column):
        try:
            if column == 0:
                return self.account
            elif column == 1:
                return self.member_id
            elif column == 2:
                return TestData.level.get(int(self.member_level))
                return self.member_level
            elif column == 3:
                credit = str(self.member.credit) if self.member else str(self.credit)
                return credit
                return self.credit
            elif column == 4:
                return str(self.member.credit_balance) if self.member else str(self.credit_balance)
                return self.credit_balance
            elif column == 5:
                return str(self.member.credit_assigned) if self.member else str(self.credit_assigned)
                return self.credit_assigned
            elif column == 6:
                return self.nick_name
            elif column == 7:
                # 获取属性值
                higher_level_contribution_money = self.MemberMonthReport.getHigherLevelContributionMoney()
                # 根据情况处理返回值
                if higher_level_contribution_money:
                    return str(int(higher_level_contribution_money))
                else:
                    return "0"  # 或者根据需要返回其他默认值
            elif column == 8:
                try:
                    if self.getIsDisable() == 0:
                        return '正常'
                    else:
                        return '停用'
                except ValueError:
                    print('is_pause or is_disable is not int')
            elif column == 9:
                try:

                    if self.getIsDisable() == 0:
                        if self.getIsPause() == 0:
                            return '正常'
                        else:
                            return '暂停下注'
                    else:
                        return '停用'
                except ValueError:
                    print('is_pause or is_disable is not int')
            elif column == 10:
                return self.is_period_open
            elif column == 11:
                return self.parent_id
            elif column == 12:
                try:
                    parent_member_level = int(self.parentItem.member_level)
                    return TestData.level.get(int(self.parentItem.member_level))
                except ValueError as e:
                    return ''
            elif column == 13:
                return self.self_hold_rate
            elif column == 14:
                return self.parent_hold_rate
            elif column == 15:
                return self.total_hold_rate
            elif column == 16:
                return self.updated_on
            elif column == 17:
                return self.ip_address
            elif column == 18:
                return self.ip_address_extension
            elif column == 19:
                return self.update_by
            elif column == 20:
                return self.is_cash
            elif column == 21:
                return self.company_id
            elif column == 22:
                return self.sms_status
            elif column == 23:
                return self.ga_status
            elif column == 24:
                return self.is_bind
        except IndexError:
            return None
    def parent(self):
        return self.parentItem
    def removeChild(self, child):
        if child in self.childItems:
            self.childItems.remove(child)
            child.parentItem = None
            return True
        return False
    def indexOfChild(self, child):
        try:
            return self.childItems.index(child)
        except ValueError:
            return -1
    def findChildrenByMemberLevel(self, member_level):
        result = []
        if int(self.member_level) == member_level:
            result.append(self)
        for child in self.childItems:
            result.extend(child.findChildrenByMemberLevel(member_level))
        return result
    def distributorId(self):
        self.actionId = Util.generate_custom_unique_id()
        for child in self.childItems:
            child.distributorId()
    def row(self):
        if self.parentItem:
            return self.parentItem.childItems.index(self)
        return 0
    def traverse(self):
        if self.getIsSys():
            result = [self.member_id]  # 初始化结果列表，包含自身的 account
            for child in self.childItems:
                result.extend(child.traverse())  # 将子节点的遍历结果扩展到结果列表中
            return result
        return []
    def hasNonSysNode(self):
        if not self._isSys:
            return True

        for child in self.childItems:
            if child.hasNonSysNode():
                return True
        return False
    def getChildTotalCredit(self):
        totalCredit: float = 0
        for child in self.childItems:
            totalCredit += float(child.Credit)
        return totalCredit
    def get_info(self, indent=1, is_last_child=False):
        """
        Recursive method to get the information of this member instance and all its descendant nodes,
        returning a string containing information of all nodes.
        """
        higher_level_contribution_money = self.MemberMonthReport.getHigherLevelContributionMoney()
        info_str = ""
        prefix = "|"
        info_str += prefix + "---" * indent + f"{TestData.level.get(int(self.member_level))}: {self.account} --->{int(higher_level_contribution_money)}"
        info_str += "\n"
        for index, child in enumerate(self.childItems):
            if child.member_level != 1 and child.MemberMonthReport.getHigherLevelContributionMoney() >0:
                info_str += child.get_info(indent + 1, index == len(self.childItems) - 1)
        return info_str
    def update(self, other):
        if isinstance(other, AccountTreeItem):
            self.account = other.account
            self.member_id = other.member_id
            self.member_level = other.member_level
            self.credit = other.credit
            self.credit_balance = other.credit_balance
            self.credit_assigned = other.credit_assigned
            self.is_period_open = other.is_period_open
            self.is_cash = other.is_cash
            self.company_id = other.company_id
            # self.nick_name = other.nick_name
            # self.parent_id = other.parent_id
            self.parent_member_level = other.parent_member_level
            self.self_hold_rate = other.self_hold_rate
            self.parent_hold_rate = other.parent_hold_rate
            self.total_hold_rate = other.total_hold_rate
            self.updated_on = other.updated_on
            self.ip_address = other.ip_address
            self.ip_address_extension = other.ip_address_extension
            self.update_by = other.update_by
            self.is_disable = other.is_disable
            self.is_pause = other.is_pause
            print('修改',self.account, self.is_disable, self.is_pause, other.account, other.is_disable, other.is_pause)
            self.sms_status = other.sms_status
            self.ga_status = other.ga_status
            self.is_bind = other.is_bind
            self.has_custom_account = other.has_custom_account
            self.limit_big_shareholder_modify_return_water = other.limit_big_shareholder_modify_return_water
            self.big_shareholder_report_show_benefit = other.big_shareholder_report_show_benefit
            self.shareholder_lower_return_water_limit = other.shareholder_lower_return_water_limit
            self.one_bet_or_one_item_close = other.one_bet_or_one_item_close
            self.is_use_admin_pwd = other.is_use_admin_pwd
            self.juior_count = other.juior_count
            self.allow_view_higher = other.allow_view_higher
            self.contact_phone = other.contact_phone
            self.contribution_max_limit = other.contribution_max_limit
            self.contribution_rate = other.contribution_rate
            self.must_change_pwd = other.must_change_pwd
            self.email = other.email
            self.parent_credit_assigned = other.parent_credit_assigned
            self.parent_credit_balance = other.parent_credit_balance
            self.parent_credit = other.parent_credit
            self.parent_member_level = other.parent_member_level
            self.hold_rate_max = other.hold_rate_max
            self.parent_account = other.parent_account
            if other.member is not None:
                self.member = Member()
            if other.getOdds():
                self.Odds = other.Odds
            self.MemberMonthReport = MemberMonthReport()
            # self.parent_member_id = other.parent_member_id
    def gather_all_items(self):
        all_items = {self.account: self}
        for child in self.childItems:
            all_items.update(child.gather_all_items())
        return all_items