# -*- coding: utf-8 -*-
"""Диалоговое окно плагина ClipReproject.

Автор: Makarov Sergey, 2026.
Лицензия: GNU GPL версии 2 или более поздней версии.
Создано на основе шаблона QGIS Plugin Builder.
"""

import os

from qgis.PyQt import QtWidgets, uic
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QIntValidator

from .processor import Processor

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "clip_reproject_dialog_base.ui")
)


class ClipReprojectDialog(QtWidgets.QDialog, FORM_CLASS):
    """Диалог ввода параметров обработки пространственных данных."""

    def __init__(self, parent=None):
        """Инициализирует интерфейс и проверку входных параметров.

        Args:
            parent: Родительское окно QGIS.
        """
        super().__init__(parent)
        self.setupUi(self)
        self.target_epsg.setValidator(QIntValidator(1, 2147483647, self))
        self.show_results = QtWidgets.QCheckBox("Отобразить результаты на карте", self)
        self.show_results.setChecked(True)
        self.validation_status = QtWidgets.QLabel(self)
        self.validation_status.setWordWrap(True)
        self.layout().insertWidget(self.layout().count() - 1, self.show_results)
        self.layout().insertWidget(self.layout().count() - 1, self.validation_status)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self.refresh_validation)
        for widget in (self.osm_path, self.adm_shp, self.result_path):
            widget.fileChanged.connect(self.schedule_validation)
        for widget in (self.field_name, self.field_value, self.target_epsg):
            widget.textChanged.connect(self.schedule_validation)
        self.schedule_validation()

    def get_params(self):
        """Собирает параметры из полей диалогового окна.

        Returns:
            Словарь параметров обработки пространственных данных.
        """
        return {
            "osm_dir": self.osm_path.filePath().strip(),
            "boundary_path": self.adm_shp.filePath().strip(),
            "field_name": self.field_name.text().strip(),
            "field_value": self.field_value.text().strip(),
            "epsg": self.target_epsg.text().strip(),
            "result_dir": self.result_path.filePath().strip(),
            "show_results": self.show_results.isChecked(),
        }

    def schedule_validation(self, *_):
        """Запускает отложенную проверку параметров.

        Args:
            *_: Дополнительные аргументы сигналов Qt.
        """
        self.button_box.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(False)
        self.validation_status.setText("Проверка данных…")
        self.timer.start()

    def validate_inputs(self):
        """Проверяет корректность введённых параметров.

        Returns:
            True, если параметры успешно проверены.

        Raises:
            ValueError: Если входные данные некорректны.
        """
        Processor().validate_params(self.get_params())
        return True

    def refresh_validation(self):
        """Обновляет состояние проверки и доступность кнопки OK.

        Returns:
            True при успешной проверке, иначе False.
        """
        try:
            self.validate_inputs()
        except ValueError as error:
            self.validation_status.setText(str(error))
            valid = False
        except Exception:
            import traceback

            from qgis.core import Qgis

            Processor.log(traceback.format_exc(), Qgis.Critical)
            self.validation_status.setText("Ошибка проверки. Подробности в журнале ClipReproject.")
            valid = False
        else:
            self.validation_status.setText("Данные проверены. Можно запускать обработку.")
            valid = True
        self.button_box.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(valid)
        return valid

    def accept(self):
        """Подтверждает ввод только после успешной проверки данных."""
        self.timer.stop()
        if self.refresh_validation():
            super().accept()
