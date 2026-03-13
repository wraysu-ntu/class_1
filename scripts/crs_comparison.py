#!/usr/bin/env python3
"""
坐標系統比較分析腳本
分析氣象站 API 中兩個不同坐標系統的差異
"""

import os
import requests
import pandas as pd
import folium
import math
from datetime import datetime
from dotenv import load_dotenv

# 載入環境變數
load_dotenv()

class CRSComparator:
    def __init__(self):
        self.api_key = os.getenv('CWA_API_KEY')
        self.base_url = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
        self.dataset_id = "O-A0003-001"

        if not self.api_key:
            raise ValueError("CWA_API_KEY 未在 .env 檔案中設定")

    def haversine_distance(self, lat1, lon1, lat2, lon2):
        """計算兩點之間的 Haversine 距離（公尺）"""
        # 將角度轉換為弧度
        lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

        # Haversine 公式
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))

        # 地球半徑（公尺）
        r = 6371000
        return c * r

    def fetch_weather_data(self):
        """獲取氣象資料"""
        url = f"{self.base_url}/{self.dataset_id}"
        params = {
            'Authorization': self.api_key,
            'format': 'JSON'
        }

        try:
            # 忽略 SSL 憑證驗證（僅用於開發測試）
            response = requests.get(url, params=params, verify=False)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"API 請求失敗: {e}")
            return None

    def parse_dual_coordinates(self, data):
        """解析雙坐標系統資料"""
        if not data or 'records' not in data:
            return None

        stations = []
        records = data['records']['Station']

        for record in records:
            try:
                # 獲取坐標資訊
                coordinates = record['GeoInfo']['Coordinates']

                # 檢查是否有兩個坐標系統
                if len(coordinates) >= 2:
                    coord1 = coordinates[0]  # 第一個坐標系統
                    coord2 = coordinates[1]  # 第二個坐標系統
                else:
                    # 如果只有一個坐標，複製一份用於比較
                    coord1 = coordinates[0]
                    coord2 = coordinates[0]

                # 解析第一個坐標系統
                lat1 = float(coord1['StationLatitude'])
                lon1 = float(coord1['StationLongitude'])
                coord1_name = coord1.get('CoordinateName', 'Unknown')

                # 解析第二個坐標系統
                lat2 = float(coord2['StationLatitude'])
                lon2 = float(coord2['StationLongitude'])
                coord2_name = coord2.get('CoordinateName', 'Unknown')

                # 計算距離差異
                distance = self.haversine_distance(lat1, lon1, lat2, lon2)

                station_info = {
                    'station_id': record['StationId'],
                    'station_name': record['StationName'],
                    'location': record['GeoInfo']['CountyName'] + record['GeoInfo']['TownName'],

                    # 第一個坐標系統
                    'coord1_name': coord1_name,
                    'lat1': lat1,
                    'lon1': lon1,

                    # 第二個坐標系統
                    'coord2_name': coord2_name,
                    'lat2': lat2,
                    'lon2': lon2,

                    # 距離差異
                    'distance_meters': distance,
                    'distance_km': distance / 1000,

                    # 氣象資料
                    'temperature': float(record['WeatherElement']['AirTemperature']) if record['WeatherElement']['AirTemperature'] else None,
                    'humidity': float(record['WeatherElement']['RelativeHumidity']) if record['WeatherElement']['RelativeHumidity'] else None,
                    'observation_time': record['ObsTime']['DateTime']
                }

                stations.append(station_info)

            except (KeyError, ValueError, TypeError, IndexError) as e:
                print(f"解析站點資料時發生錯誤 {record.get('StationId', 'Unknown')}: {e}")
                continue

        return pd.DataFrame(stations)

    def generate_statistics(self, df):
        """生成統計資訊"""
        if df is None or df.empty:
            return

        print("\n=== 坐標系統差異統計 ===")
        print(f"總測站數: {len(df)}")

        # 距離統計
        distance_stats = df['distance_meters'].describe()
        print(f"\n距離差異統計 (公尺):")
        print(f"平均差異: {distance_stats['mean']:.2f} m")
        print(f"最小差異: {distance_stats['min']:.2f} m")
        print(f"最大差異: {distance_stats['max']:.2f} m")
        print(f"標準差: {distance_stats['std']:.2f} m")

        # 找出差異最大的測站
        max_diff_station = df.loc[df['distance_meters'].idxmax()]
        min_diff_station = df.loc[df['distance_meters'].idxmin()]

        print(f"\n差異最大的測站:")
        print(f"  {max_diff_station['station_name']}: {max_diff_station['distance_meters']:.2f} m")
        print(f"  坐標系1: {max_diff_station['coord1_name']} ({max_diff_station['lat1']:.6f}, {max_diff_station['lon1']:.6f})")
        print(f"  坐標系2: {max_diff_station['coord2_name']} ({max_diff_station['lat2']:.6f}, {max_diff_station['lon2']:.6f})")

        print(f"\n差異最小的測站:")
        print(f"  {min_diff_station['station_name']}: {min_diff_station['distance_meters']:.2f} m")
        print(f"  坐標系1: {min_diff_station['coord1_name']} ({min_diff_station['lat1']:.6f}, {min_diff_station['lon1']:.6f})")
        print(f"  坐標系2: {min_diff_station['coord2_name']} ({min_diff_station['lat2']:.6f}, {min_diff_station['lon2']:.6f})")

        # 坐標系統名稱統計
        coord1_names = df['coord1_name'].value_counts()
        coord2_names = df['coord2_name'].value_counts()

        print(f"\n坐標系統1分佈:")
        for name, count in coord1_names.items():
            print(f"  {name}: {count} 個測站")

        print(f"\n坐標系統2分佈:")
        for name, count in coord2_names.items():
            print(f"  {name}: {count} 個測站")

        # 距離分佈
        print(f"\n距離差異分佈:")
        print(f"  < 1m: {len(df[df['distance_meters'] < 1])} 個測站")
        print(f"  1-10m: {len(df[(df['distance_meters'] >= 1) & (df['distance_meters'] < 10)])} 個測站")
        print(f"  10-100m: {len(df[(df['distance_meters'] >= 10) & (df['distance_meters'] < 100)])} 個測站")
        print(f"  100-1000m: {len(df[(df['distance_meters'] >= 100) & (df['distance_meters'] < 1000)])} 個測站")
        print(f"  > 1km: {len(df[df['distance_meters'] >= 1000])} 個測站")

    def create_comparison_map(self, df):
        """創建坐標比較地圖"""
        if df is None or df.empty:
            return None

        # 計算地圖中心點
        center_lat = (df['lat1'].mean() + df['lat2'].mean()) / 2
        center_lon = (df['lon1'].mean() + df['lon2'].mean()) / 2

        # 創建地圖
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=7,
            tiles='OpenStreetMap'
        )

        # 添加圖例
        legend_html = '''
        <div style="position: fixed;
                    top: 10px; right: 10px; width: 250px; height: 150px;
                    background-color: white; border:2px solid grey; z-index:9999;
                    font-size:14px; padding: 10px">
        <h4>坐標系統比較圖例</h4>
        <i class="fa fa-circle" style="color:blue"></i> 坐標系統1<br>
        <i class="fa fa-circle" style="color:red"></i> 坐標系統2<br>
        <i class="fa fa-minus" style="color:green"></i> 連接線<br>
        線條粗細表示距離差異
        </div>
        '''
        m.get_root().html.add_child(folium.Element(legend_html))

        # 為每個測站添加標記和連接線
        for idx, row in df.iterrows():
            # 創建彈窗內容
            popup_content = f"""
            <b>{row['station_name']}</b><br>
            測站ID: {row['station_id']}<br>
            位置: {row['location']}<br>
            <br>
            <b>坐標系統1 ({row['coord1_name']})</b><br>
            緯度: {row['lat1']:.6f}<br>
            經度: {row['lon1']:.6f}<br>
            <br>
            <b>坐標系統2 ({row['coord2_name']})</b><br>
            緯度: {row['lat2']:.6f}<br>
            經度: {row['lon2']:.6f}<br>
            <br>
            <b>距離差異: {row['distance_meters']:.2f} m</b><br>
            溫度: {row['temperature']:.1f}°C<br>
            觀測時間: {row['observation_time']}
            """

            # 坐標系1標記（藍色）
            folium.CircleMarker(
                location=[row['lat1'], row['lon1']],
                radius=6,
                popup=folium.Popup(popup_content, max_width=350),
                tooltip=f"{row['station_name']} - {row['coord1_name']}",
                color='blue',
                fillColor='blue',
                fillOpacity=0.7,
                weight=2
            ).add_to(m)

            # 坐標系2標記（紅色）
            folium.CircleMarker(
                location=[row['lat2'], row['lon2']],
                radius=6,
                popup=folium.Popup(popup_content, max_width=350),
                tooltip=f"{row['station_name']} - {row['coord2_name']}",
                color='red',
                fillColor='red',
                fillOpacity=0.7,
                weight=2
            ).add_to(m)

            # 連接線（綠色，粗細根據距離）
            # 距離越大，線條越粗
            weight = min(1 + row['distance_meters'] / 100, 10)
            opacity = min(0.3 + row['distance_meters'] / 1000, 0.9)

            folium.PolyLine(
                locations=[[row['lat1'], row['lon1']], [row['lat2'], row['lon2']]],
                color='green',
                weight=weight,
                opacity=opacity,
                tooltip=f"距離差異: {row['distance_meters']:.2f} m"
            ).add_to(m)

        return m

    def save_data(self, df, filename=None):
        """儲存比較資料"""
        if df is None or df.empty:
            return

        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"outputs/crs_comparison_{timestamp}.csv"

        # 確保輸出目錄存在
        os.makedirs(os.path.dirname(filename), exist_ok=True)

        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"比較資料已儲存至: {filename}")

    def run(self):
        """執行完整分析流程"""
        print("🔍 開始坐標系統比較分析...")

        # 獲取資料
        print("📡 正在獲取氣象資料...")
        raw_data = self.fetch_weather_data()

        if raw_data is None:
            print("❌ 無法獲取氣象資料")
            return None, None

        # 解析雙坐標資料
        print("🔄 正在解析雙坐標系統資料...")
        df = self.parse_dual_coordinates(raw_data)

        if df is None or df.empty:
            print("❌ 無法解析坐標資料")
            return None, None

        print(f"✅ 成功解析 {len(df)} 個測站的雙坐標資料")

        # 生成統計
        self.generate_statistics(df)

        # 儲存資料
        self.save_data(df)

        # 創建比較地圖
        print("🗺️ 正在創建坐標比較地圖...")
        comparison_map = self.create_comparison_map(df)

        if comparison_map:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            map_file = f"outputs/crs_comparison_map_{timestamp}.html"
            comparison_map.save(map_file)
            print(f"📍 比較地圖已儲存至: {map_file}")

        return df, comparison_map

def main():
    """主程式"""
    try:
        comparator = CRSComparator()
        df, map_obj = comparator.run()

        if df is not None:
            print("\n🎉 坐標系統比較分析完成!")
            print("💡 提示: 可以在瀏覽器中開啟 HTML 地圖檔案查看詳細比較")

    except Exception as e:
        print(f"❌ 程式執行失敗: {e}")

if __name__ == "__main__":
    main()
