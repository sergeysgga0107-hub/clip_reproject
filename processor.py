# -*- coding: utf-8 -*-
"""ClipReproject — модуль обработки геоданных.

Валидация, геообработка, обработка ошибок,
журналирование и отображение прогресса.
"""

import os
import tempfile
import traceback

from qgis import processing
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsExpression,
    QgsFeatureRequest,
    QgsMessageLog,
    QgsProcessingFeedback,
    QgsProcessingMultiStepFeedback,
    QgsProject,
    QgsProviderRegistry,
    QgsVectorLayer,
    QgsWkbTypes,
)


class Processor:
    """Обрабатывает пространственные данные независимо от интерфейса."""

    LOG_TAG = "ClipReproject"

    @classmethod
    def log(cls, message, level=Qgis.Info):
        """Записывает сообщение в журнал QGIS.

        Args:
            message: Текст сообщения.
            level: Уровень важности сообщения.
        """
        QgsMessageLog.logMessage(message, cls.LOG_TAG, level)

    def process(self, params, feedback=None):
        """Выполняет выбор территории, обрезку и перепроецирование.

        Args:
            params: Словарь входных параметров обработки.
            feedback: Объект обратной связи для отображения прогресса.

        Returns:
            Словарь с количеством сохранённых слоёв, каталогом
            результатов и названием целевой системы координат.

        Raises:
            RuntimeError: При ошибке проверки или обработки данных.
        """
        feedback = feedback if feedback is not None else QgsProcessingFeedback()
        output_dir = None
        saved_count = 0

        try:
            self.log("Начало обработки данных OSM.")

            boundary, mask, layers, target_crs = self.validate_params(params)
            result_dir = str(params["result_dir"]).strip()
            total = len(layers)
            steps = QgsProcessingMultiStepFeedback(total * 2, feedback)
            self.log(f"Найдено входных слоёв: {total}")

            output_dir = tempfile.mkdtemp(prefix="result_", dir=result_dir)

            for index, layer in enumerate(layers, start=1):
                progress_before = int((index - 1) / total * 100)

                steps.setCurrentStep((index - 1) * 2)

                message = f"Обработка {index}/{total}: {layer.name()}"

                feedback.setProgressText(message)
                self.log(f"{message} — {progress_before}%")

                output_path = os.path.join(output_dir, f"layer_{index:03d}_gsk2011.gpkg")

                result_layer = self.process_layer(
                    layer, mask, target_crs, output_path, steps, (index - 1) * 2
                )

                if params.get("show_results", True):
                    QgsProject.instance().addMapLayer(result_layer)

                saved_count += 1

                progress = int(index / total * 100)
                feedback.setProgress(progress)

                self.log(f"Слой {index}/{total} сохранён. Прогресс: {progress}%")

            feedback.setProgress(100)
            feedback.setProgressText("Обработка успешно завершена")

            self.log(f"Обработка завершена. Сохранено слоёв: {saved_count}")

            return {
                "saved_count": saved_count,
                "output_dir": output_dir,
                "crs_name": target_crs.description(),
            }

        except Exception as error:
            message = f"Ошибка обработки: {error}\nУспешно сохранено слоёв: {saved_count}"

            if output_dir:
                message += f"\nПапка частичных результатов:\n{output_dir}"

            self.log(message + "\n" + traceback.format_exc(), Qgis.Critical)

            feedback.reportError(message, fatalError=True)

            raise RuntimeError(message) from error

    def validate_params(self, params):
        """Проверяет входные параметры перед обработкой.

        Args:
            params: Словарь путей, атрибутов и кода EPSG.

        Returns:
            Административный слой, выбранную территорию,
            список входных слоёв и целевую систему координат.

        Raises:
            ValueError: Если параметры обработки некорректны.
        """
        osm_dir = str(params.get("osm_dir", "")).strip()
        boundary_path = str(params.get("boundary_path", "")).strip()
        result_dir = str(params.get("result_dir", "")).strip()
        if not os.path.isdir(osm_dir):
            raise ValueError("Укажите существующую папку OSM.")
        if not any(
            n.lower().endswith(".shp") and os.path.isfile(os.path.join(osm_dir, n))
            for n in os.listdir(osm_dir)
        ):
            raise ValueError("В папке OSM должен быть хотя бы один файл SHP.")
        if not os.path.isfile(boundary_path):
            raise ValueError("Файл административных границ не найден.")
        field = str(params.get("field_name", "")).strip()
        value = str(params.get("field_value", "")).strip()
        if not field or not value:
            raise ValueError("Заполните имя поля и значение атрибута.")
        try:
            epsg = int(str(params.get("epsg", "")).strip())
        except (ValueError, TypeError) as error:
            raise ValueError("EPSG должен быть целым числом, например 20909.") from error
        if not 0 < epsg <= 2147483647:
            raise ValueError("EPSG должен быть положительным целым числом.")
        crs = QgsCoordinateReferenceSystem.fromEpsgId(epsg)
        if not crs.isValid():
            raise ValueError("Система координат с таким EPSG не существует.")
        name = crs.description().upper()
        if crs.isGeographic() or not ("GSK-2011" in name or "ГСК-2011" in name):
            raise ValueError("Выберите проекционную систему ГСК-2011.")
        boundary = self.load_boundary(boundary_path)
        mask = self.select_territory(boundary, field, value)
        layers = self.load_input_layers(osm_dir, boundary_path, boundary)
        if not result_dir:
            raise ValueError("Укажите папку результатов.")
        try:
            os.makedirs(result_dir, exist_ok=True)
            with tempfile.TemporaryFile(dir=result_dir) as probe:
                probe.write(b"write-test")
                probe.flush()
        except OSError as error:
            raise ValueError(
                "Не удалось создать папку результатов или записать в неё файл."
            ) from error
        return boundary, mask, layers, crs

    @staticmethod
    def load_boundary(boundary_path):
        """Загружает слой административных границ.

        Args:
            boundary_path: Путь к файлу административных границ.

        Returns:
            Валидный полигональный векторный слой.

        Raises:
            ValueError: Если слой не открывается, имеет неподходящую
                геометрию или неопределённую систему координат.
        """
        layer = QgsVectorLayer(boundary_path, "Граница территории", "ogr")

        if not layer.isValid():
            raise ValueError("Не удалось открыть административный слой.")

        if layer.geometryType() != QgsWkbTypes.PolygonGeometry:
            raise ValueError("Административный слой должен быть полигональным.")

        if not layer.crs().isValid():
            raise ValueError("Не определена система координат границ.")

        return layer

    @staticmethod
    def select_territory(boundary, field_name, field_value):
        """Выбирает административную территорию по атрибуту.

        Args:
            boundary: Слой административных границ.
            field_name: Название атрибутивного поля.
            field_value: Искомое значение атрибута.

        Returns:
            Векторный слой с выбранной территорией.

        Raises:
            ValueError: Если поле отсутствует или выбрано
                не ровно одно пространственное представление территории.
        """
        if boundary.fields().indexFromName(field_name) == -1:
            raise ValueError("Поле не найдено: " + field_name)

        expression = (
            "to_string("
            + QgsExpression.quotedColumnRef(field_name)
            + ") = "
            + QgsExpression.quotedString(field_value)
        )

        boundary.selectByExpression(expression)

        if boundary.selectedFeatureCount() != 1:
            raise ValueError(
                "Должна быть выбрана ровно одна территория. "
                f"Найдено: {boundary.selectedFeatureCount()}."
            )

        request = QgsFeatureRequest().setFilterFids(boundary.selectedFeatureIds())

        return boundary.materialize(request)

    @staticmethod
    def load_input_layers(osm_dir, boundary_path, boundary):
        """Загружает входные векторные слои SHP и GeoPackage.

        Args:
            osm_dir: Каталог исходных данных OSM.
            boundary_path: Путь к файлу административных границ.
            boundary: Слой административной границы.

        Returns:
            Список подходящих векторных слоёв.

        Raises:
            ValueError: Если слои не открываются, имеют другую
                систему координат или не содержат необходимых геометрий.
        """
        layers = []
        registry = QgsProviderRegistry.instance()

        for filename in sorted(os.listdir(osm_dir)):
            if not filename.lower().endswith((".shp", ".gpkg")):
                continue

            path = os.path.join(osm_dir, filename)

            if os.path.normcase(os.path.realpath(path)) == (
                os.path.normcase(os.path.realpath(boundary_path))
            ):
                continue

            details = registry.querySublayers(path)

            vector_details = [item for item in details if item.type() == Qgis.LayerType.Vector]

            if not vector_details:
                raise ValueError("Векторные слои не найдены: " + filename)

            for item in vector_details:
                layer = QgsVectorLayer(item.uri(), item.name(), item.providerKey())

                if not layer.isValid():
                    raise ValueError("Не удалось открыть слой: " + item.name())

                if layer.geometryType() not in (
                    QgsWkbTypes.PointGeometry,
                    QgsWkbTypes.LineGeometry,
                    QgsWkbTypes.PolygonGeometry,
                ):
                    continue

                if not layer.crs().isValid():
                    raise ValueError("Не определена СК слоя: " + item.name())

                if layer.crs() != boundary.crs():
                    raise ValueError("Системы координат не совпадают: " + item.name())

                layers.append(layer)

        if not layers:
            raise ValueError("В папке нет подходящих векторных слоёв.")

        geometry_types = {layer.geometryType() for layer in layers}

        if not {
            QgsWkbTypes.LineGeometry,
            QgsWkbTypes.PolygonGeometry,
        }.issubset(geometry_types):
            raise ValueError("Нужен минимум один линейный и один полигональный слой.")

        return layers

    @staticmethod
    def process_layer(layer, mask, target_crs, output_path, feedback, step=0):
        """Обрезает слой и перепроецирует результат в целевую CRS.

        Args:
            layer: Исходный векторный слой.
            mask: Полигон выбранной территории для обрезки.
            target_crs: Целевая система координат ГСК-2011.
            output_path: Путь сохранения итогового слоя.
            feedback: Объект обратной связи для прогресс-бара.
            step: Начальный номер шага обработки.

        Returns:
            Перепроецированный векторный слой.

        Raises:
            RuntimeError: При ошибке обрезки, перепроецирования
                или открытия результирующего слоя.
        """
        try:
            feedback.setProgressText("Обрезка: " + layer.name())

            clipped = processing.run(
                "native:clip",
                {
                    "INPUT": layer,
                    "OVERLAY": mask,
                    "OUTPUT": "TEMPORARY_OUTPUT",
                },
                feedback=feedback,
            )["OUTPUT"]

        except Exception as error:
            raise RuntimeError(f"Ошибка обрезки слоя {layer.name()}: {error}") from error

        try:
            feedback.setCurrentStep(step + 1)
            feedback.setProgressText("Перепроецирование: " + layer.name())

            processing.run(
                "native:reprojectlayer",
                {
                    "INPUT": clipped,
                    "TARGET_CRS": target_crs,
                    "OUTPUT": output_path,
                },
                feedback=feedback,
            )

        except Exception as error:
            raise RuntimeError(f"Ошибка перепроецирования слоя {layer.name()}: {error}") from error

        result_layer = QgsVectorLayer(output_path, layer.name() + "_ГСК2011", "ogr")

        if not result_layer.isValid():
            raise RuntimeError("Не удалось открыть результат: " + output_path)

        return result_layer
