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

def create_converted_map():
    with open('output/weather_stations_raw.json', 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("Using custom Helmert 7-parameter transformation")
    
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
    
    print(f"Successfully converted {len(stations)} stations")
    
    center_lat = sum(s['WGS84_Lat'] for s in stations) / len(stations)
    center_lon = sum(s['WGS84_Lon'] for s in stations) / len(stations)
    
    m = folium.Map(location=[center_lat, center_lon], zoom_start=8, tiles='CartoDB positron')
    folium.TileLayer('OpenStreetMap', name='OpenStreetMap').add_to(m)
    folium.TileLayer('CartoDB dark_matter', name='Dark Mode').add_to(m)
    m.add_child(MeasureControl(primary_length_unit='kilometers'))
    
    api_wgs84_group = folium.FeatureGroup(name='API WGS84 (Blue)', show=True)
    converted_group = folium.FeatureGroup(name='Converted TWD67 (Green)', show=True)
    original_group = folium.FeatureGroup(name='Original TWD67 (Red)', show=False)
    converted_lines_group = folium.FeatureGroup(name='Conversion Diff Lines', show=True)
    original_lines_group = folium.FeatureGroup(name='Original Diff Lines', show=False)
    
    for station in stations:
        popup_api = f"""
        <b>{station['StationName']}</b><br>
        ID: {station['StationId']}<br>
        <hr>
        <b>API WGS84:</b> {station['WGS84_Lat']:.6f}, {station['WGS84_Lon']:.6f}<br>
        <b>Converted:</b> {station['Converted_Lat']:.6f}, {station['Converted_Lon']:.6f}<br>
        <b>Original Diff:</b> {station['Original_Diff_m']:.2f} m<br>
        <b>Converted Diff:</b> {station['Converted_Diff_m']:.2f} m<br>
        <b>Improvement:</b> {station['Original_Diff_m'] - station['Converted_Diff_m']:.2f} m
        """
        
        folium.RegularPolygonMarker(
            location=[station['WGS84_Lat'], station['WGS84_Lon']],
            number_of_sides=4, radius=6, color='blue', fill=True, fillColor='blue', fillOpacity=0.7,
            popup=folium.Popup(popup_api, max_width=300),
            tooltip=f"{station['StationName']} (API WGS84)"
        ).add_to(api_wgs84_group)
        
        folium.RegularPolygonMarker(
            location=[station['Converted_Lat'], station['Converted_Lon']],
            number_of_sides=3, radius=6, color='green', fill=True, fillColor='green', fillOpacity=0.7,
            popup=folium.Popup(popup_api, max_width=300),
            tooltip=f"{station['StationName']} (Converted)"
        ).add_to(converted_group)
        
        folium.CircleMarker(
            location=[station['TWD67_Lat'], station['TWD67_Lon']],
            radius=6, color='red', fill=True, fillColor='red', fillOpacity=0.7,
            popup=folium.Popup(popup_api, max_width=300),
            tooltip=f"{station['StationName']} (Original TWD67)"
        ).add_to(original_group)
        
        folium.PolyLine(
            locations=[[station['Converted_Lat'], station['Converted_Lon']], [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='green', weight=2, opacity=0.7,
            popup=folium.Popup(f"Converted diff: {station['Converted_Diff_m']:.2f} m", max_width=200)
        ).add_to(converted_lines_group)
        
        folium.PolyLine(
            locations=[[station['TWD67_Lat'], station['TWD67_Lon']], [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='gray', weight=1, opacity=0.5,
            popup=folium.Popup(f"Original diff: {station['Original_Diff_m']:.2f} m", max_width=200)
        ).add_to(original_lines_group)
    
    api_wgs84_group.add_to(m)
    converted_group.add_to(m)
    original_group.add_to(m)
    converted_lines_group.add_to(m)
    original_lines_group.add_to(m)
    
    folium.LayerControl().add_to(m)
    
    legend_html = '''
    <div style="position: fixed; bottom: 50px; left: 50px; width: 220px; height: 160px; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:14px; padding: 10px; border-radius: 5px; box-shadow: 3px 3px 5px rgba(0,0,0,0.3);">
    <b>Coordinate Systems</b><br>
    <i style="color:blue;">■</i> API WGS84 (Reference)<br>
    <i style="color:green;">▲</i> Converted TWD67<br>
    <i style="color:red;">●</i> Original TWD67<br>
    <i style="color:green;">—</i> Conversion Diff Line<br>
    <i style="color:gray;">—</i> Original Diff Line<br>
    <br>
    <b>Total Stations:</b> ''' + str(len(stations)) + '''
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    m.save('output/converted_map.html')
    print(f"Converted map saved to: output/converted_map.html")
    
    generate_conversion_stats(stations)
    
    df = pd.DataFrame(stations)
    df.to_csv('output/conversion_analysis.csv', index=False, encoding='utf-8-sig')
    print("Detailed data saved to: output/conversion_analysis.csv")
    
    return stations

def generate_conversion_stats(stations):
    df = pd.DataFrame(stations)
    
    print("\n" + "=" * 70)
    print("COORDINATE CONVERSION COMPARISON REPORT")
    print("=" * 70)
    print(f"Total stations analyzed: {len(stations)}\n")
    
    print("ORIGINAL DIFFERENCES (TWD67 treated as WGS84):")
    print("-" * 50)
    print(f"Mean:     {df['Original_Diff_m'].mean():.4f} meters")
    print(f"Median:   {df['Original_Diff_m'].median():.4f} meters")
    print(f"Std Dev:  {df['Original_Diff_m'].std():.4f} meters")
    print(f"Max:      {df['Original_Diff_m'].max():.4f} meters")
    print(f"Min:      {df['Original_Diff_m'].min():.4f} meters")
    print()
    
    print("AFTER HELMERT CONVERSION (TWD67 -> WGS84):")
    print("-" * 50)
    print(f"Mean:     {df['Converted_Diff_m'].mean():.4f} meters")
    print(f"Median:   {df['Converted_Diff_m'].median():.4f} meters")
    print(f"Std Dev:  {df['Converted_Diff_m'].std():.4f} meters")
    print(f"Max:      {df['Converted_Diff_m'].max():.4f} meters")
    print(f"Min:      {df['Converted_Diff_m'].min():.4f} meters")
    print()
    
    improvement = df['Original_Diff_m'].mean() - df['Converted_Diff_m'].mean()
    improvement_pct = (improvement / df['Original_Diff_m'].mean()) * 100
    
    print("IMPROVEMENT SUMMARY:")
    print("-" * 50)
    print(f"Average improvement: {improvement:.4f} meters ({improvement_pct:.2f}%)")
    print(f"Remaining error: {df['Converted_Diff_m'].mean():.4f} meters")
    
    if df['Converted_Diff_m'].mean() < 1:
        print("\nEXCELLENT: Differences are now less than 1 meter!")
        print("The Helmert transformation successfully converted TWD67 to WGS84!")
    elif df['Converted_Diff_m'].mean() < 10:
        print("\nGOOD: Differences are now less than 10 meters!")
    else:
        print(f"\nWARNING: Differences still average {df['Converted_Diff_m'].mean():.2f} meters")
    
    print("=" * 70)

if __name__ == "__main__":
    create_converted_map()
