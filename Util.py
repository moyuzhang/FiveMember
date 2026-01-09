import hashlib
import platform
import re
import subprocess
import time
from concurrent.futures.thread import ThreadPoolExecutor
from datetime import datetime
import random

import cv2
import pytesseract as pytesseract
import wmi
from Crypto.PublicKey import RSA
from datetime import datetime, timedelta
from base64 import b64encode, b64decode
import base64
from Crypto.Cipher import PKCS1_v1_5, PKCS1_OAEP
from PyQt5.QtCore import QObject
import binascii
from Crypto.Hash import HMAC, SHA256
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad, unpad
import requests
import os

class Util:
    def __init__(self):
        super.__init__()

    @staticmethod
    def generate_custom_unique_id():
        current_time = str(time.time())
        random_number = str(random.randint(100000, 999999))
        raw_id = current_time + random_number
        unique_id = hashlib.sha256(raw_id.encode()).hexdigest()
        return unique_id

    @staticmethod
    def getTimeMs():
        t = time.time()
        return int(round(t * 1000))

    @staticmethod
    def getTimeString():
        # 获取当前时间
        current_time = datetime.now()

        # 提取时分秒
        hour = current_time.hour
        minute = current_time.minute
        second = current_time.second

        return f"{hour}:{minute}:{second}"

    @staticmethod
    def midStr(startStr, endStr, string):
        try:
            rs = re.findall(startStr + "(.+?)" + endStr, string)
            if rs:
                return rs[0]
        except:
            return ""
        return ""

    @staticmethod
    def rsa_encrypt(text, modulus, exponent):
        modulus_bytes = bytes.fromhex(modulus)
        exponent_bytes = bytes.fromhex(exponent)

        rsa_key = RSA.construct((int.from_bytes(modulus_bytes, 'big'), int.from_bytes(exponent_bytes, 'big')))
        cipher = PKCS1_v1_5.new(rsa_key)
        encrypted_text = cipher.encrypt(text.encode('utf-8'))

        # Convert the encrypted bytes to a hexadecimal string
        encrypted_hex = binascii.hexlify(encrypted_text).decode('utf-8')
        return encrypted_hex

    @staticmethod
    def get_serial_number():
        if platform.system() == "Windows":
            try:
                mac = Util.get_mac_addresses1()
                if mac != '':
                    return mac
            except Exception as e:
                print(f"获取Windows序列号失败: {e}")

            #在Windows系统上获取硬件序列号
            try:
                c = wmi.WMI()
                for item in c.Win32_BIOS():
                    if item.SerialNumber:
                        if item.SerialNumber != '':
                            return item.SerialNumber
            except Exception as wmi_error:
                print(f"WMI 方法失败: {wmi_error}")
            try:
                result = subprocess.check_output('wmic csproduct get uuid', shell=True, stderr=subprocess.STDOUT)
                result = result.decode().strip().split('\n')
                if len(result) > 1 and result[1].strip():
                    uuid = result[1].strip()
                    return uuid[:8]
                else:
                    print(f"wmic csproduct 结果: {result}")
            except subprocess.CalledProcessError as e:
                print(f"wmic csproduct 方法失败: {e.output.decode()}")

            # 使用命令行获取序列号
            try:
                result = subprocess.check_output('wmic bios get serialnumber', shell=True)
                result = result.decode().split('\n')[1].strip()
                if result:
                    return result[:8]
            except subprocess.CalledProcessError as cmd_error:
                print(f"命令行方法失败: {cmd_error}")


        elif platform.system() == "Linux":
            # 在Linux系统上获取硬件序列号
            with open("/sys/class/dmi/id/product_serial") as f:
                return f.read().strip()
        else:
            return None

    @staticmethod
    def get_current_and_previous_month():
        current_date = datetime.now()
        current_month = current_date.strftime('%Y%m')

        last_month_end = current_date.replace(day=1) - timedelta(days=1)
        previous_month = last_month_end.strftime('%Y%m')

        return current_month, previous_month

    @staticmethod
    def buildeLimit(dict_no_type_id: int):
        one_bet_limit = '0'
        one_item_limit = '0'
        if isinstance(dict_no_type_id, str):
            if dict_no_type_id.isdigit():
                dict_no_type_id = int(dict_no_type_id)
            else:
                return '0', '0'

        if dict_no_type_id > 0 and dict_no_type_id < 7:
            if dict_no_type_id == 3:
                return '1000', '300000'
            return '1000', '300000'
        if dict_no_type_id > 6 and dict_no_type_id < 11:
            return '100', '10000'
        if dict_no_type_id == 11:
            return '50', '7000'
        if dict_no_type_id == 12:
            return '2000', '200000'
        if dict_no_type_id == 13:
            return '1000', '100000'
        if dict_no_type_id == 14:
            return '50', '3000'
        return one_bet_limit, one_item_limit

    @staticmethod
    def get_first_digit(input_string):
        """
        获取字符串中第一个数字字符。

        参数:
            input_string (str): 要查找的字符串。

        返回:
            str: 第一个数字字符，如果没有找到则返回 None。
        """
        match = re.search(r'\d', input_string)  # 搜索第一个数字字符
        if match:
            return match.group()  # 返回匹配到的数字字符
        return None  # 如果没有找到数字字符，返回 None
def download_and_process_captcha(url, index):
    response = requests.get(url)
    headers = response.headers
    contentType = headers.get('Content-Type')

    if contentType == 'image/jpeg' or contentType == 'image/png':
        # 确保src目录存在
        src_directory = os.path.join(os.getcwd(), 'src')
        os.makedirs(src_directory, exist_ok=True)

        # 保存图片
        file_path = os.path.join(src_directory, f'captcha_{index}.png')
        with open(file_path, 'wb') as f:
            f.write(response.content)
            print(f'图片 {index} 保存成功:', file_path)

        image = cv2.imread(file_path)

        # 转换为灰度图像
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # 平滑图像以去除噪声
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # 自适应阈值进行二值化
        binary = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2)

        # 使用形态学操作去除干扰线
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        denoised = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

        # 进一步处理以去除干扰线
        contours, _ = cv2.findContours(denoised, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            if cv2.contourArea(contour) < 100:
                cv2.drawContours(denoised, [contour], -1, (0, 0, 0), -1)

        # 保存处理后的图像以进行调试
        processed_path = os.path.join(src_directory, f'processed_{index}.png')
        cv2.imwrite(processed_path, denoised)
        print(f'处理后的图片 {index} 保存成功:', processed_path)

        # 使用 Tesseract 进行识别
        custom_config = r'--oem 3 --psm 8 -c tessedit_char_whitelist=0123456789'
        text = pytesseract.image_to_string(denoised, config=custom_config)

        print(f"识别结果 {index}: {text}")
        return text
    else:
        print(f'文件 {index} 不是图片')
        return None



def main(url, num_requests):
    results = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(download_and_process_captcha, url, i) for i in range(num_requests)]
        for future in futures:
            result = future.result()
            results.append(result)

    print("所有识别结果:", results)

if __name__ == '__main__':
    ss = '007x'
    print(ss[:-1])
    #import json
    #import requests
    #response = requests.get('https://b1.p9ht2753.xyz/Member/GetNetSpeed?jsonp=callback4&_=1728057350429', verify=False)
    #print(response.content)

    #one_bet_limit, one_item_limit = Util.buildeLimit('1')
    #print(one_bet_limit, one_item_limit)

    # # 待识别的验证码图片，转化为Base64图片
    # img = 'iVBORw0KGgoAAAANSUhEUgAAAGQAAAAoBAMAAAD6VkJwAAAAKlBMVEX///9lZf7r6/6ysv6env6Li/54eP7Fxf7Y2P67u/6Ghv58fP6srP6oqP63SmftAAACl0lEQVQ4jd1Uy3KbMBS9FtjSMsIgmLYLOQ97C24eXUIzIVtogtulMY7bJTiZNEtIM2m2/bT+Ua/AyTgzHtvddNEzY4Mu5+g+JYD/H+xoevd3ChJwzn0SistyW0nfLAfH9mN2OOrWO9ztbpTEOfLemPhWuAA05vzTBoXehcE9e2uQE8kcoOmXp+/xx/WSjkFSnr4zOnwCGXhDNNGZXCvpjTUrFPOU744g1B3YS87hYLJWUvlUYCB7Q6hkUpS6SNJvkKyVeC4EonmT0ykZ5UDispevolJrXj/jEiDA3/7Mpqahq5C0iR6tkrQFz5AJaeMJwlNZ/HarevsMa7cCLX8Q83NJLKAnKWqnWO4qD5sQcbUqbaQ9pCY1IeCq7aN5O6rKZPFtZf4enJZAvPc28GuJ6wOx2y3kdJ3kinFxLltnBrNUMYbQ948L2VCfpc/YO5uqqbI154ZbabFDVVgxL7Vxr3IL5RDCl1x21N++OA1xBqnRjoAdZ1WEHQfmdPx+1LsZd3ykMJs+V4wrzDDtwof2uOfXMbgdQ22gcSGLe4cpl/2oVjaSFm/QhZZbWR/QFuS9sQqTXOcQ4KAUX58eTByEpUxivoQMOykrtaOH6VEbS0BiLnKYNSHVCtJlpnx8pVuDWoJZj4E4enTFrDkanfV0Bcwa5ynTJrYm+DTOscLp4lNz5G9FElimGroXia8q36U21ngQZ8Csn+JV18hhciEDa8miR5UE6uhXtTdVMb5iaEm5tMAW5xhdK3CLYWPYeHsxQ7OJlxe/ylt+sYm8wCWG8hXCAOBHLDZcPgtULsML2EzxRJIbsZmPqOeWOngiP0vwtgvNMw8jbCeeSHESy60kLEzsusDkqD7A2yEWze5sOyc1tdya+k/wB57of1BlAlUxAAAAAElFTkSuQmCC'
    #
    # # 接口 全局headers
    # headers = {
    #     'Content-Type': 'application/json'
    # }
    # # 登录验证码识别接口
    # resp = requests.post('http://51learn.vip:3001/pub/login',
    #                      data=json.dumps({'username': 'moyuzhang', 'pwd': 'Aa112233'}), headers=headers)
    # # 登录接口返回
    # print('#登录接口返回')
    # print(resp.json())
    # token = resp.json()['data']['authentication']
    # print('#token')
    # print(token)
    # # 头部加入token
    # headers['Authorization'] = 'Bearer %s' % token
    #
    # # 开始验证码图片识别
    # resp = requests.post('http://51learn.vip:3001/yzm/letter_number/reg', data=json.dumps({'captchaData': img}),
    #                      headers=headers)
    # print('#验证码识别接口返回')
    # print(resp.json())
    # # 识别结果
    # print('#识别结果')
    # print(resp.json()['data'])


