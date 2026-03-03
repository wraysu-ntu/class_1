import os
import requests
import json
import pandas as pd
import matplotlib.pyplot as plt
from math import radians, cos, sin, asin, sqrt
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# CWA API Configuration
API_KEY = os.getenv('CWA_API_KEY')
BASE_URL = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
DATA_ID = "O-A0003-001"  # 自動氣象站-氣象觀測資料

def fetch_weather_stations():
    """Fetch weather station data from CWA API"""
    url = f"{BASE_URL}/{DATA_ID}"
    params = {
        'Authorization': API_KEY,
        'format': 'JSON'
    }
    
    try:
        response = requests.get(url, params=params, timeout=30, verify=False)
        response.raise_for_status()
        data = response.json()
        
        # Save raw data for debugging
        os.makedirs('output', exist_ok=True)
        with open('output/weather_stations_raw.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        return data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return None

def parse_station_coordinates(data):
    """Parse TWD67 and WGS84 coordinates from API response"""
    stations = []
    
    if not data or 'records' not in data or 'Station' not in data['records']:
        print("Invalid data structure")
        return stations
    
    for station in data['records']['Station']:
        station_info = {
            'StationName': station.get('StationName', ''),
            'StationId': station.get('StationId', ''),
            'Latitude': station.get('GeoInfo', {}).get('StationLatitude', None),
            'Longitude': station.get('GeoInfo', {}).get('StationLongitude', None),
        }
        
        # Extract coordinates from different coordinate systems
        coords = station.get('GeoInfo', {}).get('Coordinates', [])
        for coord in coords:
            coord_name = coord.get('CoordinateName', '')
            if coord_name == 'TWD67':
                station_info['TWD67_Lat'] = float(coord.get('StationLatitude', 0))
                station_info['TWD67_Lon'] = float(coord.get('StationLongitude', 0))
            elif coord_name == 'WGS84':
                station_info['WGS84_Lat'] = float(coord.get('StationLatitude', 0))
                station_info['WGS84_Lon'] = float(coord.get('StationLongitude', 0))
        
        # Only add stations that have both coordinate systems
        if all(k in station_info for k in ['TWD67_Lat', 'TWD67_Lon', 'WGS84_Lat', 'WGS84_Lon']):
            stations.append(station_info)
    
    return stations

def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate the great circle distance between two points on earth (specified in decimal degrees)"""
    # Convert decimal degrees to radians
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    
    # Haversine formula
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    
    # Radius of earth in kilometers
    r = 6371
    
    return c * r * 1000  # Convert to meters

def calculate_distances(stations):
    """Calculate distance differences between TWD67 and WGS84 coordinates"""
    for station in stations:
        distance = haversine_distance(
            station['TWD67_Lat'], station['TWD67_Lon'],
            station['WGS84_Lat'], station['WGS84_Lon']
        )
        station['Distance_Diff_m'] = distance
    
    return stations

def create_visualization(stations):
    """Create visualization comparing TWD67 and WGS84 coordinates"""
    df = pd.DataFrame(stations)
    
    # Create figure with multiple subplots
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle('Weather Station Coordinates: TWD67 vs WGS84', fontsize=16, fontweight='bold')
    
    # Plot 1: Scatter plot of both coordinate systems
    ax1 = axes[0, 0]
    ax1.scatter(df['TWD67_Lon'], df['TWD67_Lat'], 
               c='red', alpha=0.6, s=50, label='TWD67', marker='o')
    ax1.scatter(df['WGS84_Lon'], df['WGS84_Lat'], 
               c='blue', alpha=0.6, s=50, label='WGS84', marker='s')
    ax1.set_xlabel('Longitude')
    ax1.set_ylabel('Latitude')
    ax1.set_title('Station Coordinates (Both systems treated as WGS84 EPSG:4326)')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # Plot 2: Connect corresponding stations with lines
    ax2 = axes[0, 1]
    for _, row in df.iterrows():
        ax2.plot([row['TWD67_Lon'], row['WGS84_Lon']], 
                [row['TWD67_Lat'], row['WGS84_Lat']], 
                'gray', alpha=0.3, linewidth=0.5)
    ax2.scatter(df['TWD67_Lon'], df['TWD67_Lat'], 
               c='red', alpha=0.6, s=30, label='TWD67', marker='o')
    ax2.scatter(df['WGS84_Lon'], df['WGS84_Lat'], 
               c='blue', alpha=0.6, s=30, label='WGS84', marker='s')
    ax2.set_xlabel('Longitude')
    ax2.set_ylabel('Latitude')
    ax2.set_title('Coordinate Differences (Lines connect same stations)')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # Plot 3: Histogram of distance differences
    ax3 = axes[1, 0]
    ax3.hist(df['Distance_Diff_m'], bins=30, edgecolor='black', alpha=0.7)
    ax3.set_xlabel('Distance Difference (meters)')
    ax3.set_ylabel('Frequency')
    ax3.set_title('Distribution of Coordinate Differences')
    ax3.grid(True, alpha=0.3)
    
    # Add statistics text
    mean_diff = df['Distance_Diff_m'].mean()
    median_diff = df['Distance_Diff_m'].median()
    std_diff = df['Distance_Diff_m'].std()
    max_diff = df['Distance_Diff_m'].max()
    min_diff = df['Distance_Diff_m'].min()
    
    stats_text = f'Mean: {mean_diff:.2f}m\nMedian: {median_diff:.2f}m\nStd: {std_diff:.2f}m\nMax: {max_diff:.2f}m\nMin: {min_diff:.2f}m'
    ax3.text(0.7, 0.8, stats_text, transform=ax3.transAxes, 
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
    
    # Plot 4: Distance difference by station
    ax4 = axes[1, 1]
    indices = range(len(df))
    ax4.bar(indices, df['Distance_Diff_m'], alpha=0.7)
    ax4.set_xlabel('Station Index')
    ax4.set_ylabel('Distance Difference (meters)')
    ax4.set_title('Distance Difference by Station')
    ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('output/coordinate_comparison.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    return df

def generate_report(stations, df):
    """Generate statistical analysis report"""
    print("=" * 60)
    print("WEATHER STATION COORDINATE ANALYSIS REPORT")
    print("=" * 60)
    print(f"Total stations analyzed: {len(stations)}")
    print(f"API Data ID: O-A0003-001 (自動氣象站-氣象觀測資料)")
    print()
    
    print("DISTANCE DIFFERENCE STATISTICS:")
    print("-" * 40)
    print(f"Mean difference:     {df['Distance_Diff_m'].mean():.2f} meters")
    print(f"Median difference:   {df['Distance_Diff_m'].median():.2f} meters")
    print(f"Standard deviation:  {df['Distance_Diff_m'].std():.2f} meters")
    print(f"Maximum difference:  {df['Distance_Diff_m'].max():.2f} meters")
    print(f"Minimum difference:  {df['Distance_Diff_m'].min():.2f} meters")
    print(f"95th percentile:     {df['Distance_Diff_m'].quantile(0.95):.2f} meters")
    print()
    
    # Find stations with largest differences
    print("TOP 10 STATIONS WITH LARGEST COORDINATE DIFFERENCES:")
    print("-" * 60)
    top_10 = df.nlargest(10, 'Distance_Diff_m')[['StationName', 'StationId', 'Distance_Diff_m']]
    for _, row in top_10.iterrows():
        print(f"{row['StationName']:<20} (ID: {row['StationId']}) - {row['Distance_Diff_m']:.2f}m")
    print()
    
    # Save detailed results to CSV
    df.to_csv('output/coordinate_analysis.csv', index=False, encoding='utf-8-sig')
    print("Detailed results saved to: output/coordinate_analysis.csv")
    print("Visualization saved to: output/coordinate_comparison.png")
    print("=" * 60)

def main():
    print("Fetching weather station data from CWA API...")
    data = fetch_weather_stations()
    
    if not data:
        print("Failed to fetch data")
        return
    
    print("Parsing station coordinates...")
    stations = parse_station_coordinates(data)
    
    if not stations:
        print("No stations with both coordinate systems found")
        return
    
    print(f"Found {len(stations)} stations with both TWD67 and WGS84 coordinates")
    
    print("Calculating coordinate differences...")
    stations = calculate_distances(stations)
    
    print("Creating visualization...")
    df = create_visualization(stations)
    
    print("Generating report...")
    generate_report(stations, df)
    
    print("Analysis complete!")

if __name__ == "__main__":
    main()
