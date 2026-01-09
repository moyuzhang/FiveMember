"""
控制台测试版本 - 测试同步账户流程
"""
import sys
from PyQt5.QtCore import QCoreApplication, QTimer

from Site import FengHuang, SyncStatus, NotLoggedIn, LoginSucceeded


class ConsoleTester:
    """控制台测试器"""

    def __init__(self):
        self.site = None

    def setup_site(self, account: str, password: str, url: str):
        """设置站点"""
        self.site = FengHuang(account, password, url)

        # 连接信号
        self.site.changedSiteData.connect(self.on_site_changed)
        self.site.changedActiongMsg.connect(self.on_message)
        self.site.changedAccountData.connect(self.on_account_data)

        # 连接同步进度信号
        self.site.syncStarted.connect(self.on_sync_started)
        self.site.syncProgress.connect(self.on_sync_progress)
        self.site.syncCompleted.connect(self.on_sync_completed)

        print(f'[设置] 站点: {url}')
        print(f'[设置] 账号: {account}')

    def on_site_changed(self, site):
        """站点状态变化"""
        state_names = {
            0: '未登录',
            1: '登录中',
            2: '已登录',
            3: '空闲',
            4: '同步数据',
            5: '更新账户',
            6: '心跳',
            7: '更新拦货',
            8: '获取账户列表',
            9: '退出登录中'
        }
        state_name = state_names.get(site.state, f'未知({site.state})')
        print(f'[状态] {state_name}')

    def on_message(self, msg: str):
        """消息"""
        print(f'[消息] {msg}')

    def on_account_data(self, data: dict):
        """账户数据"""
        info = data.get('Info', [])
        lst = data.get('List', [])
        print(f'[数据] 收到账户信息, Info: {len(info)}, List: {len(lst)}')
        if lst:
            for item in lst[:5]:  # 只显示前5个
                print(f'       - {item.get("account")} (ID: {item.get("member_id")})')
            if len(lst) > 5:
                print(f'       ... 还有 {len(lst) - 5} 个')

    def on_sync_started(self, total: int):
        """同步开始"""
        print(f'\n{"="*50}')
        print(f'[同步开始] 共 {total} 个账户待同步')
        print(f'{"="*50}')

    def on_sync_progress(self, current: int, total: int, account: str, status: str, message: str):
        """同步进度"""
        status_icons = {
            SyncStatus.PENDING: '⏳',
            SyncStatus.CREATING: '🔨',
            SyncStatus.UPDATING: '📝',
            SyncStatus.SUCCESS: '✅',
            SyncStatus.FAILED: '❌',
            SyncStatus.SKIPPED: '⏭️',
        }
        icon = status_icons.get(status, '❓')
        progress = f'[{current}/{total}]'
        print(f'{progress:10} {icon} {account:20} | {status:10} | {message}')

    def on_sync_completed(self, success: int, failed: int, skipped: int):
        """同步完成"""
        print(f'{"="*50}')
        print(f'[同步完成]')
        print(f'  ✅ 成功: {success}')
        print(f'  ❌ 失败: {failed}')
        print(f'  ⏭️ 跳过: {skipped}')
        print(f'{"="*50}\n')

    def login(self):
        """登录"""
        if self.site:
            print('[操作] 开始登录...')
            self.site.login()

    def get_account_list(self, member_ids: list):
        """获取账户列表"""
        if self.site and self.site.state == LoginSucceeded:
            print(f'[操作] 获取账户列表: {member_ids}')
            self.site.GetAccountList(member_ids, False)

    def sync_accounts(self, account_tree_item, config: dict):
        """同步账户"""
        if self.site and self.site.state == LoginSucceeded:
            print(f'[操作] 开始同步账户...')
            self.site.SynchronizeAccounts(account_tree_item, config)


def print_menu():
    """打印菜单"""
    print('\n' + '='*40)
    print('  控制台测试菜单')
    print('='*40)
    print('  1. 登录')
    print('  2. 获取账户列表')
    print('  3. 同步账户 (需要先有数据)')
    print('  4. 查看当前状态')
    print('  q. 退出')
    print('='*40)


def main():
    app = QCoreApplication(sys.argv)

    print('\n' + '='*50)
    print('  同步账户流程测试 - 控制台版本')
    print('='*50)

    # 获取登录信息
    print('\n请输入登录信息:')
    url = input('URL (例: https://xxx.com): ').strip()
    if not url:
        url = 'https://example.com'  # 默认值用于测试

    account = input('账号: ').strip()
    if not account:
        account = 'test'

    password = input('密码: ').strip()
    if not password:
        password = 'test123'

    # 创建测试器
    tester = ConsoleTester()
    tester.setup_site(account, password, url)

    # 交互循环
    def process_input():
        print_menu()
        choice = input('请选择: ').strip().lower()

        if choice == '1':
            tester.login()
        elif choice == '2':
            member_id = input('输入 member_id (留空获取自己): ').strip()
            if member_id:
                tester.get_account_list([member_id])
            else:
                tester.get_account_list([''])
        elif choice == '3':
            print('同步账户需要先获取账户数据，构建 AccountTreeItem')
            print('此功能需要在 GUI 中测试，或者扩展此脚本')
        elif choice == '4':
            if tester.site:
                print(f'当前状态: {tester.site.state}')
                print(f'最后消息: {tester.site.getLastMessage()}')
            else:
                print('站点未初始化')
        elif choice == 'q':
            print('退出...')
            app.quit()
            return
        else:
            print('无效选择')

        # 继续等待输入
        QTimer.singleShot(100, process_input)

    # 开始交互
    QTimer.singleShot(100, process_input)

    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
