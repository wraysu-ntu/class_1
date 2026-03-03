#!/usr/bin/env python3
"""
坐標參考系統 (CRS) 比較分析腳本
分析氣象站 API 中 TWD67 和 WGS84 坐標系統的差異
"""

import pandas as pd
import folium
import numpy as np
from math import radians, cos, sin, asin, sqrt
import json
import os
from datetime import datetime

class CRSCoordinateAnalyzer:
    def __init__(self):
        self.earth_radius_km = 6371.0  # 地球半徑（公里）
        
    def haversine_distance(self, lat1, lon1, lat2, lon2):
        """計算兩點之間的 Haversine 距離（公里）"""
        # 將十進制度轉換為弧度
        lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
        
        # Haversine 公式
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))
        
        return self.earth_radius_km * c
    
    def parse_dual_coordinates(self, csv_file):
        """解析包含兩種坐標系統的氣象站資料"""
        try:
            df = pd.read_csv(csv_file)
            print(f"成功讀取 {len(df)} 筆測站資料")
        except Exception as e:
            print(f"讀取 CSV 檔案失敗: {e}")
            return None
        
        # 重新獲取原始 API 資料以取得雙坐標
        stations_with_dual_coords = []
        
        # 讀取 API 回應檔案
        api_response_file = 'outputs/api_response_debug.json'
        if os.path.exists(api_response_file):
            with open(api_response_file, 'r', encoding='utf-8') as f:
                api_data = json.load(f)
            
            for record in api_data['records']['Station']:
                try:
                    coordinates = record['GeoInfo']['Coordinates']
                    
                    # 提取 TWD67 和 WGS84 坐標
                    twd67_coord = None
                    wgs84_coord = None
                    
                    for coord in coordinates:
                        if coord['CoordinateName'] == 'TWD67':
                            twd67_coord = {
                                'lat': float(coord['StationLatitude']),
                                'lon': float(coord['StationLongitude'])
                            }
                        elif coord['CoordinateName'] == 'WGS84':
                            wgs84_coord = {
                                'lat': float(coord['StationLatitude']),
                                'lon': float(coord['StationLongitude'])
                            }
                    
                    if twd67_coord and wgs84_coord:
                        # 計算距離差異
                        distance_diff = self.haversine_distance(
                            twd67_coord['lat'], twd67_coord['lon'],
                            wgs84_coord['lat'], wgs84_coord['lon']
                        )
                        
                        station_data = {
                            'station_id': record['StationId'],
                            'station_name': record['StationName'],
                            'location': record['GeoInfo']['CountyName'] + record['GeoInfo']['TownName'],
                            'twd67_lat': twd67_coord['lat'],
                            'twd67_lon': twd67_coord['lon'],
                            'wgs84_lat': wgs84_coord['lat'],
                            'wgs84_lon': wgs84_coord['lon'],
                            'distance_diff_km': distance_diff,
                            'temperature': float(record['WeatherElement']['AirTemperature']) if record['WeatherElement']['AirTemperature'] else None,
                            'humidity': float(record['WeatherElement']['RelativeHumidity']) if record['WeatherElement']['RelativeHumidity'] else None,
                            'weather': record['WeatherElement'].get('Weather', ''),
                            'observation_time': record['ObsTime']['DateTime']
                        }
                        
                        stations_with_dual_coords.append(station_data)
                        
                except (KeyError, ValueError, TypeError) as e:
                    print(f"解析測站 {record.get('StationId', 'Unknown')} 時發生錯誤: {e}")
                    continue
        
        print(f"成功解析 {len(stations_with_dual_coords)} 個測站的雙坐標資料")
        return stations_with_dual_coords
    
    def calculate_distance_statistics(self, stations_data):
        """計算距離差異統計"""
        if not stations_data:
            return None
        
        distances = [station['distance_diff_km'] for station in stations_data]
        
        stats = {
            'total_stations': len(stations_data),
            'mean_distance_km': np.mean(distances),
            'median_distance_km': np.median(distances),
            'std_distance_km': np.std(distances),
            'min_distance_km': np.min(distances),
            'max_distance_km': np.max(distances),
            'distance_95th_percentile': np.percentile(distances, 95),
            'distance_5th_percentile': np.percentile(distances, 5)
        }
        
        return stats, distances
    
    def create_comparison_map(self, stations_data, output_file=None):
        """建立坐標比較地圖"""
        if not stations_data:
            print("沒有資料可繪製")
            return None
        
        # 計算地圖中心點（使用 WGS84 坐標）
        center_lat = np.mean([s['wgs84_lat'] for s in stations_data])
        center_lon = np.mean([s['wgs84_lon'] for s in stations_data])
        
        # 建立地圖
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=8,
            tiles='OpenStreetMap'
        )
        
        # 添加圖例
        legend_html = '''
        <div style="position: fixed; 
                    top: 10px; right: 10px; width: 200px; height: 120px; 
                    background-color: white; border:2px solid grey; z-index:9999; 
                    font-size:14px; padding: 10px">
        <h4 style="margin: 0 0 10px 0;">坐標系統圖例</h4>
        <p style="margin: 5px 0;"><span style="color: blue;">●</span> TWD67 (當作 WGS84)</p>
        <p style="margin: 5px 0;"><span style="color: red;">●</span> WGS84 (正確)</p>
        <p style="margin: 5px 0;"><span style="color: green;">─</span> 連接線</p>
        </div>
        '''
        m.get_root().html.add_child(folium.Element(legend_html))
        
        # 為每個測站添加坐標點和連接線
        for station in stations_data:
            # TWD67 坐標點（藍色）
            folium.CircleMarker(
                location=[station['twd67_lat'], station['twd67_lon']],
                radius=4,
                popup=folium.Popup(f"""
                <div style="width: 200px;">
                    <h4>{station['station_name']}</h4>
                    <p><strong>TWD67 坐標</strong></p>
                    <p>緯度: {station['twd67_lat']:.6f}°</p>
                    <p>經度: {station['twd67_lon']:.6f}°</p>
                    <p><strong>距離差異:</strong> {station['distance_diff_km']:.3f} km</p>
                </div>
                """, max_width=250),
                color='blue',
                weight=2,
                fillColor='blue',
                fillOpacity=0.7
            ).add_to(m)
            
            # WGS84 坐標點（紅色）
            folium.CircleMarker(
                location=[station['wgs84_lat'], station['wgs84_lon']],
                radius=4,
                popup=folium.Popup(f"""
                <div style="width: 200px;">
                    <h4>{station['station_name']}</h4>
                    <p><strong>WGS84 坐標</strong></p>
                    <p>緯度: {station['wgs84_lat']:.6f}°</p>
                    <p>經度: {station['wgs84_lon']:.6f}°</p>
                    <p><strong>距離差異:</strong> {station['distance_diff_km']:.3f} km</p>
                </div>
                """, max_width=250),
                color='red',
                weight=2,
                fillColor='red',
                fillOpacity=0.7
            ).add_to(m)
            
            # 連接線（綠色）
            folium.PolyLine(
                locations=[
                    [station['twd67_lat'], station['twd67_lon']],
                    [station['wgs84_lat'], station['wgs84_lon']]
                ],
                color='green',
                weight=1,
                opacity=0.6
            ).add_to(m)
        
        # 儲存地圖
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"outputs/crs_comparison_map_{timestamp}.html"
        
        m.save(output_file)
        print(f"坐標比較地圖已儲存至: {output_file}")
        return output_file
    
    def save_analysis_results(self, stations_data, stats, distances, output_file=None):
        """儲存分析結果"""
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"outputs/crs_analysis_{timestamp}.csv"
        
        # 建立包含統計資料的 DataFrame
        df = pd.DataFrame(stations_data)
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"分析結果已儲存至: {output_file}")
        
        # 儲存統計摘要
        stats_file = output_file.replace('.csv', '_stats.txt')
        with open(stats_file, 'w', encoding='utf-8') as f:
            f.write("坐標參考系統差異分析統計\n")
            f.write("=" * 40 + "\n\n")
            f.write(f"總測站數: {stats['total_stations']}\n")
            f.write(f"平均距離差異: {stats['mean_distance_km']:.6f} km\n")
            f.write(f"距離差異中位數: {stats['median_distance_km']:.6f} km\n")
            f.write(f"距離差異標準差: {stats['std_distance_km']:.6f} km\n")
            f.write(f"最小距離差異: {stats['min_distance_km']:.6f} km\n")
            f.write(f"最大距離差異: {stats['max_distance_km']:.6f} km\n")
            f.write(f"95% 分位數: {stats['distance_95th_percentile']:.6f} km\n")
            f.write(f"5% 分位數: {stats['distance_5th_percentile']:.6f} km\n")
        
        print(f"統計摘要已儲存至: {stats_file}")
        return output_file, stats_file

def main():
    """主程式"""
    print("開始坐標參考系統比較分析...")
    
    # 查找最新的氣象站 CSV 檔案
    output_dir = "outputs"
    csv_files = [f for f in os.listdir(output_dir) if f.startswith('weather_stations_') and f.endswith('.csv')]
    
    if not csv_files:
        print("找不到氣象站 CSV 資料檔")
        return
    
    latest_csv = max(csv_files, key=lambda x: os.path.getmtime(os.path.join(output_dir, x)))
    csv_path = os.path.join(output_dir, latest_csv)
    print(f"使用資料檔案: {csv_path}")
    
    # 建立分析器
    analyzer = CRSCoordinateAnalyzer()
    
    # 解析雙坐標資料
    print("\n正在解析雙坐標資料...")
    stations_data = analyzer.parse_dual_coordinates(csv_path)
    
    if stations_data:
        # 計算距離統計
        print("\n正在計算距離差異統計...")
        stats, distances = analyzer.calculate_distance_statistics(stations_data)
        
        if stats:
            print(f"\n=== 坐標差異統計 ===")
            print(f"總測站數: {stats['total_stations']}")
            print(f"平均距離差異: {stats['mean_distance_km']:.6f} km")
            print(f"距離差異中位數: {stats['median_distance_km']:.6f} km")
            print(f"距離差異標準差: {stats['std_distance_km']:.6f} km")
            print(f"最小距離差異: {stats['min_distance_km']:.6f} km")
            print(f"最大距離差異: {stats['max_distance_km']:.6f} km")
            print(f"95% 測站差異小於: {stats['distance_95th_percentile']:.6f} km")
            print(f"5% 測站差異大於: {stats['distance_5th_percentile']:.6f} km")
            
            # 建立比較地圖
            print("\n正在建立坐標比較地圖...")
            map_file = analyzer.create_comparison_map(stations_data)
            
            # 儲存分析結果
            print("\n正在儲存分析結果...")
            csv_file, stats_file = analyzer.save_analysis_results(stations_data, stats, distances)
            
            print(f"\n=== 輸出檔案 ===")
            print(f"比較地圖: {map_file}")
            print(f"分析結果: {csv_file}")
            print(f"統計摘要: {stats_file}")
            
        else:
            print("統計計算失敗")
    else:
        print("資料解析失敗")

if __name__ == "__main__":
    main()
