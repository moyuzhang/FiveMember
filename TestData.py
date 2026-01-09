import json

level = {
    6: '总监',
    5: '大股东',
    4: '股东',
    3: '总代理',
    2: '代理',
    1: '会员'
}

pt = {
    20: '二定位',
    1: '口口XX',
    2: '口X口X',
    3: '口XX口',
    4: 'X口X口',
    5: 'X口口X',
    6: 'XX口口',
    30: '三定位',
    7: '口口口X',
    8: '口口X口',
    9: '口X口口',
    10: 'X口口口',
    11: '四定位',
    12: '二字现',
    13: '三字现',
    14: '四字现'
}

fix_num = {
    20: '二定位',
    30: '三定位',
    40: '四定位',
    21: '二字现',
    31: '三字现',
    41: '四字现'
  }

way = {
    101: '快打',
    102: '快选',
    103: 'txt导入',
    104: '二定',
    107: '汇总表'
}

json_data = '''
{
	"Status": 1,
	"Data": {
		"Info": [{
			"account": "bb0601",
			"member_id": "8781",
			"member_level": "5",
			"credit": "30000000",
			"credit_balance": "25720000",
			"credit_assigned": "4280000",
			"is_period_open": "0",
			"is_cash": "0"
		}],
		"List": [{
			"member_id": "8810",
			"account": "ss01",
			"company_id": "2",
			"nick_name": "",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "1",
			"parent_hold_rate": "8",
			"total_hold_rate": "9",
			"credit": "900000",
			"credit_balance": "0",
			"updated_on": "06-12 22:53",
			"ip_address": "120.235.*.*",
			"ip_address_extension": "120.235.3.231",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "0",
			"is_cash": "0",
			"sms_status": "-1",
			"ga_status": "-1",
			"is_bind": "0"
		}, {
			"member_id": "8811",
			"account": "ss02",
			"company_id": "2",
			"nick_name": "",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "0",
			"parent_hold_rate": "8",
			"total_hold_rate": "9",
			"credit": "1200000",
			"credit_balance": "0",
			"updated_on": "06-12 22:53",
			"ip_address": "223.104.*.*",
			"ip_address_extension": "223.104.72.151",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "0",
			"is_cash": "0",
			"sms_status": "-1",
			"ga_status": "-1",
			"is_bind": "0"
		}, {
			"member_id": "8812",
			"account": "ss03",
			"company_id": "2",
			"nick_name": "",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "0",
			"parent_hold_rate": "8",
			"total_hold_rate": "9",
			"credit": "480000",
			"credit_balance": "0",
			"updated_on": "06-12 22:53",
			"ip_address": "",
			"ip_address_extension": "",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "0",
			"is_cash": "0",
			"sms_status": "",
			"ga_status": "",
			"is_bind": "0"
		}, {
			"member_id": "8815",
			"account": "ss05",
			"company_id": "2",
			"nick_name": "",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "0",
			"parent_hold_rate": "8",
			"total_hold_rate": "9",
			"credit": "700000",
			"credit_balance": "100000",
			"updated_on": "06-12 22:54",
			"ip_address": "",
			"ip_address_extension": "",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "0",
			"is_cash": "0",
			"sms_status": "",
			"ga_status": "",
			"is_bind": "0"
		}, {
			"member_id": "8816",
			"account": "ss06",
			"company_id": "2",
			"nick_name": "",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "0",
			"parent_hold_rate": "8",
			"total_hold_rate": "9",
			"credit": "1000000",
			"credit_balance": "130000",
			"updated_on": "06-12 22:54",
			"ip_address": "113.110.*.*",
			"ip_address_extension": "113.110.67.163",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "0",
			"is_cash": "0",
			"sms_status": "-1",
			"ga_status": "-1",
			"is_bind": "0"
		}, {
			"member_id": "9333",
			"account": "ss07",
			"company_id": "2",
			"nick_name": "12w",
			"member_level": "4",
			"parent_id": "8781",
			"parent_member_level": "5",
			"self_hold_rate": "0",
			"parent_hold_rate": "4",
			"total_hold_rate": "9",
			"credit": "0",
			"credit_balance": "0",
			"updated_on": "05-29 22:27",
			"ip_address": "120.239.*.*",
			"ip_address_extension": "120.239.150.95",
			"update_by": "大股东",
			"is_disable": "0",
			"is_pause": "16",
			"is_cash": "0",
			"sms_status": "-1",
			"ga_status": "-1",
			"is_bind": "0"
		}],
		"Superior": [],
		"MemberLine": [{
			"director_id": "0",
			"director_account": "",
			"director_level": "6",
			"big_shareholder_id": "8781",
			"big_shareholder_account": "bb0601",
			"big_shareholder_level": "5",
			"shareholder_id": "0",
			"shareholder_account": "",
			"shareholder_level": "4",
			"big_agent_id": "0",
			"big_agent_account": "",
			"big_agent_level": "3",
			"agent_id": "0",
			"agent_account": "",
			"agent_level": "2",
			"member_id": "8781",
			"account": "bb0601",
			"member_level": "1"
		}],
		"CreditType": 0
	}
}
'''

data = json.loads(json_data)
info_data = data['Data']['Info']
list_data = data['Data']['List']

if __name__ == "__main__":
    print(info_data)
    print(list_data)
