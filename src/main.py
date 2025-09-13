import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pandas as pd
import cv2
import os
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.animation import FuncAnimation
import numpy as np
from PIL import Image, ImageTk
import threading
import queue
from pathlib import Path


class VideoCSVSyncApp:
    def __init__(self, root):
        self.root = root
        self.root.title("動画・CSV同期ツール")
        self.root.geometry("1400x800")
        
        self.csv_data = None
        self.csv_start_time = None
        self.video_cap = None
        self.video_start_time = None
        self.video_fps = 30
        self.is_playing = False
        self.current_time = None
        self.captures = []
        self.video_folder = None
        self.current_video_file = None
        
        self.setup_ui()
        
    def setup_ui(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        left_frame = ttk.LabelFrame(main_frame, text="CSVデータ", padding=10)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        csv_controls = ttk.Frame(left_frame)
        csv_controls.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(csv_controls, text="CSVファイルを開く", command=self.load_csv).pack(side=tk.LEFT, padx=5)
        ttk.Label(csv_controls, text="開始時刻:").pack(side=tk.LEFT, padx=(20, 5))
        self.csv_time_entry = ttk.Entry(csv_controls, width=20)
        self.csv_time_entry.pack(side=tk.LEFT)
        self.csv_time_entry.insert(0, "2024-01-01 00:00:00")
        
        self.figure = plt.Figure(figsize=(6, 4), dpi=100)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, left_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        self.time_line = None
        
        right_frame = ttk.LabelFrame(main_frame, text="動画", padding=10)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        
        video_controls = ttk.Frame(right_frame)
        video_controls.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(video_controls, text="動画ファイルを開く", command=self.load_video).pack(side=tk.LEFT, padx=5)
        ttk.Button(video_controls, text="動画フォルダを選択", command=self.select_video_folder).pack(side=tk.LEFT, padx=5)
        
        self.video_time_frame = ttk.Frame(video_controls)
        self.video_time_frame.pack(side=tk.LEFT, padx=(20, 5))
        ttk.Label(self.video_time_frame, text="開始時刻:").pack(side=tk.LEFT)
        self.video_time_entry = ttk.Entry(self.video_time_frame, width=20)
        self.video_time_entry.pack(side=tk.LEFT)
        
        self.video_label = ttk.Label(right_frame, text="動画が読み込まれていません")
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        control_frame = ttk.Frame(self.root)
        control_frame.pack(fill=tk.X, padx=10, pady=10)
        
        self.play_button = ttk.Button(control_frame, text="再生", command=self.toggle_play)
        self.play_button.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="キャプチャ", command=self.capture_frame).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="画像を保存", command=self.save_captures).pack(side=tk.LEFT, padx=5)
        
        self.time_slider = ttk.Scale(control_frame, from_=0, to=100, orient=tk.HORIZONTAL, command=self.on_slider_change)
        self.time_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=20)
        
        self.time_label = ttk.Label(control_frame, text="00:00:00")
        self.time_label.pack(side=tk.LEFT, padx=5)
        
        self.root.bind("<Control-o>", lambda e: self.load_csv())
        self.root.bind("<Control-v>", lambda e: self.load_video())
        self.root.bind("<space>", lambda e: self.toggle_play())
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
    def load_csv(self):
        file_path = filedialog.askopenfilename(
            title="CSVファイルを選択",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if file_path:
            try:
                self.csv_data = pd.read_csv(file_path)
                self.process_csv_data()
                self.plot_csv_data()
                messagebox.showinfo("成功", "CSVファイルを読み込みました")
            except Exception as e:
                messagebox.showerror("エラー", f"CSVファイルの読み込みに失敗しました: {str(e)}")
    
    def process_csv_data(self):
        if 'time' in self.csv_data.columns:
            self.csv_data['timestamp'] = pd.to_datetime(self.csv_data['time'])
        elif 't' in self.csv_data.columns:
            start_time_str = self.csv_time_entry.get()
            try:
                start_time = datetime.strptime(start_time_str, "%Y-%m-%d %H:%M:%S")
                self.csv_data['timestamp'] = start_time + pd.to_timedelta(self.csv_data['t'], unit='s')
            except ValueError:
                messagebox.showwarning("警告", "開始時刻の形式が正しくありません。デフォルト値を使用します。")
                start_time = datetime(2024, 1, 1, 0, 0, 0)
                self.csv_data['timestamp'] = start_time + pd.to_timedelta(self.csv_data['t'], unit='s')
        
        if 'timestamp' in self.csv_data.columns:
            self.csv_start_time = self.csv_data['timestamp'].min()
    
    def plot_csv_data(self):
        if self.csv_data is None:
            return
            
        self.ax.clear()
        
        numeric_columns = self.csv_data.select_dtypes(include=[np.number]).columns
        if 't' in numeric_columns:
            x_data = self.csv_data['t']
        elif 'timestamp' in self.csv_data.columns:
            x_data = (self.csv_data['timestamp'] - self.csv_data['timestamp'].min()).dt.total_seconds()
        else:
            x_data = range(len(self.csv_data))
        
        for col in numeric_columns:
            if col not in ['t', 'time']:
                self.ax.plot(x_data, self.csv_data[col], label=col)
        
        self.ax.set_xlabel('Time (s)')
        self.ax.set_ylabel('Value')
        self.ax.legend()
        self.ax.grid(True)
        
        self.canvas.draw()
    
    def load_video(self):
        file_path = filedialog.askopenfilename(
            title="動画ファイルを選択",
            filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv"), ("All files", "*.*")]
        )
        if file_path:
            self.open_video_file(file_path)
    
    def open_video_file(self, file_path):
        try:
            if self.video_cap:
                self.video_cap.release()
            
            self.video_cap = cv2.VideoCapture(file_path)
            self.current_video_file = file_path
            self.video_fps = self.video_cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(self.video_cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self.time_slider.config(to=total_frames - 1)
            
            video_time = self.get_video_start_time(file_path)
            if video_time:
                self.video_start_time = video_time
                self.video_time_entry.delete(0, tk.END)
                self.video_time_entry.insert(0, video_time.strftime("%Y-%m-%d %H:%M:%S"))
            
            self.show_frame(0)
            messagebox.showinfo("成功", "動画ファイルを読み込みました")
        except Exception as e:
            messagebox.showerror("エラー", f"動画ファイルの読み込みに失敗しました: {str(e)}")
    
    def select_video_folder(self):
        folder_path = filedialog.askdirectory(title="動画フォルダを選択")
        if folder_path:
            self.video_folder = folder_path
            messagebox.showinfo("成功", f"動画フォルダを設定しました: {folder_path}")
    
    def get_video_start_time(self, file_path):
        # 1. pymediainfoを使ってメタデータから録画日時を取得
        try:
            from pymediainfo import MediaInfo
            from zoneinfo import ZoneInfo
            media_info = MediaInfo.parse(file_path)
            
            for track in media_info.tracks:
                if track.track_type == 'General':
                    # 撮影日時の取得を試行
                    timestamp_fields = [
                        'recorded_date',
                        'encoded_date', 
                        'tagged_date',
                        'file_last_modification_date',
                        'mastering_date'
                    ]
                    
                    for field in timestamp_fields:
                        if hasattr(track, field) and getattr(track, field):
                            timestamp_str = getattr(track, field)
                            print(f"{field}: {timestamp_str}")
                            
                            # ISO形式の日時をパース
                            try:
                                if 'UTC' in str(timestamp_str):
                                    timestamp_str = str(timestamp_str).replace(' UTC', '+00:00')
                                timestamp = datetime.fromisoformat(str(timestamp_str).replace('Z', '+00:00'))
                                
                                # UTCからJSTに変換
                                if timestamp.tzinfo is not None:
                                    # タイムゾーン情報がある場合はJSTに変換
                                    timestamp_jst = timestamp.astimezone(ZoneInfo('Asia/Tokyo'))
                                    # タイムゾーン情報を削除（ナイーブな日時として扱う）
                                    timestamp_jst = timestamp_jst.replace(tzinfo=None)
                                else:
                                    # すでにナイーブな場合はそのまま使用
                                    timestamp_jst = timestamp
                                
                                self.video_time_entry.delete(0, tk.END)
                                self.video_time_entry.insert(0, timestamp_jst.strftime("%Y-%m-%d %H:%M:%S"))
                                return timestamp_jst
                            except:
                                continue
                                
        except Exception as e:
            print(f"MediaInfo エラー: {e}")
        
        # 2. ユーザー入力の時刻を使用（JSTとして扱う）
        video_time_str = self.video_time_entry.get()
        if video_time_str:
            try:
                return datetime.strptime(video_time_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        
        return None
    
    def show_frame(self, frame_num):
        if self.video_cap is None:
            return
        
        self.video_cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = self.video_cap.read()
        
        if ret:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            height, width = frame.shape[:2]
            max_width = 600
            max_height = 400
            
            scale = min(max_width / width, max_height / height)
            new_width = int(width * scale)
            new_height = int(height * scale)
            
            frame = cv2.resize(frame, (new_width, new_height))
            
            photo = ImageTk.PhotoImage(image=Image.fromarray(frame))
            self.video_label.config(image=photo, text="")
            self.video_label.image = photo
            
            elapsed_seconds = frame_num / self.video_fps
            self.update_time_display(elapsed_seconds)
            self.update_csv_marker(elapsed_seconds)
    
    def update_time_display(self, elapsed_seconds):
        hours = int(elapsed_seconds // 3600)
        minutes = int((elapsed_seconds % 3600) // 60)
        seconds = int(elapsed_seconds % 60)
        self.time_label.config(text=f"{hours:02d}:{minutes:02d}:{seconds:02d}")
    
    def update_csv_marker(self, elapsed_seconds):
        if self.csv_data is None or self.video_start_time is None or self.csv_start_time is None:
            return
        
        current_video_time = self.video_start_time + timedelta(seconds=elapsed_seconds)
        
        relative_time = (current_video_time - self.csv_start_time).total_seconds()
        
        if self.time_line:
            self.time_line.remove()
        
        self.time_line = self.ax.axvline(x=relative_time, color='red', linestyle='--', linewidth=2)
        self.canvas.draw_idle()
    
    def toggle_play(self):
        if self.video_cap is None:
            return
        
        self.is_playing = not self.is_playing
        self.play_button.config(text="一時停止" if self.is_playing else "再生")
        
        if self.is_playing:
            self.play_video()
    
    def play_video(self):
        if not self.is_playing or self.video_cap is None:
            return
        
        current_frame = int(self.video_cap.get(cv2.CAP_PROP_POS_FRAMES))
        self.show_frame(current_frame)
        self.time_slider.set(current_frame)
        
        if current_frame < self.time_slider['to']:
            self.root.after(int(1000 / self.video_fps), self.play_video)
        else:
            self.is_playing = False
            self.play_button.config(text="再生")
    
    def on_slider_change(self, value):
        if self.video_cap is not None and not self.is_playing:
            frame_num = int(float(value))
            self.show_frame(frame_num)
    
    def capture_frame(self):
        if self.video_cap is None:
            messagebox.showwarning("警告", "動画が読み込まれていません")
            return
        
        current_frame = int(self.video_cap.get(cv2.CAP_PROP_POS_FRAMES))
        self.video_cap.set(cv2.CAP_PROP_POS_FRAMES, current_frame - 1)
        ret, frame = self.video_cap.read()
        
        if ret:
            elapsed_seconds = (current_frame - 1) / self.video_fps
            timestamp = None
            
            if self.video_start_time:
                timestamp = self.video_start_time + timedelta(seconds=elapsed_seconds)
            
            self.captures.append({
                'frame': frame,
                'timestamp': timestamp,
                'elapsed_seconds': elapsed_seconds
            })
            
            messagebox.showinfo("成功", f"フレームをキャプチャしました (合計: {len(self.captures)}枚)")
    
    def save_captures(self):
        if not self.captures:
            messagebox.showwarning("警告", "キャプチャされた画像がありません")
            return
        
        folder_path = filedialog.askdirectory(title="保存先フォルダを選択")
        if not folder_path:
            return
        
        try:
            for i, capture in enumerate(self.captures):
                frame = capture['frame']
                timestamp = capture['timestamp']
                
                if timestamp:
                    filename = timestamp.strftime("%Y%m%d_%H%M%S") + f"_{i:03d}.png"
                else:
                    filename = f"capture_{i:03d}.png"
                
                filepath = os.path.join(folder_path, filename)
                cv2.imwrite(filepath, frame)
            
            csv_filepath = os.path.join(folder_path, "captures_timestamps.csv")
            captures_df = pd.DataFrame([
                {
                    'filename': f"{c['timestamp'].strftime('%Y%m%d_%H%M%S')}_{i:03d}.png" if c['timestamp'] else f"capture_{i:03d}.png",
                    'timestamp': c['timestamp'].isoformat() if c['timestamp'] else '',
                    'elapsed_seconds': c['elapsed_seconds']
                }
                for i, c in enumerate(self.captures)
            ])
            captures_df.to_csv(csv_filepath, index=False)
            
            messagebox.showinfo("成功", f"{len(self.captures)}枚の画像を保存しました")
            self.captures.clear()
        except Exception as e:
            messagebox.showerror("エラー", f"画像の保存に失敗しました: {str(e)}")
    
    def on_closing(self):
        if self.video_cap:
            self.video_cap.release()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = VideoCSVSyncApp(root)
    root.mainloop()