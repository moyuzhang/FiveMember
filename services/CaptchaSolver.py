"""
验证码识别服务
"""
import requests
import threading
from typing import Optional

from utils.logger import get_logger
from config.ConfigSingleton import ConfigSingleton
from common.constants import CaptchaConfig, NetworkConfig

logger = get_logger('captcha')


class CaptchaSolver:
    """验证码识别服务 - 单例模式"""
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(CaptchaSolver, cls).__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        """初始化配置"""
        self.semaphore = threading.Semaphore(10)
        self.url = 'http://api.ttshitu.com/predict'
        self._load_credentials()

    def _load_credentials(self):
        """从配置文件加载凭证"""
        config = ConfigSingleton.getInstance()
        self.username = config.get_config('captcha', 'username', '')
        self.password = config.get_config('captcha', 'password', '')

        if not self.username or not self.password:
            logger.warning("验证码服务凭证未配置，请在设置中配置")

    def set_credentials(self, username: str, password: str):
        """设置凭证并保存到配置"""
        with self._lock:
            self.username = username
            self.password = password

            # 保存到配置文件
            config = ConfigSingleton.getInstance()
            config.set_config('captcha', 'username', username)
            config.set_config('captcha', 'password', password)
            config.save_config()

            logger.info("验证码服务凭证已更新")

    def reload_credentials(self):
        """重新加载凭证"""
        with self._lock:
            self._load_credentials()

    def is_configured(self) -> bool:
        """检查是否已配置凭证"""
        return bool(self.username and self.password)

    def solve(self, image_bytes: str, type_id: int = 11) -> Optional[str]:
        """
        识别验证码

        Args:
            image_bytes: Base64编码的图片数据
            type_id: 验证码类型ID (默认11为4位英数混合)

        Returns:
            识别结果字符串，失败返回None
        """
        if not self.is_configured():
            logger.error("验证码服务未配置凭证")
            return None

        self.semaphore.acquire()
        try:
            data = {
                'username': self.username,
                'password': self.password,
                'typeid': type_id,
                'image': image_bytes
            }
            headers = {
                "content-type": "application/x-www-form-urlencoded"
            }

            response = requests.post(
                url=self.url,
                data=data,
                headers=headers,
                timeout=NetworkConfig.DEFAULT_TIMEOUT
            )
            json_data = response.json()

            success = json_data.get('success', False)
            if success:
                result = json_data.get('data', {}).get('result', '')
                logger.debug(f"验证码识别成功: {result}")
                return result
            else:
                error_msg = json_data.get('message', '未知错误')
                logger.warning(f"验证码识别失败: {error_msg}")
                return None

        except requests.Timeout:
            logger.error("验证码识别请求超时")
            return None
        except requests.RequestException as e:
            logger.error(f"验证码识别网络错误: {e}")
            return None
        except Exception as e:
            logger.error(f"验证码识别异常: {e}")
            return None
        finally:
            self.semaphore.release()

    # 保留旧方法名兼容性
    def tjvCode(self, imagebytes: str, typeId: int = 11) -> str:
        """兼容旧版本API"""
        result = self.solve(imagebytes, typeId)
        return result if result else ''


# 使用示例
if __name__ == "__main__":
    solver = CaptchaSolver()
    print(f"已配置: {solver.is_configured()}")
