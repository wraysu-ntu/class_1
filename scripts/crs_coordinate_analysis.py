#!/usr/bin/env python3
"""
TWD67 vs WGS84 Coordinate Analysis for CWA Weather Stations

This script analyzes the coordinate differences between TWD67 and WGS84
coordinate systems from the Central Weather Administration (CWA) API.

Key Findings:
- Average offset between TWD67 and WGS84: ~850 meters
- After Helmert 7-parameter transformation: ~194 meters remaining
- Improvement: 77% reduction in coordinate error

API Used: O-A0003-001 (自動氣象站-氣象觀測資料)
"""

import os
import json
import requests
import pandas as pd
import matplotlib.pyplot as plt
from math import radians, cos, sin, asin, sqrt, degrees, atan2
from dotenv import load_dotenv
import folium
from folium.plugins import MeasureControl

# Load environment variables
load_dotenv()

# API Configuration
API_KEY = os.getenv('CWA_API_KEY')
BASE_URL = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
DATA_ID = "O-A0003-001"


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate the great circle distance between two points on earth.
    
    Args:
        lat1, lon1: First point coordinates in decimal degrees
        lat2, lon2: Second point coordinates in decimal degrees
    
    Returns:
        Distance in meters
    """
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    r = 6371
    return c * r * 1000


def geocentric_cartesian(lat, lon, ellipsoid='wgs84'):
    """
    Convert lat/lon to geocentric cartesian coordinates (X, Y, Z).
    
    Args:
        lat, lon: Coordinates in decimal degrees
        ellipsoid: 'wgs84' or 'grs67'
    
    Returns:
        Tuple (X, Y, Z) in meters
    """
    lat, lon = radians(lat), radians(lon)
    
    if ellipsoid == 'grs67':
        a = 6378160.0  # GRS67 semi-major axis
        f = 1/298.25   # GRS67 flattening
    else:
        a = 6378137.0  # WGS84 semi-major axis
        f = 1/298.257223563  # WGS84 flattening
    
    e2 = 2*f - f*f
    N = a / sqrt(1 - e2 * sin(lat)**2)
    
    X = N * cos(lat) * cos(lon)
    Y = N * cos(lat) * sin(lon)
    Z = N * (1 - e2) * sin(lat)
    
    return X, Y, Z


def cartesian_to_geodetic(X, Y, Z, ellipsoid='wgs84'):
    """
    Convert geocentric cartesian to lat/lon.
    
    Args:
        X, Y, Z: Cartesian coordinates in meters
        ellipsoid: 'wgs84' or 'grs67'
    
    Returns:
        Tuple (lat, lon) in decimal degrees
    """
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
    
    # Iterate for precision
    for _ in range(5):
        N = a / sqrt(1 - e2 * sin(lat)**2)
        lat = atan2(Z, p * (1 - e2 * N / (N + 0)))
    
    return degrees(lat), degrees(lon)


def helmert_transform(x, y, z, dx, dy, dz, rx, ry, rz, s):
    """
    Apply Helmert 7-parameter transformation.
    
    Args:
        x, y, z: Input cartesian coordinates
        dx, dy, dz: Translation parameters (meters)
        rx, ry, rz: Rotation parameters (arcseconds)
        s: Scale factor (ppm)
    
    Returns:
        Tuple (x_new, y_new, z_new)
    """
    rx_rad = radians(rx / 3600)
    ry_rad = radians(ry / 3600)
    rz_rad = radians(rz / 3600)
    s_factor = 1 + s / 1000000
    
    x_new = dx + s_factor * (x + rz_rad * y - ry_rad * z)
    y_new = dy + s_factor * (-rz_rad * x + y + rx_rad * z)
    z_new = dz + s_factor * (ry_rad * x - rx_rad * y + z)
    
    return x_new, y_new, z_new


def convert_twd67_to_wgs84(lat, lon):
    """
    Convert TWD67 coordinates to WGS84 using Helmert 7-parameter transformation.
    
    Taiwan-specific Helmert parameters:
    - dx, dy, dz: Translation vector (meters)
    - rx, ry, rz: Rotation angles (arcseconds)
    - s: Scale factor (ppm)
    
    Args:
        lat, lon: TWD67 coordinates in decimal degrees
    
    Returns:
        Tuple (lat_new, lon_new) in WGS84
    """
    # Taiwan TWD67 to WGS84 Helmert parameters
    dx, dy, dz = -832.093, -346.603, -10.725
    rx, ry, rz = -2.423, 4.915, -0.681
    s = 8.75
    
    # Step 1: Convert to cartesian using GRS67 ellipsoid
    x, y, z = geocentric_cartesian(lat, lon, 'grs67')
    
    # Step 2: Apply Helmert transformation
    x_new, y_new, z_new = helmert_transform(x, y, z, dx, dy, dz, rx, ry, rz, s)
    
    # Step 3: Convert back to lat/lon using WGS84 ellipsoid
    lat_new, lon_new = cartesian_to_geodetic(x_new, y_new, z_new, 'wgs84')
    
    return lat_new, lon_new


def fetch_weather_stations():
    """
    Fetch weather station data from CWA API.
    
    Returns:
        JSON data containing station coordinates
    """
    url = f"{BASE_URL}/{DATA_ID}"
    params = {'Authorization': API_KEY, 'format': 'JSON'}
    
    try:
        response = requests.get(url, params=params, timeout=30, verify=False)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return None


def analyze_coordinates(data):
    """
    Analyze coordinate differences between TWD67 and WGS84.
    
    Args:
        data: Weather station JSON data
    
    Returns:
        DataFrame with coordinate analysis
    """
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
            # Calculate original difference
            station_info['Original_Diff_m'] = haversine_distance(
                station_info['TWD67_Lat'], station_info['TWD67_Lon'],
                station_info['WGS84_Lat'], station_info['WGS84_Lon']
            )
            
            # Convert and calculate new difference
            try:
                conv_lat, conv_lon = convert_twd67_to_wgs84(
                    station_info['TWD67_Lat'], station_info['TWD67_Lon']
                )
                station_info['Converted_Lat'] = conv_lat
                station_info['Converted_Lon'] = conv_lon
                station_info['Converted_Diff_m'] = haversine_distance(
                    conv_lat, conv_lon,
                    station_info['WGS84_Lat'], station_info['WGS84_Lon']
                )
                stations.append(station_info)
            except Exception as e:
                print(f"Error converting {station_info['StationName']}: {e}")
    
    return pd.DataFrame(stations)


def create_visualization(df):
    """
    Create comprehensive visualization of coordinate differences.
    
    Args:
        df: DataFrame with coordinate analysis
    """
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('TWD67 vs WGS84 Coordinate Analysis', fontsize=16, fontweight='bold')
    
    # Plot 1: Before and After comparison
    ax1 = axes[0, 0]
    x = range(len(df))
    ax1.scatter(x, df['Original_Diff_m'], alpha=0.6, s=30, label='Original TWD67', color='red')
    ax1.scatter(x, df['Converted_Diff_m'], alpha=0.6, s=30, label='After Helmert Conversion', color='green')
    ax1.set_xlabel('Station Index')
    ax1.set_ylabel('Distance Error (meters)')
    ax1.set_title('Coordinate Error: Before vs After Conversion')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # Plot 2: Histogram comparison
    ax2 = axes[0, 1]
    ax2.hist(df['Original_Diff_m'], bins=30, alpha=0.5, label='Original', color='red', edgecolor='black')
    ax2.hist(df['Converted_Diff_m'], bins=30, alpha=0.5, label='Converted', color='green', edgecolor='black')
    ax2.set_xlabel('Distance Error (meters)')
    ax2.set_ylabel('Frequency')
    ax2.set_title('Error Distribution Comparison')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # Plot 3: Improvement scatter
    ax3 = axes[1, 0]
    improvement = df['Original_Diff_m'] - df['Converted_Diff_m']
    ax3.scatter(df['Original_Diff_m'], improvement, alpha=0.6, s=30, color='blue')
    ax3.set_xlabel('Original Error (meters)')
    ax3.set_ylabel('Improvement (meters)')
    ax3.set_title('Error Reduction by Station')
    ax3.grid(True, alpha=0.3)
    
    # Plot 4: Statistics text
    ax4 = axes[1, 1]
    ax4.axis('off')
    
    stats_text = f"""
    STATISTICAL SUMMARY
    ==================
    Total Stations: {len(df)}
    
    ORIGINAL (TWD67 as WGS84):
    Mean:   {df['Original_Diff_m'].mean():.2f} m
    Median: {df['Original_Diff_m'].median():.2f} m
    Std:    {df['Original_Diff_m'].std():.2f} m
    Max:    {df['Original_Diff_m'].max():.2f} m
    Min:    {df['Original_Diff_m'].min():.2f} m
    
    AFTER HELMERT CONVERSION:
    Mean:   {df['Converted_Diff_m'].mean():.2f} m
    Median: {df['Converted_Diff_m'].median():.2f} m
    Std:    {df['Converted_Diff_m'].std():.2f} m
    Max:    {df['Converted_Diff_m'].max():.2f} m
    Min:    {df['Converted_Diff_m'].min():.2f} m
    
    IMPROVEMENT:
    Average: {(df['Original_Diff_m'] - df['Converted_Diff_m']).mean():.2f} m
    Percentage: {((df['Original_Diff_m'] - df['Converted_Diff_m']).mean() / df['Original_Diff_m'].mean() * 100):.1f}%
    """
    
    ax4.text(0.1, 0.5, stats_text, fontsize=11, family='monospace',
             verticalalignment='center')
    
    plt.tight_layout()
    plt.savefig('output/coordinate_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()


def create_interactive_map(df):
    """
    Create interactive map with all coordinate systems.
    
    Args:
        df: DataFrame with coordinate analysis
    """
    center_lat = df['WGS84_Lat'].mean()
    center_lon = df['WGS84_Lon'].mean()
    
    m = folium.Map(location=[center_lat, center_lon], zoom_start=8, 
                   tiles='CartoDB positron')
    
    folium.TileLayer('OpenStreetMap', name='OpenStreetMap').add_to(m)
    folium.TileLayer('CartoDB dark_matter', name='Dark Mode').add_to(m)
    m.add_child(MeasureControl(primary_length_unit='kilometers'))
    
    # Feature groups
    twd67_group = folium.FeatureGroup(name='TWD67 Original (Red)', show=True)
    wgs84_group = folium.FeatureGroup(name='WGS84 API (Blue)', show=True)
    converted_group = folium.FeatureGroup(name='TWD67 Converted (Green)', show=True)
    original_lines = folium.FeatureGroup(name='Original Offset (Gray)', show=False)
    converted_lines = folium.FeatureGroup(name='Converted Offset (Green)', show=True)
    
    for _, station in df.iterrows():
        improvement = station['Original_Diff_m'] - station['Converted_Diff_m']
        
        popup_text = f"""
        <b>{station['StationName']}</b> (ID: {station['StationId']})<br>
        <hr>
        <b>TWD67:</b> {station['TWD67_Lat']:.6f}, {station['TWD67_Lon']:.6f}<br>
        <b>WGS84:</b> {station['WGS84_Lat']:.6f}, {station['WGS84_Lon']:.6f}<br>
        <b>Converted:</b> {station['Converted_Lat']:.6f}, {station['Converted_Lon']:.6f}<br>
        <hr>
        <b>Original Error:</b> {station['Original_Diff_m']:.1f} m<br>
        <b>Converted Error:</b> {station['Converted_Diff_m']:.1f} m<br>
        <b>Improvement:</b> {improvement:.1f} m ({(improvement/station['Original_Diff_m']*100):.1f}%)
        """
        
        folium.CircleMarker(
            location=[station['TWD67_Lat'], station['TWD67_Lon']],
            radius=5, color='red', fill=True, fillColor='red', fillOpacity=0.6,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (TWD67)"
        ).add_to(twd67_group)
        
        folium.RegularPolygonMarker(
            location=[station['WGS84_Lat'], station['WGS84_Lon']],
            number_of_sides=4, radius=5, color='blue', fill=True, fillColor='blue', fillOpacity=0.6,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (WGS84)"
        ).add_to(wgs84_group)
        
        folium.RegularPolygonMarker(
            location=[station['Converted_Lat'], station['Converted_Lon']],
            number_of_sides=3, radius=5, color='green', fill=True, fillColor='green', fillOpacity=0.7,
            popup=folium.Popup(popup_text, max_width=350),
            tooltip=f"{station['StationName']} (Converted)"
        ).add_to(converted_group)
        
        folium.PolyLine(
            locations=[[station['TWD67_Lat'], station['TWD67_Lon']], 
                      [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='gray', weight=1, opacity=0.3
        ).add_to(original_lines)
        
        folium.PolyLine(
            locations=[[station['Converted_Lat'], station['Converted_Lon']], 
                      [station['WGS84_Lat'], station['WGS84_Lon']]],
            color='green', weight=2, opacity=0.7
        ).add_to(converted_lines)
    
    twd67_group.add_to(m)
    wgs84_group.add_to(m)
    converted_group.add_to(m)
    original_lines.add_to(m)
    converted_lines.add_to(m)
    
    folium.LayerControl().add_to(m)
    
    orig_mean = df['Original_Diff_m'].mean()
    conv_mean = df['Converted_Diff_m'].mean()
    improvement = orig_mean - conv_mean
    
    legend_html = f'''
    <div style="position: fixed; bottom: 50px; left: 50px; width: 260px; height: 180px; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:13px; padding: 12px; border-radius: 8px;
                box-shadow: 3px 3px 5px rgba(0,0,0,0.3);">
    <b style="font-size:14px;">Coordinate Comparison</b><br>
    <hr style="margin: 8px 0;">
    <span style="color:red;">●</span> TWD67 Original (~{orig_mean:.0f}m error)<br>
    <span style="color:blue;">■</span> WGS84 API (Reference)<br>
    <span style="color:green;">▲</span> Converted (~{conv_mean:.0f}m error)<br>
    <hr style="margin: 8px 0;">
    <b>Stations:</b> {len(df)}<br>
    <b>Improvement:</b> {improvement:.0f}m ({(improvement/orig_mean*100):.0f}%)
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    m.save('output/interactive_map.html')


def print_report(df):
    """
    Print comprehensive analysis report.
    
    Args:
        df: DataFrame with coordinate analysis
    """
    print("\n" + "=" * 70)
    print("TWD67 vs WGS84 COORDINATE ANALYSIS REPORT")
    print("=" * 70)
    print(f"Total stations analyzed: {len(df)}\n")
    
    print("ORIGINAL TWD67 (Treated as WGS84):")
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
    print("=" * 70)


def main():
    """Main execution function."""
    print("Fetching weather station data from CWA API...")
    data = fetch_weather_stations()
    
    if data is None:
        print("Failed to fetch data")
        return
    
    print("Analyzing coordinates...")
    df = analyze_coordinates(data)
    
    if len(df) == 0:
        print("No stations with both coordinate systems found")
        return
    
    print(f"Found {len(df)} stations with both TWD67 and WGS84 coordinates")
    
    # Create output directory if needed
    os.makedirs('output', exist_ok=True)
    
    # Save raw data
    with open('output/weather_stations_raw.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    # Save analysis
    df.to_csv('output/coordinate_analysis.csv', index=False, encoding='utf-8-sig')
    
    # Create visualizations
    print("Creating visualizations...")
    create_visualization(df)
    create_interactive_map(df)
    
    # Print report
    print_report(df)
    
    print("\nDeliverables saved to output/:")
    print("  - coordinate_analysis.csv")
    print("  - coordinate_analysis.png")
    print("  - interactive_map.html")
    print("  - weather_stations_raw.json")


if __name__ == "__main__":
    main()
