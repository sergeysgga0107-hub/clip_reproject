from unittest.mock import MagicMock, patch

import pytest

from processor import Processor, Qgis


class TestProcessorLoadBoundary:
    def test_valid_layer(self, mock_vector_layer):
        with patch("processor.QgsVectorLayer", return_value=mock_vector_layer):
            result = Processor.load_boundary("/fake/admin.shp")
            assert result is mock_vector_layer

    def test_invalid_layer(self, mock_vector_layer):
        mock_vector_layer.isValid.return_value = False

        with (
            patch("processor.QgsVectorLayer", return_value=mock_vector_layer),
            pytest.raises(ValueError, match="Не удалось открыть"),
        ):
            Processor.load_boundary("/fake/admin.shp")

    def test_invalid_geometry(self, mock_vector_layer):
        mock_vector_layer.geometryType.return_value = 1

        with (
            patch("processor.QgsVectorLayer", return_value=mock_vector_layer),
            pytest.raises(ValueError, match="полигональным"),
        ):
            Processor.load_boundary("/fake/admin.shp")

    def test_invalid_crs(self, mock_vector_layer):
        mock_vector_layer.crs.return_value.isValid.return_value = False

        with (
            patch("processor.QgsVectorLayer", return_value=mock_vector_layer),
            pytest.raises(ValueError, match="Не определена"),
        ):
            Processor.load_boundary("/fake/admin.shp")


class TestProcessorSelectTerritory:
    def test_one_selected(self, mock_vector_layer):
        with patch("processor.QgsExpression") as expression:
            expression.quotedColumnRef.return_value = '"ref"'
            expression.quotedString.return_value = "'RU-NVS'"

            result = Processor.select_territory(mock_vector_layer, "ref", "RU-NVS")

        mock_vector_layer.selectByExpression.assert_called_once_with(
            """to_string("ref") = 'RU-NVS'"""
        )
        assert result is mock_vector_layer.materialize.return_value

    @pytest.mark.parametrize("count", [0, 3])
    def test_wrong_selection_count(self, mock_vector_layer, count):
        mock_vector_layer.selectedFeatureCount.return_value = count

        with pytest.raises(ValueError, match=f"Найдено: {count}"):
            Processor.select_territory(mock_vector_layer, "ref", "RU")

    def test_missing_field(self, mock_vector_layer):
        mock_vector_layer.fields.return_value.indexFromName.return_value = -1

        with pytest.raises(ValueError, match="Поле не найдено"):
            Processor.select_territory(mock_vector_layer, "wrong", "RU")


class TestProcessorInputLayers:
    def test_load_line_and_polygon(self, tmp_path, mock_vector_layer):
        (tmp_path / "buildings.shp").touch()
        (tmp_path / "roads.shp").touch()

        line = MagicMock()
        line.isValid.return_value = True
        line.geometryType.return_value = 1
        line.crs.return_value = mock_vector_layer.crs.return_value

        detail = MagicMock()
        detail.type.return_value = Qgis.LayerType.Vector

        with (
            patch("processor.QgsProviderRegistry") as registry,
            patch("processor.QgsVectorLayer", side_effect=[mock_vector_layer, line]),
        ):
            registry.instance.return_value.querySublayers.return_value = [detail]

            layers = Processor.load_input_layers(
                str(tmp_path), "/fake/admin.shp", mock_vector_layer
            )

        assert layers == [mock_vector_layer, line]


class TestProcessorClipAndReproject:
    def test_operations(self, mock_vector_layer, mock_processing_run, tmp_path):
        feedback = MagicMock()
        target_crs = MagicMock()
        output = str(tmp_path / "result.gpkg")

        with patch("processor.QgsVectorLayer", return_value=mock_vector_layer):
            result = Processor.process_layer(
                mock_vector_layer, MagicMock(), target_crs, output, feedback
            )

        calls = mock_processing_run.run.call_args_list
        assert len(calls) == 2
        assert calls[0].args[0] == "native:clip"
        assert calls[1].args[0] == "native:reprojectlayer"
        assert result is mock_vector_layer

    def test_clip_error(self, mock_vector_layer, mock_processing_run):
        mock_processing_run.run.side_effect = Exception("Test error")

        with pytest.raises(RuntimeError, match="Ошибка обрезки"):
            Processor.process_layer(
                mock_vector_layer, MagicMock(), MagicMock(), "out.gpkg", MagicMock()
            )

    def test_progress_reaches_100(self, mock_vector_layer, tmp_path):
        processor = Processor()
        feedback = MagicMock()
        params = {"result_dir": str(tmp_path), "show_results": False}

        with (
            patch.object(
                processor,
                "validate_params",
                return_value=(
                    mock_vector_layer,
                    MagicMock(),
                    [mock_vector_layer, mock_vector_layer],
                    MagicMock(),
                ),
            ),
            patch.object(processor, "process_layer") as process_layer,
        ):
            result = processor.process(params, feedback)

        assert process_layer.call_count == 2
        assert result["saved_count"] == 2
        feedback.setProgress.assert_called_with(100)
