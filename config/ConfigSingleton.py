from cryptography.fernet import Fernet
import configparser
import os

class ConfigSingleton:
    _instance = None

    @staticmethod
    def getInstance():
        if ConfigSingleton._instance is None:
            ConfigSingleton()
        return ConfigSingleton._instance

    def __init__(self):
        if ConfigSingleton._instance is not None:
            raise Exception("This class is a singleton!")
        else:
            ConfigSingleton._instance = self
            self.config_file = "config.ini"
            self.key_file = "secret.key"
            self.cipher = None
            self.config = configparser.ConfigParser()
            self.load_key()
            self.load_config()

    def load_key(self):
        if os.path.exists(self.key_file):
            with open(self.key_file, 'rb') as key_file:
                key = key_file.read()
        else:
            key = Fernet.generate_key()
            with open(self.key_file, 'wb') as key_file:
                key_file.write(key)
        self.cipher = Fernet(key)

    def load_config(self):
        if os.path.exists(self.config_file):
            with open(self.config_file, 'rb') as config_file:
                encrypted_data = config_file.read()
                decrypted_data = self.cipher.decrypt(encrypted_data).decode()
                self.config.read_string(decrypted_data)

    def save_config(self):
        config_string = self.config_to_string()
        encrypted_data = self.cipher.encrypt(config_string.encode())
        with open(self.config_file, 'wb') as config_file:
            config_file.write(encrypted_data)

    def config_to_string(self):
        config_string = ""
        for section in self.config.sections():
            config_string += f"[{section}]\n"
            for key, val in self.config.items(section):
                config_string += f"{key} = {val}\n"
        return config_string

    def set_config(self, section, key, value):
        if not self.config.has_section(section):
            self.config.add_section(section)
        self.config.set(section, key, value)
        self.save_config()

    def get_config(self, section, key, default=None):
        if self.config.has_section(section) and self.config.has_option(section, key):
            return self.config.get(section, key)
        return default