from qgis.core import Qgis
from qgis.PyQt.QtWidgets import QMessageBox

from .mysettings import *
from .utils import *

MESSAGE_WARNING = getattr(Qgis, "MessageLevel", Qgis).Warning

class ApiKeyGetter():
    def __init__(self, iface, settings):
        self.iface = iface
        self.settings = settings
        self.service_token = self._normalize_token(self.settings.value('service_token'))
        self.endpoint_environment = self.settings.get_endpoint_environment()
        self.missing_service_token_popup_shown = False

    def _normalize_token(self, token):
        token = (token or '').strip()
        if token.lower().startswith('bearer '):
            token = token[7:].strip()
        return token

    def settingsHasChanged(self):
        changed = False
        service_token = self._normalize_token(self.settings.value('service_token'))
        if service_token != self.service_token:
            changed = True
            self.service_token = service_token
            self.missing_service_token_popup_shown = False
        endpoint_environment = self.settings.get_endpoint_environment()
        if endpoint_environment != self.endpoint_environment:
            changed = True
            self.endpoint_environment = endpoint_environment
        return changed

    def showMissingServiceTokenPopup(self):
        if self.missing_service_token_popup_shown:
            return

        self.missing_service_token_popup_shown = True
        self.iface.messageBar().pushMessage("Error", "GeoAtlas Live service token is not set. Go to Settings > Options > GeoAtlas.", level=MESSAGE_WARNING, duration=10)
        QMessageBox.warning(
            self.iface.mainWindow(),
            "GeoAtlas Live Service Token Missing",
            "A GeoAtlas Live service token has not been set.\n\n"
            "Open Settings > Options > GeoAtlas and paste a GeoAtlas Live service token to use the plugin."
        )
        

    def getApiKey(self):
        self.settingsHasChanged()
        if self.settings.is_set():
            token = self._normalize_token(self.settings.value('service_token'))
            self.service_token = token
            self.missing_service_token_popup_shown = False
            return token

        self.showMissingServiceTokenPopup()
        return None

    def printApiKey(self):
        debugMsg(self.getApiKey())

    def getApiKeyNoBearer(self):
        return self.getApiKey()
