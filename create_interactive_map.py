import os
import json
import folium
from folium.plugins import MarkerCluster, MeasureControl
import pandas as pd

def create_interactive_map():
    """Create interactive map with TWD67 and WGS84 coordinates"""
    
    # Load the data
    with open('output/weather_stations_raw.json', 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Parse stations
    stations = []
    for station in data['records']['Station']:
        station_info = {
            'StationName': station.get('StationName', ''),
            'StationId': station.get('StationId', ''),
        }
        
        coords = station.get('GeoInfo', {}).get('Coordinates', [])
        for coord in coords:
            coord_name = coord.get('CoordinateName', '')
            if coord_name == 'TWD67':
                station_info['TWD67_Lat'] = float(coord.get('StationLatitude', 0))
                station_info['TWD67_Lon'] = float(coord.get('StationLongitude', 0))
            elif coord_name == 'WGS84':
                station_info['WGS84_Lat'] = float(coord.get('StationLatitude', 0))
                station_info['WGS84_Lon'] = float(coord.get('StationLongitude', 0))
        
        if all(k in station_info for k in ['TWD67_Lat', 'TWD67_Lon', 'WGS84_Lat', 'WGS84_Lon']):
            stations.append(station_info)
    
    # Calculate center of map (using WGS84 coordinates)
    center_lat = sum(s['WGS84_Lat'] for s in stations) / len(stations)
    center_lon = sum(s['WGS84_Lon'] for s in stations) / len(stations)
    
    # Create map
    m = folium.Map(location=[center_lat, center_lon], zoom_start=8, 
                   tiles='CartoDB positron')
    
    # Add tile layers
    folium.TileLayer('OpenStreetMap', name='OpenStreetMap').add_to(m)
    folium.TileLayer('CartoDB dark_matter', name='Dark Mode').add_to(m)
    
    # Add measure control
    m.add_child(MeasureControl(primary_length_unit='kilometers'))
    
    # Create feature groups for each coordinate system
    twd67_group = folium.FeatureGroup(name='TWD67 Coordinates (Red)', show=True)
    wgs84_group = folium.FeatureGroup(name='WGS84 Coordinates (Blue)', show=True)
    lines_group = folium.FeatureGroup(name='Coordinate Offset Lines', show=True)
    
    # Calculate distance for each station
    def haversine_distance(lat1, lon1, lat2, lon2):
        from math import radians, cos, sin, asin, sqrt
        lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))
        r = 6371
        return c * r * 1000
    
    for station in stations:
        # Calculate distance
        distance = haversine_distance(
            station['TWD67_Lat'], station['TWD67_Lon'],
            station['WGS84_Lat'], station['WGS84_Lon']
        )
        
        popup_text = f"""
        <b>{station['StationName']}</b><br>
        ID: {station['StationId']}<br>
        <hr>
        <b>TWD67:</b> {station['TWD67_Lat']:.6f}, {station['TWD67_Lon']:.6f}<br>
        <b>WGS84:</b> {station['WGS84_Lat']:.6f}, {station['WGS84_Lon']:.6f}<br>
        <b>Difference:</b> {distance:.2f} m
        """
        
        # TWD67 marker (red circle)
        folium.CircleMarker(
            location=[station['TWD67_Lat'], station['TWD67_Lon']],
            radius=6,
            color='red',
            fill=True,
            fillColor='red',
            fillOpacity=0.7,
            popup=folium.Popup(popup_text, max_width=300),
            tooltip=f"{station['StationName']} (TWD67)"
        ).add_to(twd67_group)
        
        # WGS84 marker (blue square)
        folium.RegularPolygonMarker(
            location=[station['WGS84_Lat'], station['WGS84_Lon']],
            number_of_sides=4,
            radius=6,
            color='blue',
            fill=True,
            fillColor='blue',
            fillOpacity=0.7,
            popup=folium.Popup(popup_text, max_width=300),
            tooltip=f"{station['StationName']} (WGS84)"
        ).add_to(wgs84_group)
        
        # Line connecting the two coordinates
        line = folium.PolyLine(
            locations=[
                [station['TWD67_Lat'], station['TWD67_Lon']],
                [station['WGS84_Lat'], station['WGS84_Lon']]
            ],
            color='gray',
            weight=1,
            opacity=0.5,
            popup=folium.Popup(f"Offset: {distance:.2f} m", max_width=200)
        )
        line.add_to(lines_group)
    
    # Add feature groups to map
    twd67_group.add_to(m)
    wgs84_group.add_to(m)
    lines_group.add_to(m)
    
    # Add layer control
    folium.LayerControl().add_to(m)
    
    # Add legend
    legend_html = '''
    <div style="position: fixed; 
                bottom: 50px; left: 50px; width: 180px; height: 120px; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:14px; padding: 10px; border-radius: 5px;
                box-shadow: 3px 3px 5px rgba(0,0,0,0.3);">
    <b>Coordinate Systems</b><br>
    <i style="color:red;">●</i> TWD67<br>
    <i style="color:blue;">■</i> WGS84<br>
    <i style="color:gray;">—</i> Offset Line<br>
    <br>
    <b>Total Stations:</b> ''' + str(len(stations)) + '''
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    # Save map
    m.save('output/interactive_map.html')
    print(f"Interactive map saved to: output/interactive_map.html")
    print(f"Total stations on map: {len(stations)}")
    
    return stations

if __name__ == "__main__":
    create_interactive_map()
