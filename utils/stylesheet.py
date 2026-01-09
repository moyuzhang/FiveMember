import os
import re
from PyQt5.QtCore import QFile, QTextStream


def load_stylesheet(stylesheet_file):
    """加载QSS样式表文件"""
    try:
        script_dir = os.path.dirname(os.path.realpath(__file__))
        project_root = os.path.dirname(script_dir)
        # 样式表文件在 resources/ 目录
        file_path = os.path.join(project_root, 'resources', stylesheet_file)
        file = QFile(file_path)
        if not file.exists():
            raise FileNotFoundError(f"QSS file '{stylesheet_file}' not found.")

        if not file.open(QFile.ReadOnly | QFile.Text):
            raise IOError(f"Unable to open QSS file '{stylesheet_file}'.")

        stream = QTextStream(file)
        stylesheet = stream.readAll()

        # 将相对路径转换为绝对路径
        def replace_url(match):
            url_path = match.group(1)
            # 跳过已经是绝对路径或资源路径的URL
            if url_path.startswith(('/', ':', 'http', 'data:')):
                return match.group(0)
            # 转换为绝对路径
            abs_path = os.path.join(project_root, url_path).replace('\\', '/')
            return f'url({abs_path})'

        stylesheet = re.sub(r'url\(([^)]+)\)', replace_url, stylesheet)
        return stylesheet
    except Exception as e:
        print(f"Error loading stylesheet: {e}")
        return ""
