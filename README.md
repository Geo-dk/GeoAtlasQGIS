# GeoAtlas in QGIS
A plugin to use features found in https://data.geo.dk/geoatlas-live inside qgis.
You need a GeoAtlas Live service token to use the plugin.
Some external layers also require separate provider keys, including:
- `Dataforsyningen Token`
- `Datafordeler API Key`

## Endpoint environment
The plugin uses `https://data.geo.dk` by default. For development and testing,
open **Settings > Options > GeoAtlas**, expand **Advanced developer options**,
acknowledge the warning, and select localhost, datau, datat, or datapp from the
endpoint environment dropdown. Keep the production environment selected for
normal use.


# Credit
Uses qgissettingmanager https://github.com/opengisch/qgissettingmanager
