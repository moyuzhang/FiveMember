"""
输入验证工具模块
"""
import re
from typing import Tuple, Optional
from dataclasses import dataclass


@dataclass
class ValidationResult:
    """验证结果"""
    is_valid: bool
    error_message: str = ''

    def __bool__(self):
        return self.is_valid


class Validators:
    """验证器集合"""

    # 账户名规则
    ACCOUNT_MIN_LENGTH = 4
    ACCOUNT_MAX_LENGTH = 20
    ACCOUNT_PATTERN = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]*$')

    # 密码规则
    PASSWORD_MIN_LENGTH = 6
    PASSWORD_MAX_LENGTH = 20

    @classmethod
    def validate_account_name(cls, account: str) -> ValidationResult:
        """
        验证账户名

        规则:
        - 长度 4-20 字符
        - 必须以字母开头
        - 只能包含字母、数字、下划线
        """
        if not account:
            return ValidationResult(False, '账户名不能为空')

        account = account.strip()

        if len(account) < cls.ACCOUNT_MIN_LENGTH:
            return ValidationResult(False, f'账户名长度不能少于{cls.ACCOUNT_MIN_LENGTH}个字符')

        if len(account) > cls.ACCOUNT_MAX_LENGTH:
            return ValidationResult(False, f'账户名长度不能超过{cls.ACCOUNT_MAX_LENGTH}个字符')

        if not cls.ACCOUNT_PATTERN.match(account):
            return ValidationResult(False, '账户名必须以字母开头，只能包含字母、数字、下划线')

        return ValidationResult(True)

    @classmethod
    def validate_password(cls, password: str, require_complexity: bool = False) -> ValidationResult:
        """
        验证密码

        规则:
        - 长度 6-20 字符
        - 可选: 必须包含大写、小写、数字
        """
        if not password:
            return ValidationResult(False, '密码不能为空')

        if len(password) < cls.PASSWORD_MIN_LENGTH:
            return ValidationResult(False, f'密码长度不能少于{cls.PASSWORD_MIN_LENGTH}个字符')

        if len(password) > cls.PASSWORD_MAX_LENGTH:
            return ValidationResult(False, f'密码长度不能超过{cls.PASSWORD_MAX_LENGTH}个字符')

        if require_complexity:
            if not re.search(r'[A-Z]', password):
                return ValidationResult(False, '密码必须包含至少一个大写字母')
            if not re.search(r'[a-z]', password):
                return ValidationResult(False, '密码必须包含至少一个小写字母')
            if not re.search(r'[0-9]', password):
                return ValidationResult(False, '密码必须包含至少一个数字')

        return ValidationResult(True)

    @classmethod
    def validate_nickname(cls, nickname: str) -> ValidationResult:
        """
        验证昵称

        规则:
        - 长度 1-20 字符
        - 不能包含特殊字符
        """
        if not nickname:
            return ValidationResult(True)  # 昵称可以为空

        nickname = nickname.strip()

        if len(nickname) > 20:
            return ValidationResult(False, '昵称长度不能超过20个字符')

        # 检查是否包含危险字符
        dangerous_chars = ['<', '>', '"', "'", '&', ';', '\\', '/', '\n', '\r']
        for char in dangerous_chars:
            if char in nickname:
                return ValidationResult(False, f'昵称不能包含特殊字符: {char}')

        return ValidationResult(True)

    @classmethod
    def validate_credit_limit(cls, credit: float, min_val: float = 0, max_val: float = None) -> ValidationResult:
        """
        验证信用额度

        规则:
        - 必须是非负数
        - 可设置最大值限制
        """
        if credit < min_val:
            return ValidationResult(False, f'信用额度不能小于{min_val}')

        if max_val is not None and credit > max_val:
            return ValidationResult(False, f'信用额度不能大于{max_val}')

        return ValidationResult(True)

    @classmethod
    def validate_url(cls, url: str) -> ValidationResult:
        """验证URL格式"""
        if not url:
            return ValidationResult(False, 'URL不能为空')

        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain
            r'localhost|'  # localhost
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # IP address
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)

        if not url_pattern.match(url):
            return ValidationResult(False, 'URL格式不正确')

        return ValidationResult(True)

    @classmethod
    def validate_percentage(cls, value: float) -> ValidationResult:
        """验证百分比值 (0-100)"""
        if value < 0 or value > 100:
            return ValidationResult(False, '百分比必须在0-100之间')
        return ValidationResult(True)

    @classmethod
    def sanitize_input(cls, text: str) -> str:
        """
        清理输入文本，移除潜在危险字符

        用于防止XSS和注入攻击
        """
        if not text:
            return ''

        # 移除控制字符
        text = ''.join(char for char in text if ord(char) >= 32 or char in '\n\r\t')

        # HTML转义
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        text = text.replace('"', '&quot;')
        text = text.replace("'", '&#x27;')

        return text.strip()


def validate_account_creation(
    account: str,
    password: str,
    nickname: str = '',
    credit_limit: float = 0
) -> Tuple[bool, Optional[str]]:
    """
    验证账户创建参数

    Returns:
        (is_valid, error_message)
    """
    result = Validators.validate_account_name(account)
    if not result:
        return False, result.error_message

    result = Validators.validate_password(password)
    if not result:
        return False, result.error_message

    result = Validators.validate_nickname(nickname)
    if not result:
        return False, result.error_message

    result = Validators.validate_credit_limit(credit_limit)
    if not result:
        return False, result.error_message

    return True, None
