# -*- coding: utf-8 -*-
import os
from qgis.PyQt import QtGui, uic
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QFileDialog
from qgis.gui import (QgsOptionsPageWidget)
from qgis.PyQt.QtWidgets import QVBoxLayout
from .qgissettingmanager import *
from .settings import (
    ENDPOINT_ENVIRONMENT_OPTIONS,
    LOCALHOST_TEST_API_BASE_URL,
    LOCALHOST_TEST_MAPPROXY_BASE_URL,
    LOCALHOST_TEST_SLICE_BASE_URL,
)



WIDGET, BASE = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), 'settings.ui')
)

class ConfigOptionsPage(QgsOptionsPageWidget):

    def __init__(self, parent, settings):
        super(ConfigOptionsPage, self).__init__(parent)
        self.settings = settings
        self.config_widget = ConfigDialog(self.settings)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)
        layout.addWidget(self.config_widget)
        self.setObjectName('GeoAtlasOptions')

    def apply(self):
        self.config_widget.accept_dialog()
        self.settings.emit_updated()

class ConfigDialog(WIDGET, BASE, SettingDialog):
    def __init__(self, settings):
        super(ConfigDialog, self).__init__(None)
        self.setupUi(self)
        self.settings = settings
        self.endpoint_environment.clear()
        for label, value in ENDPOINT_ENVIRONMENT_OPTIONS:
            self.endpoint_environment.addItem(label, value)
        self.advanced_developer_options_groupbox.setVisible(False)
        self.advanced_developer_options_toggle.setChecked(False)
        self.advanced_developer_options_toggle.setArrowType(
            Qt.ArrowType.RightArrow
        )
        self.endpoint_environment_acknowledgement.setChecked(False)
        self.endpoint_environment.setEnabled(False)
        
        self.use_custom_file.setChecked(self.settings.value('use_custom_file'))
        if self.settings.value('use_custom_file'):
            self.browseLocalFileButton.setEnabled(True)
        else:
            self.browseLocalFileButton.setEnabled(False)

        self.browseLocalFileButton.clicked.connect(self.browseLocalFile)
        self.use_custom_file.clicked.connect(self.useLocalChanged)
        self.advanced_developer_options_toggle.toggled.connect(
            self.setAdvancedDeveloperOptionsVisible
        )
        self.endpoint_environment_acknowledgement.toggled.connect(
            self.endpoint_environment.setEnabled
        )
        
        SettingDialog.__init__(self, settings)
        self.endpoint_environment.currentIndexChanged.connect(self.updateEndpointEnvironmentHelp)
        self.updateEndpointEnvironmentHelp()

    def setAdvancedDeveloperOptionsVisible(self, visible):
        self.advanced_developer_options_groupbox.setVisible(visible)
        arrow = (
            Qt.ArrowType.DownArrow
            if visible
            else Qt.ArrowType.RightArrow
        )
        self.advanced_developer_options_toggle.setArrowType(arrow)
        if not visible:
            self.endpoint_environment_acknowledgement.setChecked(False)

    def getServiceTokenManagementUrl(self):
        environment = self.endpoint_environment.currentData() or ''
        return self.settings.get_service_token_management_url(environment)

    def updateEndpointEnvironmentHelp(self, index=None):
        environment = self.endpoint_environment.currentData() or ''
        if environment == 'localhost':
            endpoint_text = (
                f"API: {LOCALHOST_TEST_API_BASE_URL}<br/>"
                f"MapProxy: {LOCALHOST_TEST_MAPPROXY_BASE_URL}<br/>"
                f"Slice: {LOCALHOST_TEST_SLICE_BASE_URL}<br/>"
                "GeoAtlas Live Authentication: "
                f"{self.settings.get_auth_management_base_url('localhost')}"
            )
        else:
            endpoint_text = self.settings.get_environment_base_url(environment)

        self.endpoint_environment_help_label.setText(
            "<html><head/><body><p>"
            f"Requests will use <b>{endpoint_text}</b>. "
            "Production is used when no developer environment is selected."
            "</p></body></html>"
        )
        self.updateServiceTokenHelpLabel()

    def updateServiceTokenHelpLabel(self):
        url = self.getServiceTokenManagementUrl()
        self.service_token_help_label.setText(
            "<html><head/><body><p>"
            "Create a GeoAtlas Live service token in "
            f"<a href=\"{url}\">GeoAtlas Live Authentication - Service tokens</a>, "
            "then paste the token here. Keep the token secret."
            "</p></body></html>"
        )
        
    def browseLocalFile(self):
        qpt_file, f = QFileDialog.getOpenFileName(
            self,
            "Template File",
            self.custom_qpt_file.text(),
            "qpt (*.qpt)"
        )
        if qpt_file:
            self.settings.set_value('custom_qpt_file', qpt_file)
            self.custom_qpt_file.setText(qpt_file)

    def useLocalChanged(self, checked):
        if self.use_custom_file.isChecked():
            self.settings.set_value('use_custom_file', True)
            self.browseLocalFileButton.setEnabled(True)
        else:
            self.settings.set_value('use_custom_file', False)
            self.browseLocalFileButton.setEnabled(False)

