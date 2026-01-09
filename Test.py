import sys
import json
from PyQt5.QtWidgets import QApplication, QDialog, QGridLayout, QLabel, QLineEdit, QSpinBox, QPushButton, QCheckBox, \
    QVBoxLayout

# 示例JSON数据
data = json.loads("""
{
    "Status": 1,
    "Data": {
        "Member": [
            {
                "parent_member_id": 4408,
                "parent_account": "myzdl01",
                "hold_rate_max": 0.00000,
                "parent_member_level": 2,
                "parent_credit": 100000.00000,
                "parent_credit_balance": 0.00000,
                "parent_credit_assigned": 100000.00000,
                "member_id": 4409,
                "account": "mydl01",
                "email": "",
                "member_level": 1,
                "nick_name": "",
                "is_pause": 0,
                "is_disable": 0,
                "must_change_pwd": 0,
                "contribution_rate": 0.00000,
                "contribution_max_limit": 0.00000,
                "contact_phone": "",
                "self_hold_rate": 0.00000,
                "parent_hold_rate": 0.00000,
                "credit": 100000.00000,
                "credit_balance": 100000.00000,
                "credit_assigned": 0.00000,
                "company_id": 1,
                "allow_view_higher": 0,
                "juior_count": 0,
                "is_period_open": 1,
                "is_use_admin_pwd": 0,
                "one_bet_or_one_item_close": 0,
                "shareholder_lower_return_water_limit": 0,
                "big_shareholder_report_show_benefit": 1,
                "limit_big_shareholder_modify_return_water": 0,
                "is_cash": 0,
                "has_custom_account": "0"
            }
        ],
        "Odds": [
            {"no_type_name": "口口XX", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 90000.00000},
            {"no_type_name": "口X口X", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 90000.00000},
            {"no_type_name": "口XX口", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 120000.00000},
            {"no_type_name": "X口X口", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 90000.00000},
            {"no_type_name": "X口口X", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 90000.00000},
            {"no_type_name": "XX口口", "min_bet": 1.00000, "odds_max_limit1": 100.00000, "one_bet_limit": 2000.00000, "one_item_limit": 90000.00000},
            {"no_type_name": "口口口X", "min_bet": 0.10000, "odds_max_limit1": 1000.00000, "one_bet_limit": 200.00000, "one_item_limit": 6000.00000},
            {"no_type_name": "口口X口", "min_bet": 0.10000, "odds_max_limit1": 1000.00000, "one_bet_limit": 200.00000, "one_item_limit": 6000.00000},
            {"no_type_name": "口X口口", "min_bet": 0.10000, "odds_max_limit1": 1000.00000, "one_bet_limit": 200.00000, "one_item_limit": 6000.00000},
            {"no_type_name": "X口口口", "min_bet": 0.10000, "odds_max_limit1": 1000.00000, "one_bet_limit": 200.00000, "one_item_limit": 6000.00000},
            {"no_type_name": "四定位", "min_bet": 0.10000, "odds_max_limit1": 10000.00000, "one_bet_limit": 50.00000, "one_item_limit": 3000.00000},
            {"no_type_name": "二字现", "min_bet": 1.00000, "odds_max_limit1": 9.80000, "one_bet_limit": 2000.00000, "one_item_limit": 10000.00000},
            {"no_type_name": "三字现", "min_bet": 1.00000, "odds_max_limit1": 47.00000, "one_bet_limit": 1000.00000, "one_item_limit": 50000.00000},
            {"no_type_name": "四字现", "min_bet": 1.00000, "odds_max_limit1": 352.00000, "one_bet_limit": 50.00000, "one_item_limit": 3000.00000}
        ]
    }
}
""")


class CustomDialog(QDialog):
    def __init__(self, data):
        super().__init__()

        self.setWindowTitle("Custom Dialog")
        self.setGeometry(100, 100, 1200, 800)

        # Create layout
        layout = QVBoxLayout()

        # Top grid layout
        top_layout = QGridLayout()

        member_data = data['Data']['Member'][0]

        # Add widgets to the top layout
        top_layout.addWidget(QLabel("账号"), 0, 0)
        self.account_input = QLineEdit(member_data['parent_account'])
        top_layout.addWidget(self.account_input, 0, 1)

        top_layout.addWidget(QLabel("密码"), 1, 0)
        self.password_input = QLineEdit()
        top_layout.addWidget(self.password_input, 1, 1)

        top_layout.addWidget(QLabel("代号"), 2, 0)
        self.code_input = QLineEdit()
        top_layout.addWidget(self.code_input, 2, 1)

        self.enable_radio = QCheckBox("启用")
        self.disable_radio = QCheckBox("停用")
        self.temp_stop_radio = QCheckBox("暂停下注")
        top_layout.addWidget(self.enable_radio, 3, 1)
        top_layout.addWidget(self.disable_radio, 3, 2)
        top_layout.addWidget(self.temp_stop_radio, 3, 3)

        top_layout.addWidget(QLabel("Email"), 4, 0)
        self.email_input = QLineEdit(member_data['email'])
        top_layout.addWidget(self.email_input, 4, 1)

        top_layout.addWidget(QLabel("联系电话"), 5, 0)
        self.phone_input = QLineEdit(member_data['contact_phone'])
        top_layout.addWidget(self.phone_input, 5, 1)

        # Credit limit section
        credit_layout = QGridLayout()
        credit_layout.addWidget(QLabel("信用额度"), 0, 0)
        self.credit_input = QLineEdit(str(int(member_data['parent_credit'])))
        credit_layout.addWidget(self.credit_input, 0, 1)

        credit_layout.addWidget(QLabel("已分配信用额度:"), 1, 0)
        self.allocated_credit_input = QLineEdit(str(int(member_data['parent_credit_assigned'])))
        credit_layout.addWidget(self.allocated_credit_input, 1, 1)

        credit_layout.addWidget(QLabel("总代理"), 2, 0)
        self.total_agent_input = QLineEdit()
        credit_layout.addWidget(self.total_agent_input, 2, 1)

        credit_layout.addWidget(QLabel("代理上限"), 2, 2)
        self.agent_limit_input = QLineEdit()
        credit_layout.addWidget(self.agent_limit_input, 2, 3)

        top_layout.addLayout(credit_layout, 6, 0, 1, 4)

        layout.addLayout(top_layout)

        # Table layout
        table_layout = QGridLayout()
        table_layout.setHorizontalSpacing(10)
        table_layout.setVerticalSpacing(10)

        headers = ["类别", "最小下注", "赔率上限 (多个用分开)", "单注上限", "单项上限", "货币金额"]
        for col, header in enumerate(headers):
            table_layout.addWidget(QLabel(header), 0, col)

        odds_data = data['Data']['Odds']

        for row, item in enumerate(odds_data, start=1):
            table_layout.addWidget(QLabel(item['no_type_name']), row, 0)

            min_bet_spinbox = QSpinBox()
            min_bet_spinbox.setValue(int(item['min_bet']))
            table_layout.addWidget(min_bet_spinbox, row, 1)

            table_layout.addWidget(QLineEdit(str(int(item['odds_max_limit1']))), row, 2)
            table_layout.addWidget(QLineEdit(str(int(item['one_bet_limit']))), row, 3)
            table_layout.addWidget(QLineEdit(str(int(item['one_item_limit']))), row, 4)
            table_layout.addWidget(QLineEdit("0"), row, 5)

        layout.addLayout(table_layout)

        # Submit button
        self.submit_button = QPushButton("提交")
        layout.addWidget(self.submit_button)

        self.setLayout(layout)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    dialog = CustomDialog(data)
    dialog.show()
    sys.exit(app.exec_())
