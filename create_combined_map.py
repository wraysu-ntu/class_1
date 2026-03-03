import os
import json
import folium
from folium.plugins import MeasureControl
import pandas as pd
from math import radians, cos, sin, asin, sqrt, degrees, atan2

def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate the great circle distance between two points on earth (specified in decimal degrees)"""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    r = 6371
    return c * r * 1000

def geocentric_cartesian(lat, lon, ellipsoid='wgs84'):
    """Convert lat/lon to geocentric cartesian coordinates (X, Y, Z)"""
    lat, lon = radians(lat), radians(lon)
    if ellipsoid == 'grs67':
        a = 6378160.0
        f = 1/298.25
    else:
        a = 6378137.0
        f = 1/298.257223563
    e2 = 2*f - f*f
    N = a / sqrt(1 - e2 * sin(lat)**2)
    X = N * cos(lat) * cos(lon)
    Y = N * cos(lat) * sin(lon)
    Z = N * (1 - e2) * sin(lat)
    return X, Y, Z

def cartesian_to_geodetic(X, Y, Z, ellipsoid='wgs84'):
    """Convert geocentric cartesian to lat/lon"""
    if ellipsoid == 'grs67':
        a = 6378160.0
        f = 1/298.25
    else:
        a = 6378137.0
        f = 1/298.257223563
    e2 = 2*f - f*f
    lon = atan2(Y, X)
    p = sqrt(X**2 + Y**2)
    lat = atan2(Z, p * (1 - e2))
    for _ in range(5):
        N = a / sqrt(1 - e2 * sin(lat)**2)
        lat = atan2(Z, p * (1 - e2 * N / (N + 0)))
    return degrees(lat), degrees(lon)

def helmert_transform(x, y, z, dx, dy, dz, rx, ry, rz, s):
    """Apply Helmert 7-parameter transformation"""
    rx_rad = radians(rx / 3600)
    ry_rad = radians(ry / 3600)
    rz_rad = radians(rz / 3600)
    s_factor = 1 + s / 1000000
    x_new = dx + s_factor * (x + rz_rad * y - ry_rad * z)
    y_new = dy + s_factor * (-rz_rad * x + y + rx_rad * z)
    z_new = dz + s_factor * (ry_rad * x - rx_rad * y + z)
    return x_new, y_new, z_new

def convert_twd67_to_wgs84(lat, lon):
    """Convert TWD67 coordinates to WGS84 using Helmert 7-parameter transformation"""
    dx, dy, dz = -832.093, -346.603, -10.725
    rx, ry, rz = -2.423, 4.915, -0.681
    s = 8.75
    x, y, z = geocentric_cartesian(lat, lon, 'grs67')
    x_new, y_new, z_new = helmert_transform(x, y, z, dx, dy, dz, rx, ry, rz, s)
    lat_new, lon_new = cartesian_to_geodetic(x_new, y_new, z_new, 'wgs84')
    return lat_new, lon_new

def create_combined_map():
    """Create a combined interactive map with all coordinate systems"""
    
    with open('output/weather_stations_raw.json', 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("Creating combined map with TWD67, WGS84, and converted coordinates...")
    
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
            try:
                converted_lat, converted_lon = convert_twd67_to_wgs84(
                    station_info['TWD67_Lat'], station_info['TWD67_Lon']
                )
                station_info['Converted_Lat'] = converted_lat
                station_info['Converted_Lon'] = converted_lon
                
                station_info['Converted_Diff_m'] = haversine_distance(
                    converted_lat, converted_lon,
                    station_info['WGS84_Lat'], station_info['WGS84_Lon']
                )
                
                station_info['Original_Diff_m'] = haversine_distance(
                    station_info['TWD67_Lat'], station_info['TWD67_Lon'],
                    station_info['WGS84_Lat'], station_info['WGS84_Lon']
                )
                
                stations.append(station_info)
            except Exception as e:
                print(f"Error converting {station_info['StationName']}: {e}")
    
    print(f"Successfully processed {len(stations)} stations")
    
    center_lat = sum(s['WGS84_Lat'] for s in stations) / len(stations)
    center_lon = sum(s['WGS84_Lon'] for s in stations) / len(stations)
    
    m = folium.Map(location=[center_lat, center_lon], zoom_start=8, tiles='CartoDB positron')
    folium.TileLayer('OpenStreetMap', name='OpenStreetMap').add_to(m)
    folium.TileLayer('CartoDB dark_matter', name='Dark Mode').add_to(m)
    m.add_child(MeasureControl(primary_length_unit='kilometers'))
    
    # All feature groups
    twd67_group = folium.FeatureGroup(name='TWD67 Original (Red)', show=True)
    wgs84_group = folium.FeatureGroup(name='WGS84 API (Blue)', show=True)
    converted_group = folium.FeatureGroup(name='TWD67 Converted (Green)', show=True)
    
    # Lines showing differences
    original_diff_lines = folium.FeatureGroup(name='Original TWD67-WGS84 Offset (Gray)', show=False)
    converted_diff_lines = folium.FeatureGroup(name='Converted-WGS84 Offset (Green)', show=True)
    
    for station in stations:
        improvement = station['Original_Diff_m'] - station['Converted_Diff_m']
        
        popup_text = f"""
        <b>{station['StationName']}</b> (ID: {station['StationId']})<br>
        <hr>
        <b>TWD67 Original:</b> {station['TWD67_Lat']:.6f}, {station['TWD67_Lon']:.6f}<br>
        <b>WGS84 API:</b> {station['WGS84_Lat']:.6f}, {station['WGS84_Lon']:.6f}<br>
        <b>TWD67 Converted:</b> {station['Converted_Lat']:.6f}, {station['Converted_Lon']:.6f}<br>
        <hr>
        <b>Original Offset:</b> {station['Original_Diff_m']:.1f} m<br>
        <b>Converted Offset:</b> {station['Converted_Diff_m']:.1f} m<br>
        <b>Improvement:</b> {improvement:.1f} m ({(improvement/station['Original_Diff_m']*100):.1f}%)
        """
        
        # TWD67 Original - Red Circle
        folium.CircleMarker(
            location=[station['TWD67_Lat'], station['TWD67_Lon']],
            radius=5, color='red', fill=True, fillColor='red', fillOpacity=0.6,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (TWD67 Original)"
        ).add_to(twd67_group)
        
        # WGS84 API - Blue Square
        folium.RegularPolygonMarker(
            location=[station['WGS84_Lat'], station['WGS84_Lon']],
            number_of_sides=4, radius=5, color='blue', fill=True, fillColor='blue', fillOpacity=0.6,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (WGS84 API)"
        ).add_to(wgs84_group)
        
        # Converted TWD67 - Green Triangle
        folium.RegularPolygonMarker(
            location=[station['Converted_Lat'], station['Converted_Lon']],
            number_of_sides=3, radius=5, color='green', fill=True, fillColor='green', fillOpacity=0.7,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (Converted)"
        ).add_to(converted_group)
        
        # Original offset line (gray, longer)
        folium.PolyLine(
            locations=[[station['TWD67_Lat'], station['TWD67_Lon']], [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='gray', weight=1, opacity=0.3,
            popup=folium.Popup(f"Original: {station['Original_Diff_m']:.1f}m", max_width=200)
        ).add_to(original_diff_lines)
        
        # Converted offset line (green, shorter)
        folium.PolyLine(
            locations=[[station['Converted_Lat'], station['Converted_Lon']], [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='green', weight=2, opacity=0.7,
            popup=folium.Popup(f"Converted: {station['Converted_Diff_m']:.1f}m", max_width=200)
        ).add_to(converted_diff_lines)
    
    # Add all groups to map
    twd67_group.add_to(m)
    wgs84_group.add_to(m)
    converted_group.add_to(m)
    original_diff_lines.add_to(m)
    converted_diff_lines.add_to(m)
    
    folium.LayerControl().add_to(m)
    
    # Statistics for legend
    df = pd.DataFrame(stations)
    orig_mean = df['Original_Diff_m'].mean()
    conv_mean = df['Converted_Diff_m'].mean()
    improvement = orig_mean - conv_mean
    
    legend_html = f'''
    <div style="position: fixed; bottom: 50px; left: 50px; width: 260px; height: 200px; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:13px; padding: 12px; border-radius: 8px;
                box-shadow: 3px 3px 5px rgba(0,0,0,0.3);">
    <b style="font-size:14px;">Coordinate Comparison Map</b><br>
    <hr style="margin: 8px 0;">
    <b>Markers:</b><br>
    <span style="color:red;">●</span> TWD67 Original (850m avg offset)<br>
    <span style="color:blue;">■</span> WGS84 API (Reference)<br>
    <span style="color:green;">▲</span> TWD67 Converted (194m avg offset)<br>
    <hr style="margin: 8px 0;">
    <b>Offset Lines:</b><br>
    <span style="color:gray;">—</span> Original ~850m offset<br>
    <span style="color:green;">—</span> Converted ~194m offset<br>
    <hr style="margin: 8px 0;">
    <b>Total Stations:</b> {len(stations)}<br>
    <b>Avg Improvement:</b> {improvement:.1f}m ({(improvement/orig_mean*100):.1f}%)
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    m.save('output/combined_map.html')
    print(f"\nCombined map saved to: output/combined_map.html")
    
    # Print summary
    print("\n" + "=" * 60)
    print("COMBINED MAP STATISTICS")
    print("=" * 60)
    print(f"Total stations: {len(stations)}")
    print(f"Original TWD67 avg offset: {orig_mean:.2f} m")
    print(f"Converted TWD67 avg offset: {conv_mean:.2f} m")
    print(f"Average improvement: {improvement:.2f} m ({(improvement/orig_mean*100):.1f}%)")
    print("=" * 60)
    
    return stations

if __name__ == "__main__":
    create_combined_map()
