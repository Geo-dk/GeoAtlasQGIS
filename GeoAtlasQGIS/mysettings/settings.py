# -*- coding: utf-8 -*-
import os
import sys
from qgis.PyQt.QtCore import QFileInfo, QObject
from qgis.PyQt.QtWidgets import QApplication, QWidget, QInputDialog, QLineEdit, QFileDialog
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt import QtCore

from .qgissettingmanager import *

LOCALHOST_TEST_API_BASE_URL = 'https://localhost:44321'
LOCALHOST_TEST_MAPPROXY_BASE_URL = 'http://localhost:62417'
LOCALHOST_TEST_AUTH_BASE_URL = 'http://localhost:3000'
LOCALHOST_TEST_SLICE_BASE_URL = 'http://localhost:44323'

ENDPOINT_ENVIRONMENT_OPTIONS = (
    ('Production (data.geo.dk) - default', ''),
    ('Localhost', 'localhost'),
    ('Development (datau.geo.dk)', 'datau'),
    ('Test (datat.geo.dk)', 'datat'),
    ('Pre-production (datapp.geo.dk)', 'datapp'),
)

ENDPOINT_BASE_URLS = {
    '': 'https://data.geo.dk',
    'datau': 'https://datau.geo.dk',
    'datat': 'https://datat.geo.dk',
    'datapp': 'https://datapp.geo.dk',
}

class Settings(SettingManager):
    settings_updated = QtCore.pyqtSignal()

    def __init__(self):
        SettingManager.__init__(self, 'GeoAtlas')
        self.add_setting(String('service_token', Scope.Global, ''))
        self.add_setting(String('dataforsyningen_token', Scope.Global, ''))
        self.add_setting(String('datafordeler_token', Scope.Global, ''))
        self.add_setting(String('endpoint_environment', Scope.Global, ''))
        self.add_setting(Bool('use_dev_environment', Scope.Global, False))
        self.add_setting(Bool('use_custom_file', Scope.Global, False))

        # Migrate the previous development checkbox to the new environment
        # selector. Keep the old setting registered for one compatibility cycle.
        if not self.value('endpoint_environment') and self.value('use_dev_environment'):
            self.set_value('endpoint_environment', 'datau')
            self.set_value('use_dev_environment', False)

        path = QFileInfo(os.path.realpath(__file__)).path()
        geo_path = path + '/geo/'
        if not os.path.exists(geo_path):
            os.makedirs(geo_path)
            
        self.add_setting(String('cache_path', Scope.Global, geo_path))
        self.add_setting(String('custom_qpt_file', Scope.Global, ''))
        
    def is_set(self):
        return ((self.value('service_token') or '').strip() != '')
    
    def emit_updated(self):
        self.settings_updated.emit()

    def getlayout(self):
        if self.value('use_custom_file'):
            return self.value('custom_qpt_file')
        else:
            return ''
    
    def get_geo_base_url(self):
        return self.get_geo_api_base_url()

    def get_endpoint_environment(self):
        environment = (self.value('endpoint_environment') or '').strip().lower()
        if environment in ('localhost', 'datau', 'datat', 'datapp'):
            return environment
        return ''

    def get_environment_base_url(self, environment=None):
        if environment is None:
            environment = self.get_endpoint_environment()
        environment = (environment or '').strip().lower()
        return ENDPOINT_BASE_URLS.get(environment, ENDPOINT_BASE_URLS['']).rstrip('/')

    def get_geo_api_base_url(self):
        if self.use_localhost_test_endpoint():
            return LOCALHOST_TEST_API_BASE_URL.rstrip('/')
        return self.get_environment_base_url()

    def get_geo_mapproxy_base_url(self):
        if self.use_localhost_test_endpoint():
            return LOCALHOST_TEST_MAPPROXY_BASE_URL.rstrip('/')
        return self.get_environment_base_url()

    def use_localhost_test_endpoint(self):
        return self.get_endpoint_environment() == 'localhost'

    def get_geo_slice_base_url(self):
        if self.use_localhost_test_endpoint():
            return LOCALHOST_TEST_SLICE_BASE_URL.rstrip('/')

        return self.get_geo_mapproxy_base_url()

    def get_auth_management_base_url(self, environment=None):
        if environment is None:
            environment = self.get_endpoint_environment()
        environment = (environment or '').strip().lower()

        if environment == 'localhost':
            return LOCALHOST_TEST_AUTH_BASE_URL.rstrip('/') + '/en/auth'
        if environment == 'datat':
            return 'https://autht.galt.geo.dk/en/auth'
        if environment == 'datapp':
            return 'https://authpp.galt.geo.dk/en/auth'
        if environment == 'datau':
            return 'https://auth.galt.geo.dk/en/auth'
        return 'https://auth.gal.geo.dk/en/auth'

    def get_service_token_management_url(self, environment=None):
        return self.get_auth_management_base_url(environment) + '/manage/service-tokens'

