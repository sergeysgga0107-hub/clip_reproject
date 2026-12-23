import sys
from unittest.mock import MagicMock, patch

import pytest

qgis_mock = MagicMock()
qgis_core_mock = MagicMock()
qgis_processing_mock = MagicMock()

qgis_mock.core = qgis_core_mock
qgis_mock.processing = qgis_processing_mock

sys.modules["qgis"] = qgis_mock
sys.modules["qgis.core"] = qgis_core_mock
sys.modules["qgis.gui"] = MagicMock()
sys.modules["qgis.analysis"] = MagicMock()
sys.modules["processing"] = qgis_processing_mock
sys.modules["processing.core"] = MagicMock()
sys.modules["processing.core.Processing"] = MagicMock()

sys.modules["PyQt5"] = MagicMock()
sys.modules["PyQt5.QtWidgets"] = MagicMock()
sys.modules["PyQt5.QtCore"] = MagicMock()
sys.modules["PyQt5.QtGui"] = MagicMock()

qgis_core_mock.QgsWkbTypes.PointGeometry = 0
qgis_core_mock.QgsWkbTypes.LineGeometry = 1
qgis_core_mock.QgsWkbTypes.PolygonGeometry = 2


@pytest.fixture
def mock_processing_run():
    """Имитация выполнения алгоритмов QGIS."""
    with patch("processor.processing") as mock_proc:
        mock_proc.run.return_value = {"OUTPUT": "/tmp/result.gpkg"}
        yield mock_proc


@pytest.fixture
def mock_vector_layer():
    """Имитация полигонального векторного слоя."""
    layer = MagicMock()
    layer.isValid.return_value = True
    layer.geometryType.return_value = 2
    layer.selectedFeatureCount.return_value = 1
    layer.selectedFeatureIds.return_value = [1]
    layer.crs.return_value.isValid.return_value = True
    layer.crs.return_value.authid.return_value = "EPSG:4326"
    layer.fields.return_value.indexFromName.return_value = 0
    layer.name.return_value = "test_layer"
    return layer
