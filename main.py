"""
账户搬运工 - 主入口
"""
import os
import sys
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtGui import QIcon

from utils import load_stylesheet
from ui import MainWindou


def main():
    app = QApplication(sys.argv)

    # 设置应用程序图标
    script_dir = os.path.dirname(os.path.realpath(__file__))
    icon_path = os.path.join(script_dir, 'resources', 'app_icon.ico')
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    stylesheet = load_stylesheet('style.qss')
    if stylesheet:
        app.setStyleSheet(stylesheet)
    else:
        QMessageBox.warning(None, "Warning",
                            "Failed to load stylesheet. The application will run without custom styles.")
    main_window = MainWindou()
    main_window.setWindowTitle("账户搬运工")
    main_window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
