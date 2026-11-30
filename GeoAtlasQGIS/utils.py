from qgis.core import *
import requests
from math import atan, pi, sqrt
from shapely import geometry
import traceback
import urllib.parse
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_map_layer_type = getattr(QgsMapLayer, "LayerType", QgsMapLayer)
VECTOR_LAYER_TYPE = _map_layer_type.VectorLayer

_geometry_type = getattr(QgsWkbTypes, "GeometryType", QgsWkbTypes)
POINT_GEOMETRY_TYPE = _geometry_type.PointGeometry
LINE_GEOMETRY_TYPE = _geometry_type.LineGeometry

_message_level = getattr(Qgis, "MessageLevel", Qgis)
MESSAGE_INFO = _message_level.Info
MESSAGE_WARNING = _message_level.Warning
MESSAGE_CRITICAL = _message_level.Critical

GEOATLAS_TLS_VERIFICATION_DISABLED_HOSTS = {
    'data.geo.dk',
    'datau.geo.dk',
    'datat.geo.dk',
    'datapp.geo.dk',
    'localhost',
}

def add_layer_to_group(layer, groupname='GAL'):
    i = QgsProject.instance()
    r = i.layerTreeRoot()
    if r.findGroup(groupname) is None:
        r.insertGroup(0, groupname)
    if layer is not None and layer.isValid():
        r.findGroup(groupname).insertChildNode(0, QgsLayerTreeLayer(layer))

def transformToProjection(projection, coords, layer):
    if layer.crs().postgisSrid() == projection:
        return coords
    
    crsDest = QgsCoordinateReferenceSystem(projection)
    xform = QgsCoordinateTransform()
    xform.setSourceCrs(layer.crs())
    xform.setDestinationCrs(QgsCoordinateReferenceSystem(crsDest))
    if isinstance(coords, list):
        coords = reduceTo2dList(coords)
    newCoords = coords
    if isinstance(coords[0], list):
        coords = reduceTo2dList(coords)
        for i, point in enumerate(coords):
            pt = xform.transform(point[0], point[1])
            newCoords[i] = [pt.x(),pt.y()]
    elif str(type(coords).__name__) == "QgsPointXY":
        newCoords = xform.transform(coords)
    else:
        pt = xform.transform(coords[0], coords[1])
        newCoords[0] = [pt.x(),pt.y()]
    return (newCoords)


def reduceTo2dList(largeList):
    #Reduces any list to a 2d list, through the zeroth element in each. 
    if not isinstance(largeList, list):
        raise ValueError('List of Coordinates was not a list as expected')
    if isinstance(largeList[0][0], list):
        return reduceTo2dList(largeList[0])
    else:
        return largeList

def debugMsg(message):
    #Puts text in the logs.
    QgsMessageLog.logMessage(
        str(message), tag="GeoAtlas", level=MESSAGE_INFO
    )

def add_service_token_to_url(url, service_token):
    if not url or not service_token:
        return url

    parsed_url = urllib.parse.urlparse(url)
    query_items = urllib.parse.parse_qsl(parsed_url.query, keep_blank_values=True)
    query_items = [item for item in query_items if item[0].lower() != 'servicetoken']
    query_items.append(('serviceToken', service_token))
    return urllib.parse.urlunparse(parsed_url._replace(query=urllib.parse.urlencode(query_items, doseq=True)))

def get_requests_verify_kwarg(url, usersettings=None):
    parsed_url = urllib.parse.urlparse(url or '')
    if parsed_url.scheme != 'https':
        return {}

    host = (parsed_url.hostname or '').lower()
    if host in GEOATLAS_TLS_VERIFICATION_DISABLED_HOSTS:
        return {'verify': False}
    return {}

class GeoBoundingBox:
        def __init__(self, min_x, min_y, max_x, max_y):
                self.min_x = min_x
                self.min_y = min_y              
                self.max_x = max_x
                self.max_y = max_y

        def contains_point(self, x, y):
                return (x > self.min_x and x < self.max_x and y > self.min_y and y < self.max_y)

        def to_string(self):
            return (str(self.min_x) + ',' + str(self.min_y) + ',' + str(self.max_x) + ',' + str(self.max_y))

class GeoPoint:
        def __init__(self, x, y):
                self.x = x
                self.y = y

        def to_string(self):
            return (str(self.x) + ',' + str(self.y))

SAVEDMODELS = None

def reset_saved_models_cache():
    global SAVEDMODELS
    SAVEDMODELS = None

def getModelsFromCoordList(coordinates, apikey, base_url='https://data.geo.dk'):
    # Later on using WFS models might be useful, as it allows for greater accuracy but add high time cost
    global SAVEDMODELS
    if SAVEDMODELS is None:
        url = add_service_token_to_url(f"{base_url}/api/v3/geomodel?geoareaid=1", apikey)
        response = requests.get(
            url,
            timeout=30,
            **get_requests_verify_kwarg(url),
        )
        response.raise_for_status()
        saved_models = response.json()
        if not isinstance(saved_models, list):
            raise ValueError("The geomodel service returned an unexpected response")
        SAVEDMODELS = saved_models
    models = []
    #Request the models for each point
    for model in SAVEDMODELS:
        if not isinstance(model, dict):
            debugMsg(f"Skipping invalid geomodel entry: {model!r}")
            continue

        bboxdict = model.get('BoundingBox')
        if not isinstance(bboxdict, dict):
            debugMsg(
                "Skipping geomodel with no bounding box: "
                f"{model.get('ID')} - {model.get('Name')}"
            )
            continue

        try:
            bbox = GeoBoundingBox(
                float(bboxdict["MinX"]),
                float(bboxdict["MinY"]),
                float(bboxdict["MaxX"]),
                float(bboxdict["MaxY"]),
            )
            if any(
                value is None
                for value in (
                    bbox.min_x,
                    bbox.min_y,
                    bbox.max_x,
                    bbox.max_y,
                )
            ):
                raise ValueError("bounding box contains null values")
        except (KeyError, TypeError, ValueError) as exc:
            debugMsg(
                "Skipping geomodel with an invalid bounding box: "
                f"{model.get('ID')} - {model.get('Name')} ({exc})"
            )
            continue

        for coord in coordinates:
            if bbox.contains_point(coord[0], coord[1]):
                models.append(model)
                break
    if len(models) == 0:
        debugMsg(("No models for this area: ", coordinates))
    models.append({'ID': -1, 'Name': 'DHM/Terræn Model, 0.4m'}) # Always add terrain model as fallback
    return models
    #If there is no models in the lists, then we couldnt find any.

def get_models_for_bounding_box(bbox, apikey, base_url='https://data.geo.dk'):
    url = f"{base_url}/api/v3/geomodel?geoareaid=1&bbox=" + bbox.to_string()
    url = add_service_token_to_url(url, apikey)
    message = requests.get(url, timeout=30, **get_requests_verify_kwarg(url))
    return message.json()

def get_models_for_point(point, elemdict, apikey, base_url='https://data.geo.dk'):
    url = f"{base_url}/api/v3/geomodel?geoareaid=1&x=" + str(point[0]) + "&y=" + str(point[1])
    url = add_service_token_to_url(url, apikey)
    debugMsg("Requesting models for point with url: " + url)
    models = requests.get(url, timeout=30, **get_requests_verify_kwarg(url)).json()
    if not elemdict:
        debugMsg("Model geometry cache is unavailable, using geomodel API response without polygon filtering")
        return models
    #Construct a polygon of each model by their outer coordinates, and see if the point is within this polygon
    for model in models.copy(): # work on copy, or else python funny moment when removing while iterating
        try:
            elem = elemdict[model['ID']] # Gets string coordinates that makes model
            contained = False
            for e in elem: # Check every part of the model - many are split into multiple polygons 
                geometryPoint = geometry.Point(float(point[0]), float(point[1])) # Construct point from given central coords
                line = geometry.LineString(e) # Make a line of the coordinate pairs
                polygon = geometry.Polygon(line) #Construct a polygon of line
                if polygon.contains(geometryPoint):
                    contained = True
                    break
            if not contained:
                models.remove(model)
        except:
            debugMsg(traceback.format_exc())
            continue
    if len(models) == 0:
        debugMsg(("No models for this area: ", point))

    return models

def getBoundingBox(coordinates):
    minX = coordinates[0][0]
    maxX = coordinates[0][0]
    minY = coordinates[0][1]
    maxY = coordinates[0][1]
    for coord in coordinates:
        minX = min(minX, coord[0])
        minY = min(minY, coord[1])
        maxX = max(maxX, coord[0])
        maxY = max(maxY, coord[1])
    return minX, minY, maxX, maxY


#Quick maths
def getDistanceOfLine(coords):
    distance = 0
    try:
        distance = sqrt((coords[-1][1]-coords[0][1])**2+(coords[-1][0]-coords[0][0])**2)
    except:
        debugMsg("error when calculating distance of line, defaulting to 0")
    finally:
        return distance


def getRotationOfLine(coords):
    angle = 0
    try:
        angle = atan((coords[-1][1]-coords[0][1])/(coords[-1][0]-coords[0][0])) * 180 / pi
    except:
        debugMsg("error when calculating rotation of line, defaulting to 0") 
    finally:
        return angle


def layerIsVector(layer):
    if layer is not None: # Might give problems? Not sure. Dont see why but u never know
        if (
            layer.type() == VECTOR_LAYER_TYPE
            and layer.geometryType()
            == LINE_GEOMETRY_TYPE
        ):
            return True
    return False
