import requests
import json
import threading

class CaptchaSolver:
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
        self.semaphore = threading.Semaphore(10)
        self.url = 'http://api.ttshitu.com/predict'
        self.username = "moyuzhang11"
        self.password = "Aa112233"

    def set_credentials(self, username, password):
        with self._lock:
            self.username = username
            self.password = password

    def tjvCode(self, imagebytes, typeId=11):
        self.semaphore.acquire()
        data = {
            'username': self.username,
            'password': self.password,
            'typeid': typeId,
            'image': imagebytes
        }
        header = {
            "content-type": "application/x-www-form-urlencoded"
        }
        try:
            response = requests.post(url=self.url, data=data, headers=header)
            jsonData = response.json()
            print(jsonData)
            self.semaphore.release()
            success = jsonData.get('success', False)
            if success:
                return jsonData.get('data', {}).get('result', '')
        except Exception as e:
            print(f"Error: {e}")
            self.semaphore.release()
        return ''

# 使用示例
if __name__ == "__main__":
    solver = CaptchaSolver()
    solver.set_credentials("moyuzhang", "qwer1234")
    image_bytes = "base64encodedimagestring"  # 这里需要是实际的图像字节数据
    result = solver.tjvCode(image_bytes)
    print(f"识别结果: {result}")
