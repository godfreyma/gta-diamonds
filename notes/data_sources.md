# Data sources

## Imagery (for the model only, never published as tiles)
- South Central Ontario Orthophotography Project (SCOOP) 2023, 16 cm, leaf-off, RGB + NIR.
- Accessed through the Geospatial Ontario Imagery Data Service ImageServer (GEO_Imagery_Data_Service_2023to2027, raster function SCOOP_2023).
- Licence: Open Government Licence - Ontario. Attribution: "Contains information licensed under the Open Government Licence - Ontario."
- Max image size from the service page: 30000
- Coverage gaps found in QGIS: none 

## Diamonds and amenities
- OpenStreetMap via the Overpass API. Licence: ODbL. Attribution: "© OpenStreetMap contributors".
  My published diamonds.geojson includes OSM data, so it is released under the ODbL too.
- City of Toronto Open Data: parks-and-recreation-facilities, washroom-facilities. Licence: Open Government Licence - Toronto.
- Statistics Canada, Open Database of Recreational and Sport Facilities (ODRSF). Licence: Open Government Licence - Canada.
- Municipal boundaries: OpenStreetMap through the Nominatim API (ODbL).

## Benchmarks
- Toronto Parks and Recreation Facilities Master Plan 2019-2038: about 330 to 340 ball diamonds.
- Vaughan parks page: 58 baseball diamonds.

## Booking and fees
- Each town's own booking page and published fee schedule (links in data/booking.csv and data/fees.csv).