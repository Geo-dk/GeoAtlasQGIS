from .utils import *
from .ApiKeyGetter import *
from .Crosssection_dialog import CrosssectionDialog
from qgis.PyQt.QtCore import *
from qgis.PyQt.QtGui import *
from qgis.PyQt.QtWidgets import *
from qgis.gui import *
from qgis.core import *
from qgis.PyQt.QtXml import QDomDocument
import base64
import html as html_lib
import os
import getpass
import json
from .virtualBoring_dialog import *
import math
import requests
import math
import processing
from qgis.analysis import QgsNativeAlgorithms
import re

_message_level = getattr(Qgis, "MessageLevel", Qgis)
MESSAGE_WARNING = _message_level.Warning
MESSAGE_CRITICAL = _message_level.Critical

if QgsApplication.processingRegistry().providerById("native") is None:
    QgsApplication.processingRegistry().addProvider(QgsNativeAlgorithms())

DEFAULTLAYERNAME = 'GAL - Lines'


def _remove_consecutive_duplicate_coordinates(coords):
    cleaned_coords = []
    for coord in coords:
        if (
            not cleaned_coords
            or coord[0] != cleaned_coords[-1][0]
            or coord[1] != cleaned_coords[-1][1]
        ):
            cleaned_coords.append(coord)
    return cleaned_coords


class CrosssectionSettings():
    #Used for sending settings for crosssection around. Default values here work
    def __init__(self):
        self.depth = 30
        self.width = 1000
        self.height = 150
        self.modelid = 0
        self.drilldistance = 0
        self.linepoint = 10
        self.pixelsperx = 50
        self.selected_model_name = ''
        self.service_token = None

class Crosssection():
    
    def __init__(self, iface, elemtree, apiKeyGetter, usersettings):
        self.iface = iface
        self.apiKeyGetter = apiKeyGetter
        self.currentModels = None
        self.svgWidget = None
        self.modelid = 0 
        self.workinglayer = None
        self.dlg = None
        self.dirpath = os.path.dirname(os.path.realpath(__file__))
        self.usersettings = usersettings
        self.elemdict = elemtree

    def vectorLineIsSelected(self):
        if layerIsVector(self.iface.activeLayer()) and self.getSelectedLine(self.iface.activeLayer()):
            return True
        return False

    def crossectionExistingLine(self): 
        # If we already have UI, we shouldnt make a new one.
        if self.dlg is None:
            self.makeUI()       
        self.chooseOrMakeAppropriateLayer()
        self.updateCrosssection()

    def createNewLineAndCrossSection(self):
        if self.dlg is None:
            self.makeUI()       
        self.chooseOrMakeAppropriateLayer()
        self.addFeatureAndSectionIt()

    def makeUI(self):
        self.dlg = CrosssectionDialog(self.updateCrosssection)
        self.dock = QDockWidget("Crosssection", self.iface.mainWindow()) 

        self.dock.setWidget(self.dlg)
        self.show_ui()
        self.dlg.setSeportFunction(self.testReport)

    def show_ui(self):
        self.iface.addDockWidget(
            Qt.DockWidgetArea.BottomDockWidgetArea,
            self.dock,
        )

    def addFeatureAndSectionIt(self):
        # Go into editing mode.
        self.getworkinglayer().startEditing()
        # Change the mouse mode to adding feature.
        self.iface.actionAddFeature().trigger()
        #Make it update crossection when its done.
        # By having the tool call when feature is done.
        self.featureTool = self.iface.mapCanvas().mapTool()
        # TODO: Fix that both of these removes the connections.
        self.iface.mapCanvas().mapTool().deactivated.connect(self.removeFeatureConnect)
        self.getworkinglayer().featureAdded.connect(self.crossSectionLastAdded)
        
    def removeFeatureConnect(self):
        #TODO: Fix that this gets called without anythign to disconnect
        try:
            self.getworkinglayer().featureAdded.disconnect(self.crossSectionLastAdded)
        except (TypeError, RuntimeError) as exc:
            debugMsg(f"Could not disconnect featureAdded signal: {exc}")
        try:
            self.featureTool.deactivated.disconnect(self.removeFeatureConnect)
        except (TypeError, RuntimeError) as exc:
            debugMsg(f"Could not disconnect deactivated signal: {exc}")

    def crossSectionLastAdded(self, fid):
        # The featureid (fid) comes from the feature being added.
        self.getworkinglayer().selectByIds([fid])
        self.iface.actionSelect().trigger()
        #self.getworkinglayer().commitChanges()
        # Save the changes and update the crosssection view
        self.removeFeatureConnect()
        self.updateCrosssection()

    def getworkinglayer(self):
        if self.workinglayer is None:
            self.workinglayer = self.iface.activeLayer()
        return self.workinglayer

    def updateCrosssection(self):
        # All the ifs are to check if the line is usable for getting cordinate info out
        # Could be much prettier
        # TODO: Make pretty
        if layerIsVector(self.getworkinglayer()):
            self.line = self.getSelectedLine(self.getworkinglayer())
            if self.line and hasattr(self.line, '__geo_interface__'):
                line = self.line.__geo_interface__
                if (self.line.__geo_interface__["geometry"]["type"] == 'LineString' or self.line.__geo_interface__["geometry"]["type"] == 'MultiLineString'):
                    #Get the coordinates from selected features.
                    self.crossectionFromLine(self.line)
                else:
                    self.iface.messageBar().pushMessage("Warning:", "Selected Line is not valid", level=MESSAGE_WARNING, duration=5)
            else:
                # Might be incorrect to call this here.
                self.addFeatureAndSectionIt()
        else:
            self.iface.messageBar().pushMessage("Warning:", "No line selected or wrong layer selected.", level=MESSAGE_WARNING, duration=5)

    def chooseOrMakeAppropriateLayer(self):
        # Looks for a the layer to work on, so we dont clutter the project
        if layerIsVector(self.iface.activeLayer()):
            self.workinglayer = self.iface.activeLayer()
            return
        layers = QgsProject.instance().mapLayersByName(DEFAULTLAYERNAME)
        if layers is not None and len(layers) > 0 and layerIsVector(layers[0]):
            self.workinglayer = layers[0]
            self.iface.setActiveLayer(layers[0])
        else: 
            self.makeLayer()
        

    def makeLayer(self):
        layer = QgsVectorLayer("multilinestring?crs=epsg:25832", DEFAULTLAYERNAME, "memory")
        layer.renderer().symbol().setColor(QColor.fromRgb(35, 35, 255))
        layer.renderer().symbol().setWidth(1)
        QgsProject.instance().addMapLayer(layer, False)
        # The style has Colors, labels
        layer.loadNamedStyle(self.dirpath + "\\styles\\linestyle.qml")
        add_layer_to_group(layer)
        self.workinglayer = layer
        self.iface.setActiveLayer(layer)
        self.addFeatureAndSectionIt()

    def crossectionFromLine(self, line):
        if self.apiKeyGetter.getApiKey() is None:
            return
        #Get the coordinates from selected features.
        coords = reduceTo2dList(line.__geo_interface__["geometry"]["coordinates"])
        transformed_coords = transformToProjection(
            25832,
            coords,
            self.getworkinglayer(),
        )
        self.coords = _remove_consecutive_duplicate_coordinates(
            transformed_coords,
        )
        if len(self.coords) < len(transformed_coords):
            debugMsg("Removed duplicate vertices from cross-section path")
        if len(self.coords) < 2:
            self.iface.messageBar().pushMessage(
                "Cross section",
                "The selected line must contain at least two different points.",
                level=MESSAGE_WARNING,
                duration=10,
            )
            return
        self.settings = CrosssectionSettings()
        # Height and width makes sure that the crosssection is as large as possible.
        # The "-80" keeps space for the layer legend
        self.settings.width = max(
            self.dlg.getHtmlFrame().frameGeometry().width() - 80,
            200,
        )
        self.settings.height = max(
            self.dlg.getHtmlFrame().frameGeometry().height(),
            150,
        )
        self.settings.depth = self.dlg.getDepth()
        self.settings.drilldistance = self.dlg.getDrillDistance()
        self.settings.linepoint = self.calculateLinePoint(self.line, self.settings)
        # Read Qt widgets and settings on the main thread. The background task
        # must not access GUI objects.
        self.settings.selected_model_name = self.dlg.getModelChoice()
        self.settings.service_token = self.apiKeyGetter.getApiKey()
        # Tasks are the only way of having working multithreading
        self.sectionTask = QgsTask.fromFunction('Update Crosssection', self.performCrosssection, self.coords, self.settings, on_finished=self.crosssectiontaskcallback)
        QgsApplication.taskManager().addTask(self.sectionTask)
        self.boreHoleBuffer(self.settings)
        

    def crosssectiontaskcallback(self, exception, section=None):
        if exception is not None:
            message = f"Cross section failed: {exception}"
            debugMsg(message)
            self.iface.messageBar().pushMessage(
                "Cross section",
                message,
                level=MESSAGE_CRITICAL,
                duration=10,
            )
            return

        self.show_ui()
        self.updateDisplayedModels()
        if (
            isinstance(section, (tuple, list))
            and len(section) >= 2
            and str(section[0]).lower() == "error"
        ):
            self.iface.messageBar().pushMessage(
                "Cross section",
                str(section[1]),
                level=MESSAGE_WARNING,
                duration=10,
            )
            return
        if not isinstance(section, dict) or not section.get('Svg'):
            message = "The GeoAtlas Live cross-section service returned no SVG."
            debugMsg(message)
            self.iface.messageBar().pushMessage(
                "Cross section",
                message,
                level=MESSAGE_WARNING,
                duration=10,
            )
            return

        self.svg = self.fixSvg(section['Svg'], self.settings)
        self.html = self.createHtmlframe(self.svg, self.settings, section, "\\styles\\defaultCSS.css")
        self.updateSVGDisplayed(self.html)

    def performCrosssection(self, task, coords, settings):
        # Task is a required parameter for tasks to work and contains the current tasks
        settings.modelid = self.updateAvailableModels(
            coords,
            settings.selected_model_name,
            settings.service_token,
        )
        section = self.getCrosssectionFromUri(
            coords,
            settings,
            settings.service_token,
        )
        # Returned values in tasks gets send to reciever as parameters
        return section
        
    def calculateLinePoint(self, line, settings):
        # This values seems correct, but was made before the update to have auto in the api
        calculatedvalue = math.ceil(line.geometry().length()/settings.width)
        return max(calculatedvalue, 1)

    def getSelectedLine(self, layer):
        features = layer.selectedFeatures()
        line = {}
        if features:
            line = features[0]
            return line
    
    def updateAvailableModels(
        self,
        coords,
        selected_model_name='',
        service_token=None,
    ):
        base_url = self.usersettings.get_geo_base_url()
        self.currentModels = getModelsFromCoordList(
            coords,
            service_token or self.apiKeyGetter.getApiKey(),
            base_url,
        )
        #If no models exist for this area, use the Terræn model.
        if self.currentModels:
            try:
                #Get the currently selected model in the combobox.
                self.modelid = next(
                    item
                    for item in self.currentModels
                    if item["Name"] == selected_model_name
                )['ID']
            except StopIteration as e:
                #If there is no model selected currently, then select the first one or zero of none exists.
                # debugMsg("No Models Could be found")
                if self.currentModels:
                    self.modelid = self.currentModels[0]['ID'] 
                else:
                    self.modelid = 0
        return self.modelid

    def updateDisplayedModels(self):
        if self.currentModels:
            self.dlg.setModels([item['Name'] for item in self.currentModels if 'Name' in item])

    def getCrosssectionFromUri(self, coords, settings, service_token=None):
        base_url = self.usersettings.get_geo_base_url()
        url = f"{base_url}/api/v3/crosssection"
        params = {
            'geoareaid': 1,
            'path': json.dumps(coords, separators=(',', ':')),
            'geomodelid': settings.modelid,
            'width': settings.width,
            'height': settings.height,
            'maxdepth': settings.depth,
            'linepointdistance': (
                settings.linepoint if settings.modelid != -1 else -1
            ),
        }
        if settings.drilldistance > 0:
            params['MaxBoringDistance'] = settings.drilldistance
        if getpass.getuser().upper() == 'NPA':
            params['APIStat'] = True

        token = service_token or self.apiKeyGetter.getApiKey()
        if token:
            params['serviceToken'] = token

        debugMsg(f"Requesting cross section from '{url}'")
        try:
            req = requests.get(
                url,
                params=params,
                timeout=90,
                **get_requests_verify_kwarg(url, self.usersettings),
            )
        except requests.RequestException as exc:
            message = f"Could not reach the cross-section service: {exc}"
            debugMsg(message)
            return ("error", message)

        if not req.ok:
            error = self.getCrosssectionError(req)
            debugMsg(error)
            return ("error", error)

        try:
            section = req.json()
        except ValueError:
            message = (
                "The cross-section service returned an invalid response "
                f"(HTTP {req.status_code})."
            )
            debugMsg(message)
            return ("error", message)

        if not isinstance(section, dict):
            return (
                "error",
                "The cross-section service returned an unexpected response.",
            )
        return section

    def getCrosssectionError(self, response):
        message = ''
        try:
            payload = response.json()
            if isinstance(payload, dict):
                message = (
                    payload.get('Message')
                    or payload.get('message')
                    or payload.get('ExceptionMessage')
                    or ''
                )
        except ValueError:
            pass

        if not message:
            match = re.search(
                r'(?s)(?<=<h2>)(.+?)(?=</h2>)',
                response.text or '',
            )
            if match:
                message = re.sub('<[^>]*>', '', match.group(1)).strip()

        if not message:
            message = (response.text or '').strip()
        if not message:
            message = response.reason or 'Unknown service error'

        message = re.sub(r'\s+', ' ', message)[:500]
        return (
            f"Cross-section service returned HTTP "
            f"{response.status_code}: {message}"
        )
    
    def fixSvg(self, svg, settings):
        # The returned SVG is missing parts to render currectly. 
        svg = svg.replace("-webkit-font-smoothing: antialiased;", "")
        s = '<svg viewBox="0 0 '
        s+= str(settings.width) + ' ' + str(settings.height)
        s+='" preserveAspectRatio="xMinYMin meet"'
        #Making the svg fit correctly by adding scaling style to it.
        svg = svg.replace('<svg',s,1)
        # v3 fix. Maybe this issue is resolved later. If colors act weird, this is probrably why.
        svg = svg.replace('signature-geounit', 'signatur-geoenhed')
        svg = svg.replace('geounit', 'geoenhed')
        return svg


    def createHtmlframe(self, svg, settings, section, cssfile):
        # The HTML helps make the SVG show more nicely by having the legend at the side
        html = '<!DOCTYPE html> <html><head>'
        html += '<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />'
        html += '<title>QGIS</title> <style>'
        f=open(os.path.dirname(os.path.realpath(__file__)) + "/" + cssfile, "r")
        html += f.read()
        f.close()
        html += '</style><body><div class="flex-container">'
        html += svg
        html += self.createLegend(section)
        html += '</div></body></html>'
        return html

    def createLegendframe(self, svg, settings, section, cssfile):
        # The HTML helps make the SVG show more nicely by having the legend at the side
        html = '<!DOCTYPE html> <html><head>'
        html += '<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />'
        html += '<title>QGIS</title> <style>'
        f=open(os.path.dirname(os.path.realpath(__file__)) + "/" + cssfile, "r")
        html += f.read()
        f.close()
        html += '</style><body><div class="flex-container">'
        html += self.createLegend(section)
        html += '</div></body></html>'
        return html

    def createLegend(self, section):
        # Behavior should be the same as the websites version here. 
        if 'Model' not in section or section['Model'] is None or 'GeoUnits' not in section['Model']:
            return ''
        html = '<ul class="signatur">'
        for geounit in section['Model']['GeoUnits']:
            li = '<li data><span class="signatur-geoenhed-'
            li += str(geounit['Id']) +'">'
            li += '</span><span class="signatur-title">'
            li += str(geounit['Name'])
            li += '</span></li>'
            html += li
        html += '</ul>'
        return html

    def updateSVGDisplayed(self, svg):
        self.dlg.setHtml(svg)

    def getAvailableModels(self, coordinates):
        base_url = self.usersettings.get_geo_base_url()
        return getModelsFromCoordList(coordinates, self.apiKeyGetter.getApiKey(), base_url)

    def boreHoleBuffer(self, settings):
        layer = self.getworkinglayer()
        outlayername = 'GAL - Borings Buffer'
        #Get the layer for buffer if one exists.
        #Else make one
        #Set the buffer to be the right size. 
        output = processing.run('native:buffer', {"INPUT": layer, "SEGMENTS": 12, "END_CAP_STYLE": 1, "JOIN_STYLE": 0, "MITER_LIMIT": 2, "DISSOLVE": False, "DISTANCE": settings.drilldistance, "OUTPUT": 'memory:' + outlayername})
        outputlayers = QgsProject.instance().mapLayersByName(outlayername)
        # If we already have a layer for buffer, use that.
        if len(outputlayers) != 0:
            outputlayer = outputlayers[0]
            #Redo all buffers to be correct width.
            with edit(outputlayer):
                listOfIds = [feat.id() for feat in outputlayer.getFeatures()]
                outputlayer.deleteFeatures(listOfIds)
            for feature in output['OUTPUT'].getFeatures():
                outputlayer.dataProvider().addFeatures([feature])
            outputlayer.triggerRepaint()
        else:
            layertoadd = output['OUTPUT']
            layertoadd.renderer().symbol().setColor(QColor.fromRgb(180,180,180))
            layertoadd.setOpacity(0.4)
            QgsProject.instance().addMapLayer(layertoadd)
        #Change the active layer back, as adding a new one changes it.
        self.iface.setActiveLayer(layer)
            


    def testReport(self):
        # Here there be dragons. 
        # TODO: Refactor this whole functions out into a seperate class.
        if self.usersettings.getlayout() != '' and os.path.exists(self.usersettings.getlayout()):
            dir_path = self.usersettings.getlayout()
        else:
            dir_path = self.dirpath + "/standardlayout.qpt"
        project = QgsProject.instance()
        self.composition = QgsPrintLayout(project)
        self.composition.initializeDefaults()
        document = QDomDocument()
        # read template content
        with open(dir_path, encoding="utf-8") as template_file:
            template_content = template_file.read()
        document.setContent(template_content)

        # load layout from template and add to Layout Manager
        self.composition.loadFromTemplate(document, QgsReadWriteContext())

        #Set the name to a unique name.
        name = "GeoAtlasReport"
        if project.layoutManager().layoutByName(name) is not None:
            i = 2
            while project.layoutManager().layoutByName(name + str(i)) is not None:
                i = i + 1
            name = name + str(i)
        self.composition.setName(name)
        htmlframe = None
        for frame in self.composition.multiFrames():
            if isinstance(frame, QgsLayoutItemHtml):
                htmlframe = frame
                break
        if htmlframe is None or not htmlframe.frames():
            self.iface.messageBar().pushMessage(
                "Cross section",
                "Layout template does not contain an HTML frame.",
                level=MESSAGE_WARNING,
                duration=10,
            )
            return
        use_html_frame = (
            htmlframe.totalSize().width() >= 0
            and htmlframe.totalSize().height() >= 0
        )
        settings = CrosssectionSettings()
        settings.depth = self.dlg.getDepth()
        settings.drilldistance = self.dlg.getDrillDistance()
        settings.height = int(htmlframe.frames()[0].sizeWithUnits().height() * 3)#The this is just a magic value ration. 
        settings.linepoint = self.calculateLinePoint(self.line, settings)
        settings.selected_model_name = self.dlg.getModelChoice()
        settings.service_token = self.apiKeyGetter.getApiKey()
        section = self.performCrosssection(None, self.coords, settings)
        if isinstance(section, dict) and section.get('Svg'):
            svg = self.fixSvg(section['Svg'], settings)
            if use_html_frame:
                html = self.createHtmlframe(svg, settings, section, "\\styles\\printCSS.css")
                htmlframe.setHtml(html)
                htmlframe.refresh()
            else:
                self._renderCrosssectionInLayout(htmlframe, svg, section)

        for item in self.composition.items():
            if str(type(item).__name__) == "QgsLayoutItemMap":
                line = self.line
                bbox = line.geometry().boundingBox()
                coords = reduceTo2dList(line.__geo_interface__["geometry"]["coordinates"])
                rotation = getRotationOfLine(coords)
                bbox.scale(1.1)
                item.zoomToExtent(bbox)
                #scaleFactor = getDistanceOfLine(coords)/ item.extent().width()
                #bbox.scale(scaleFactor) #Det her kan gøres bedre, lodrette og vandrette linjer virker.
                #item.zoomToExtent(bbox)
                item.setMapRotation(rotation)
                
                item.refresh() 
                break
        #do void 	setContentMode (ContentMode mode)
        project.layoutManager().addLayout(self.composition)
        self.composition = project.layoutManager().layoutByName(name)
        self.iface.openLayoutDesigner(self.composition)


    def _prepareSvgForLayoutPicture(self, svg):
        def clean_style(match):
            css = match.group(1)
            css = css.replace("/* <![CDATA[ */", "").replace("/* ]]> */", "")
            css = css.replace("<![CDATA[", "").replace("]]>", "")
            css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
            return "<style>" + css + "</style>"

        svg = re.sub(r"<style\b[^>]*>(.*?)</style>", clean_style, svg, flags=re.IGNORECASE | re.DOTALL)

        clip_match = re.search(
            r"""<clipPath\b[^>]*id\s*=\s*['"]clipPath['"][^>]*>\s*<rect\b([^>]*)/>""",
            svg,
            re.IGNORECASE | re.DOTALL,
        )
        if clip_match:
            attrs = clip_match.group(1)
            nums = {}
            for key in ("x", "y", "width", "height"):
                km = re.search(rf"""\b{key}\s*=\s*['"]([^'"]+)['"]""", attrs, re.IGNORECASE)
                if km:
                    nums[key] = float(km.group(1))
            if len(nums) == 4:
                min_x, min_y = nums["x"], nums["y"]
                max_x, max_y = min_x + nums["width"], min_y + nums["height"]

                def clamp_points(pm):
                    quote = pm.group(1)
                    pts = []
                    for token in pm.group(2).split():
                        if "," in token:
                            xs, ys = token.split(",", 1)
                            x = max(min_x, min(max_x, float(xs)))
                            y = max(min_y, min(max_y, float(ys)))
                            pts.append(f"{x:g},{y:g}")
                        else:
                            pts.append(token)
                    return f"points={quote}{' '.join(pts)}{quote}"

                svg = re.sub(
                    r"""<g\b[^>]*id\s*=\s*['"]id-model['"][^>]*>.*?</g>""",
                    lambda gm: re.sub(r"""points\s*=\s*(['"])([^'"]+)\1""", clamp_points, gm.group(0)),
                    svg,
                    flags=re.IGNORECASE | re.DOTALL,
                )
        svg = self._convertNestedSvgs(svg)
        svg = self._expandPositionedTspans(svg)
        return svg

    def _convertNestedSvgs(self, svg):
        def get_num(attrs, name, default=0.0):
            m = re.search(rf"""\b{name}\s*=\s*['"]([^'"]+)['"]""", attrs, re.IGNORECASE)
            if not m:
                return default
            val = re.sub(r"px$", "", m.group(1).strip(), flags=re.IGNORECASE)
            try:
                return float(val)
            except ValueError:
                return default

        root_open = re.match(r"\s*<svg\b[^>]*>", svg, re.IGNORECASE)
        if not root_open:
            return svg
        prefix = svg[:root_open.end()]
        body = svg[root_open.end():]
        last_close = body.rfind("</svg>")
        if last_close < 0:
            return svg
        inner = body[:last_close]
        suffix = body[last_close:]

        def replace_nested(m):
            attrs, content = m.group(1), m.group(2)
            x = get_num(attrs, "x", 0.0)
            y = get_num(attrs, "y", 0.0)
            w = get_num(attrs, "width", 0.0)
            h = get_num(attrs, "height", 0.0)
            vb_m = re.search(r"""\bviewBox\s*=\s*['"]([^'"]+)['"]""", attrs, re.IGNORECASE)
            transform = f"translate({x:g}, {y:g})"
            if vb_m and w > 0 and h > 0:
                parts = [float(p) for p in re.split(r"[\s,]+", vb_m.group(1).strip()) if p]
                if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
                    sx = w / parts[2]
                    sy = h / parts[3]
                    transform = f"translate({x:g}, {y:g}) scale({sx:g}, {sy:g}) translate({-parts[0]:g}, {-parts[1]:g})"
            return f'<g transform="{transform}">{content}</g>'

        inner = re.sub(r"<svg\b([^>]*)>(.*?)</svg>", replace_nested, inner, flags=re.IGNORECASE | re.DOTALL)
        return prefix + inner + suffix

    def _expandPositionedTspans(self, svg):
        def parse_offset(val, font_size=11.0):
            val = val.strip()
            if val.endswith("em"):
                return float(val[:-2]) * font_size
            if val.endswith("px"):
                return float(val[:-2])
            return float(val)

        def get_attr(attrs, name):
            m = re.search(rf"""\b{name}\s*=\s*['"]([^'"]*)['"]""", attrs, re.IGNORECASE)
            return m.group(1) if m else None

        def replace_text(match):
            text_attrs, inner = match.group(1), match.group(2)
            tspans = list(re.finditer(r"<tspan\b([^>]*)>(.*?)</tspan>", inner, re.IGNORECASE | re.DOTALL))
            if len(tspans) < 2:
                return match.group(0)
            has_pos = any(any(get_attr(t.group(1), a) is not None for a in ("x", "y", "dx", "dy")) for t in tspans)
            if not has_pos:
                return match.group(0)

            base_x = parse_offset(get_attr(text_attrs, "x") or "0")
            base_y = parse_offset(get_attr(text_attrs, "y") or "0")
            clean_text_attrs = re.sub(r"""\s+\b[xy]\s*=\s*['"][^'"]*['"]""", "", text_attrs, flags=re.IGNORECASE)

            cur_x, cur_y = base_x, base_y
            out = []
            for t in tspans:
                t_attrs, t_body = t.group(1), t.group(2)
                tx = get_attr(t_attrs, "x")
                ty = get_attr(t_attrs, "y")
                tdx = get_attr(t_attrs, "dx")
                tdy = get_attr(t_attrs, "dy")
                if tx is not None:
                    cur_x = parse_offset(tx)
                if ty is not None:
                    cur_y = parse_offset(ty)
                if tdx is not None:
                    cur_x += parse_offset(tdx)
                if tdy is not None:
                    cur_y += parse_offset(tdy)
                extra_attrs = re.sub(r"""\s+\b(?:d?[xy])\s*=\s*['"][^'"]*['"]""", "", t_attrs, flags=re.IGNORECASE)
                out.append(f'<text{clean_text_attrs}{extra_attrs} x="{cur_x:g}" y="{cur_y:g}">{t_body}</text>')
            return "".join(out)

        return re.sub(r"<text\b([^>]*)>(.*?)</text>", replace_text, svg, flags=re.IGNORECASE | re.DOTALL)

    def _renderCrosssectionInLayout(self, htmlframe, svg, section):
        frames = list(htmlframe.frames())
        child_frame = frames[0]
        frame_pos = child_frame.positionWithUnits()
        frame_size = child_frame.sizeWithUnits()
        self.composition.removeMultiFrame(htmlframe)
        for frame in frames:
            self.composition.removeLayoutItem(frame)

        geounits = []
        if isinstance(section.get('Model'), dict):
            geounits = section['Model'].get('GeoUnits') or []

        pic_width = frame_size.width() * (0.82 if geounits else 1.0)
        cleaned_svg = self._prepareSvgForLayoutPicture(svg)
        b64_svg = base64.b64encode(cleaned_svg.encode("utf-8")).decode("ascii")

        resize_mode = getattr(getattr(QgsLayoutItemPicture, 'ResizeMode', QgsLayoutItemPicture), 'Zoom')
        svg_format = getattr(getattr(QgsLayoutItemPicture, 'Format', QgsLayoutItemPicture), 'FormatSVG')
        pic = QgsLayoutItemPicture(self.composition)
        pic.attemptMove(frame_pos)
        pic.attemptResize(QgsLayoutSize(pic_width, frame_size.height(), frame_size.units()))
        pic.setResizeMode(resize_mode)
        pic.setPicturePath("base64:" + b64_svg, svg_format)
        self.composition.addLayoutItem(pic)

        if geounits:
            colors = {}
            for match in re.finditer(
                r"\.signatur-geoenhed-(\d+)\s*\{[^}]*?(?:fill|background(?:-color)?)\s*:\s*([^;}\s]+)",
                cleaned_svg,
                re.IGNORECASE,
            ):
                colors[match.group(1)] = match.group(2)
            rows = []
            for geounit in geounits:
                gid = str(geounit.get('Id', ''))
                gname = html_lib.escape(str(geounit.get('Name', '')))
                color = colors.get(gid, "#cccccc")
                rows.append(
                    f'<tr><td style="background-color:{color};width:14px;border:1px solid #ccc;">&nbsp;&nbsp;</td>'
                    f'<td style="padding-left:6px;">{gname}</td></tr>'
                )
            legend_html = (
                '<table style="font-family:Arial,sans-serif;font-size:10pt;border-collapse:separate;border-spacing:3px;">'
                + "".join(rows)
                + "</table>"
            )
            mode_html = getattr(getattr(QgsLayoutItemLabel, 'Mode', QgsLayoutItemLabel), 'ModeHtml')
            label = QgsLayoutItemLabel(self.composition)
            label.setMode(mode_html)
            label.setText(legend_html)
            label.attemptMove(
                QgsLayoutPoint(frame_pos.x() + frame_size.width() * 0.83, frame_pos.y(), frame_size.units())
            )
            label.attemptResize(
                QgsLayoutSize(frame_size.width() * 0.17, frame_size.height(), frame_size.units())
            )
            self.composition.addLayoutItem(label)
