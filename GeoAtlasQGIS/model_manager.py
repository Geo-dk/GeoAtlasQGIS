import requests
import tempfile
import os
import json
from json import JSONDecodeError
from qgis.core import QgsProject, QgsVectorLayer, QgsCoordinateReferenceSystem

from .utils import debugMsg, add_layer_to_group, add_service_token_to_url, get_requests_verify_kwarg

class ModelManager:
    def __init__(self, geo_qgis):
        self.geo_qgis = geo_qgis
        self.elemdict = None

    def _looks_like_valid_json_file(self, model_path):
        if not os.path.exists(model_path):
            return False
        try:
            with open(model_path, encoding='utf-8') as fh:
                prefix = fh.read(64).lstrip()
        except OSError:
            return False
        return prefix.startswith('{') or prefix.startswith('[')

    def addModelsToMap(self, createonlyfile=False):
        if createonlyfile:
            debugMsg("Creating models.json file")
        else:
            debugMsg("Adding models to map")
        base_url = self.geo_qgis.settings.get_geo_base_url()
        url = add_service_token_to_url(
            f"{base_url}/api/v3/geomodel?geoareaid=1&format=geojson",
            self.geo_qgis.apiKeyGetter.getApiKey()
        )
        try:
            r = requests.get(url, timeout=15, **get_requests_verify_kwarg(url, self.geo_qgis.settings))
        except requests.RequestException as exc:
            debugMsg(f"Failed to fetch models from '{base_url}': {exc}")
            return False
        if r.status_code != 200:
            debugMsg(f"Failed to fetch models from '{base_url}': HTTP {r.status_code}")
            return False

        raw_content = r.content.decode('utf-8', errors='replace').strip()
        if not raw_content:
            debugMsg(f"Failed to fetch models from '{base_url}': empty response body")
            return False

        json_content = raw_content
        if raw_content.startswith('"') and raw_content.endswith('"'):
            json_content = raw_content.replace('\\"', '"')[1:-1]

        try:
            parsed_json = json.loads(json_content)
        except JSONDecodeError as exc:
            debugMsg(f"Failed to parse models response from '{base_url}': {exc}")
            return False
        
        tmppath = str(tempfile.gettempdir()) + os.sep + "GeoAtlas" + os.sep
        if not os.path.exists(tmppath):
            os.makedirs(tmppath)

        jsonpath = os.path.realpath(tmppath + "models.json")
        with open(jsonpath, "w", encoding="utf-8") as file:
            json.dump(parsed_json, file)

        if not createonlyfile:
            vlayer = QgsVectorLayer(jsonpath, "GAL - Models", "ogr")
            vlayer.setCrs(QgsCoordinateReferenceSystem("EPSG:25832"))  # needs to be done to make sure its not displayed in some other default CRS
            
            if vlayer.isValid():
                # Set style with: vlayer.renderer().symbol().symbolLayers()[0].
                # Documented here: https://qgis.org/api/classQgsSimpleFillSymbolLayer.html
                # Remove fill and only have outline.
                vlayer.renderer().symbol().symbolLayers()[0].setBrushStyle(0)
                QgsProject.instance().addMapLayer(vlayer, False)
                add_layer_to_group(vlayer)
        if self.elemdict is None:
            self.createElemDict()
        return True

    def createElemDict(self):
        tmppath = str(tempfile.gettempdir()) + os.sep + "GeoAtlas" + os.sep
        if not os.path.exists(tmppath):
            os.makedirs(tmppath)

        model_path = tmppath + 'models.json'
        try:
            with open(model_path, encoding='utf-8') as fh:
                tree = json.load(fh)
        except (OSError, JSONDecodeError) as exc:
            debugMsg(f"Failed to load models.json from '{model_path}': {exc}")
            self.elemdict = {}
            return False

        ETdict = {}
        for child in tree.get("features", []):
            id = child['properties']['Id']
            type = child['geometry']['type']
            coordlist = child['geometry']['coordinates']
            if type == 'MultiPolygon':
                coordlist = [item for sublist in coordlist for item in sublist]  # flatten one level
            ETdict[id] = coordlist
        
        self.elemdict = ETdict
        return True

    def ensureElemDict(self, force_refresh=False):
        if self.geo_qgis.apiKeyGetter.getApiKey() is None:
            return

        model_path = str(tempfile.gettempdir()) + os.sep + "GeoAtlas" + os.sep + 'models.json'
        file_exists = os.path.exists(model_path)
        file_size = os.path.getsize(model_path) if file_exists else 0
        file_looks_valid = self._looks_like_valid_json_file(model_path) if file_exists else False

        if file_exists and not file_looks_valid:
            debugMsg(f"Discarding invalid cached models file: '{model_path}'")
            try:
                os.remove(model_path)
            except OSError as exc:
                debugMsg(f"Failed to remove invalid cached models file '{model_path}': {exc}")
            file_exists = os.path.exists(model_path)
            file_size = os.path.getsize(model_path) if file_exists else 0

        if force_refresh:
            self.elemdict = None

        if force_refresh or not file_exists or file_size < 5000:
            # update models if doesn't exist or under 5kb
            refreshed = self.addModelsToMap(createonlyfile=True)
            if force_refresh and not refreshed:
                return False
            file_exists = os.path.exists(model_path)
            file_size = os.path.getsize(model_path) if file_exists else 0
            file_looks_valid = self._looks_like_valid_json_file(model_path) if file_exists else False
        if self.elemdict is None and file_exists and file_size > 5000 and file_looks_valid:
            # create if doesn't exist and model.json is larger than 5kb
            return self.createElemDict()
        return self.elemdict is not None
