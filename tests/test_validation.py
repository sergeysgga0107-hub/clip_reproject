from unittest.mock import MagicMock, patch

import pytest

from processor import Processor


@pytest.fixture
def valid_params(tmp_path):
    osm_dir = tmp_path / "osm"
    osm_dir.mkdir()
    (osm_dir / "roads.shp").touch()

    boundary = tmp_path / "admin.shp"
    boundary.touch()

    return {
        "osm_dir": str(osm_dir),
        "boundary_path": str(boundary),
        "field_name": "ref",
        "field_value": "RU-NVS",
        "epsg": "20909",
        "result_dir": str(tmp_path / "result"),
        "show_results": False,
    }


@pytest.fixture
def valid_crs():
    with patch("processor.QgsCoordinateReferenceSystem") as crs_class:
        crs = crs_class.fromEpsgId.return_value
        crs.isValid.return_value = True
        crs.isGeographic.return_value = False
        crs.description.return_value = "GSK-2011 / Gauss-Kruger"
        yield crs


@pytest.fixture
def validated_processor(mock_vector_layer):
    processor = Processor()

    with (
        patch.object(processor, "load_boundary", return_value=mock_vector_layer),
        patch.object(processor, "select_territory", return_value=MagicMock()),
        patch.object(processor, "load_input_layers", return_value=[mock_vector_layer]),
    ):
        yield processor


class TestValidation:
    def test_valid_params(self, valid_params, valid_crs, validated_processor):
        result = validated_processor.validate_params(valid_params)
        assert len(result) == 4
        assert result[3] is valid_crs

    def test_missing_osm_directory(self, valid_params):
        valid_params["osm_dir"] = ""

        with pytest.raises(ValueError, match="существующую папку OSM"):
            Processor().validate_params(valid_params)

    def test_empty_osm_directory(self, valid_params, tmp_path):
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        valid_params["osm_dir"] = str(empty_dir)

        with pytest.raises(ValueError, match="хотя бы один файл SHP"):
            Processor().validate_params(valid_params)

    def test_missing_boundary(self, valid_params):
        valid_params["boundary_path"] = ""

        with pytest.raises(ValueError, match="границ не найден"):
            Processor().validate_params(valid_params)

    @pytest.mark.parametrize("field", ["field_name", "field_value"])
    def test_empty_attribute(self, valid_params, field):
        valid_params[field] = ""

        with pytest.raises(ValueError, match="Заполните имя поля"):
            Processor().validate_params(valid_params)

    @pytest.mark.parametrize("epsg", ["abc", "", "12.5"])
    def test_invalid_epsg(self, valid_params, epsg):
        valid_params["epsg"] = epsg

        with pytest.raises(ValueError, match="EPSG должен быть целым числом"):
            Processor().validate_params(valid_params)

    @pytest.mark.parametrize("epsg", ["0", "-1"])
    def test_non_positive_epsg(self, valid_params, epsg):
        valid_params["epsg"] = epsg

        with pytest.raises(ValueError, match="положительным"):
            Processor().validate_params(valid_params)

    def test_nonexistent_crs(self, valid_params, valid_crs):
        valid_crs.isValid.return_value = False

        with pytest.raises(ValueError, match="не существует"):
            Processor().validate_params(valid_params)

    def test_wrong_crs(self, valid_params, valid_crs):
        valid_crs.description.return_value = "WGS 84"

        with pytest.raises(ValueError, match="ГСК-2011"):
            Processor().validate_params(valid_params)

    def test_empty_result_directory(self, valid_params, valid_crs, validated_processor):
        valid_params["result_dir"] = ""

        with pytest.raises(ValueError, match="папку результатов"):
            validated_processor.validate_params(valid_params)

    def test_unwritable_result(self, valid_params, valid_crs, validated_processor, tmp_path):
        existing_file = tmp_path / "file.txt"
        existing_file.touch()
        valid_params["result_dir"] = str(existing_file)

        with pytest.raises(ValueError, match="Не удалось создать папку"):
            validated_processor.validate_params(valid_params)
