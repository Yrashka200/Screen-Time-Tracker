import psutil
import time
import sqlite3
import os
from datetime import datetime, date
import threading
import json
import sys
from pathlib import Path

try:
    import win32gui
    import win32process
    import win32api
except ImportError:
    print("Error: pywin32 not installed")
    print("Install: pip install pywin32")
    sys.exit(1)

class ScreenTimeTracker:
    def __init__(self, db_path=None):
        if db_path is None:
            app_data = Path(os.environ.get('APPDATA', '')) / 'ScreenTimeTracker'
            app_data.mkdir(exist_ok=True)
            db_path = app_data / 'screen_time.db'
        
        self.db_path = str(db_path)
        self.current_app = None
        self.current_session_start = None
        self.running = False
        self.tracker_thread = None
        
        self.system_processes = {
            'svchost.exe', 'services.exe', 'csrss.exe', 'wininit.exe', 
            'winlogon.exe', 'lsass.exe', 'fontdrvhost.exe', 'dwm.exe',
            'msmpeng.exe', 'SearchHost.exe', 'taskhostw.exe', 'ctfmon.exe',
            'System', 'System Idle Process', 'smss.exe', 'Registry',
            'spoolsv.exe', 'MicrosoftEdgeUpdate.exe', 'SecurityHealthService.exe',
            'OneDrive.exe', 'Music.UI.exe', 'Settings.exe', 'ShellExperienceHost.exe',
            'SearchApp.exe', 'RuntimeBroker.exe', 'WindowsTerminal.exe',
            'ApplicationFrameHost.exe', 'StartMenuExperienceHost.exe',
            'TextInputHost.exe', 'LockApp.exe', 'LogonUI.exe',
            'sihost.exe', 'taskhost.exe', 'WUDFHost.exe',
            'win32kbase.sys', 'win32k.sys', 'ntoskrnl.exe',
            'conhost.exe', 'cmd.exe', 'powershell.exe'
        }
        
        self.init_database()
        self.settings = self.load_settings()
        self.app_names_cache = {}
    
    def init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS apps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                category TEXT,
                is_system BOOLEAN DEFAULT 0
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS websites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT UNIQUE NOT NULL,
                category TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS app_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER,
                date DATE NOT NULL,
                total_time INTEGER DEFAULT 0,
                FOREIGN KEY (app_id) REFERENCES apps(id),
                UNIQUE(app_id, date)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS app_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER,
                start_time DATETIME NOT NULL,
                end_time DATETIME,
                duration INTEGER,
                FOREIGN KEY (app_id) REFERENCES apps(id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS website_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                website_id INTEGER,
                date DATE NOT NULL,
                total_time INTEGER DEFAULT 0,
                FOREIGN KEY (website_id) REFERENCES websites(id),
                UNIQUE(website_id, date)
            )
        ''')
        
        for proc in self.system_processes:
            cursor.execute(
                'INSERT OR IGNORE INTO apps (name, is_system) VALUES (?, ?)',
                (proc, 1)
            )
        
        conn.commit()
        conn.close()
    
    def load_settings(self):
        settings_file = Path(os.environ.get('APPDATA', '')) / 'ScreenTimeTracker' / 'settings.json'
        default_settings = {
            'exclude_minimized': True,
            'update_interval': 5,
            'show_notifications': False
        }
        
        if settings_file.exists():
            try:
                with open(settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    return settings
            except:
                pass
        
        return default_settings
    
    def get_active_window_info(self):
        try:
            hwnd = win32gui.GetForegroundWindow()
            if hwnd == 0:
                return None, None, None
            
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == 0:
                return None, None, None
            
            try:
                process = psutil.Process(pid)
                process_name = process.name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return None, None, None
            
            window_title = win32gui.GetWindowText(hwnd)
            
            return process_name, window_title, pid
            
        except Exception as e:
            return None, None, None
    
    def is_system_process(self, process_name):
        if process_name is None:
            return True
        
        for sys_proc in self.system_processes:
            if sys_proc.lower() == process_name.lower():
                return True
        
        try:
            for proc in psutil.process_iter(['name', 'exe']):
                if proc.info['name'] and proc.info['name'].lower() == process_name.lower():
                    exe_path = proc.info['exe']
                    if exe_path:
                        exe_path_lower = exe_path.lower()
                        if ('windows' in exe_path_lower or 
                            'system32' in exe_path_lower or
                            'syswow64' in exe_path_lower):
                            return True
                    break
        except:
            pass
        
        return False
    
    def get_app_name(self, process_name):
        if process_name in self.app_names_cache:
            return self.app_names_cache[process_name]
        
        pretty_names = {
            'chrome.exe': 'Google Chrome',
            'msedge.exe': 'Microsoft Edge',
            'firefox.exe': 'Mozilla Firefox',
            'opera.exe': 'Opera Browser',
            'explorer.exe': 'File Explorer',
            'notepad.exe': 'Notepad',
            'winword.exe': 'Microsoft Word',
            'excel.exe': 'Microsoft Excel',
            'powerpnt.exe': 'Microsoft PowerPoint',
            'outlook.exe': 'Microsoft Outlook',
            'code.exe': 'Visual Studio Code',
            'pycharm64.exe': 'PyCharm',
            'pycharm.exe': 'PyCharm',
            'spotify.exe': 'Spotify',
            'discord.exe': 'Discord',
            'slack.exe': 'Slack',
            'telegram.exe': 'Telegram',
            'whatsapp.exe': 'WhatsApp',
            'zoom.exe': 'Zoom',
            'teams.exe': 'Microsoft Teams',
            'devenv.exe': 'Visual Studio',
            'obs64.exe': 'OBS Studio',
            'vlc.exe': 'VLC Media Player',
            'notion.exe': 'Notion',
            'figma.exe': 'Figma',
            'photoshop.exe': 'Adobe Photoshop',
            'illustrator.exe': 'Adobe Illustrator',
            'premiere.exe': 'Adobe Premiere',
            'python.exe': 'Python',
            'python3.exe': 'Python',
            'steam.exe': 'Steam',
            'epicgameslauncher.exe': 'Epic Games Launcher',
            'battle.net.exe': 'Battle.net',
            'origin.exe': 'Origin',
            'goggalaxy.exe': 'GOG Galaxy',
            'minecraft.exe': 'Minecraft',
            'java.exe': 'Java Application',
            'javaw.exe': 'Java Application',
        }
        
        name = pretty_names.get(process_name, process_name.replace('.exe', ''))
        self.app_names_cache[process_name] = name
        return name
    
    def record_app_session(self, app_name, start_time, end_time):
        if not app_name:
            return
        
        if self.is_system_process(app_name):
            return
        
        display_name = self.get_app_name(app_name)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            'INSERT OR IGNORE INTO apps (name) VALUES (?)',
            (display_name,)
        )
        cursor.execute('SELECT id FROM apps WHERE name = ?', (display_name,))
        app_id = cursor.fetchone()[0]
        
        duration = int((end_time - start_time).total_seconds())
        if duration > 0:
            cursor.execute(
                '''INSERT INTO app_sessions (app_id, start_time, end_time, duration)
                   VALUES (?, ?, ?, ?)''',
                (app_id, start_time.isoformat(), end_time.isoformat(), duration)
            )
            
            date_str = start_time.date().isoformat()
            
            cursor.execute('''
                INSERT INTO app_stats (app_id, date, total_time)
                VALUES (?, ?, ?)
                ON CONFLICT(app_id, date) DO UPDATE SET
                    total_time = total_time + ?
            ''', (app_id, date_str, duration, duration))
        
        conn.commit()
        conn.close()
    
    def update_current_session(self):
        process_name, window_title, pid = self.get_active_window_info()
        
        if not process_name or self.is_system_process(process_name):
            if self.current_app and self.current_session_start:
                self.record_app_session(
                    self.current_app,
                    self.current_session_start,
                    datetime.now()
                )
                self.current_app = None
                self.current_session_start = None
            return
        
        if self.current_app != process_name:
            if self.current_app and self.current_session_start:
                self.record_app_session(
                    self.current_app,
                    self.current_session_start,
                    datetime.now()
                )
            
            self.current_app = process_name
            self.current_session_start = datetime.now()
    
    def tracker_loop(self):
        while self.running:
            try:
                self.update_current_session()
                time.sleep(self.settings.get('update_interval', 5))
            except Exception as e:
                print(f"Error in tracker loop: {e}")
                time.sleep(5)
    
    def start(self):
        if self.running:
            return
        
        self.running = True
        self.tracker_thread = threading.Thread(target=self.tracker_loop, daemon=True)
        self.tracker_thread.start()
        print("Screen Time Tracker started!")
    
    def stop(self):
        self.running = False
        if self.tracker_thread and self.tracker_thread.is_alive():
            self.tracker_thread.join(timeout=2)
        
        if self.current_app and self.current_session_start:
            self.record_app_session(
                self.current_app,
                self.current_session_start,
                datetime.now()
            )
            self.current_app = None
            self.current_session_start = None
        
        print("Screen Time Tracker stopped.")
    
    def get_today_stats(self):
        today = date.today().isoformat()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT a.name, s.total_time 
            FROM app_stats s
            JOIN apps a ON s.app_id = a.id
            WHERE s.date = ? AND a.is_system = 0
            ORDER BY s.total_time DESC
        ''', (today,))
        
        app_stats = cursor.fetchall()
        
        cursor.execute('''
            SELECT w.domain, s.total_time 
            FROM website_stats s
            JOIN websites w ON s.website_id = w.id
            WHERE s.date = ?
            ORDER BY s.total_time DESC
        ''', (today,))
        
        website_stats = cursor.fetchall()
        
        conn.close()
        
        return {
            'apps': app_stats,
            'websites': website_stats,
            'date': today
        }
    
    def get_weekly_stats(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT a.name, s.date, s.total_time
            FROM app_stats s
            JOIN apps a ON s.app_id = a.id
            WHERE s.date >= date('now', '-7 days') AND a.is_system = 0
            ORDER BY s.date DESC, s.total_time DESC
        ''')
        
        daily_stats = cursor.fetchall()
        
        conn.close()
        
        return daily_stats
    
    def get_weekly_summary(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT a.name, SUM(s.total_time) as total
            FROM app_stats s
            JOIN apps a ON s.app_id = a.id
            WHERE s.date >= date('now', '-7 days') AND a.is_system = 0
            GROUP BY a.id
            ORDER BY total DESC
            LIMIT 10
        ''')
        
        top_apps = cursor.fetchall()
        
        conn.close()
        
        return top_apps
    
    def get_system_processes_list(self):
        return list(self.system_processes)
    
    def add_system_process(self, process_name):
        if process_name not in self.system_processes:
            self.system_processes.add(process_name)
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'INSERT OR REPLACE INTO apps (name, is_system) VALUES (?, ?)',
                (process_name, 1)
            )
            conn.commit()
            conn.close()
            
            return True
        return False
    
    def remove_system_process(self, process_name):
        if process_name in self.system_processes:
            self.system_processes.remove(process_name)
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'UPDATE apps SET is_system = 0 WHERE name = ?',
                (process_name,)
            )
            conn.commit()
            conn.close()
            
            return True
        return False


def format_time(seconds):
    minutes = seconds // 60
    if minutes == 0:
        return f"{seconds}s"
    elif minutes < 60:
        return f"{minutes}m"
    else:
        hours = minutes // 60
        minutes = minutes % 60
        if minutes == 0:
            return f"{hours}h"
        else:
            return f"{hours}h {minutes}m"


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Screen Time Tracker for Windows 11')
    parser.add_argument('--show', action='store_true', help='Show today statistics')
    parser.add_argument('--week', action='store_true', help='Show weekly statistics')
    parser.add_argument('--stop', action='store_true', help='Stop the tracker')
    parser.add_argument('--daemon', action='store_true', help='Run in background mode')
    
    args = parser.parse_args()
    
    tracker = ScreenTimeTracker()
    
    if args.stop:
        tracker.stop()
        return
    
    if args.show:
        stats = tracker.get_today_stats()
        print(f"\n=== Statistics for {stats['date']} ===\n")
        
        if stats['apps']:
            print("Applications:")
            for app_name, total_time in stats['apps']:
                print(f"  {app_name}: {format_time(total_time)}")
        else:
            print("Applications: no data")
        
        if stats['websites']:
            print("\nWebsites:")
            for domain, total_time in stats['websites']:
                print(f"  {domain}: {format_time(total_time)}")
        else:
            print("\nWebsites: no data")
        
        return
    
    if args.week:
        weekly_stats = tracker.get_weekly_summary()
        print("\n=== Top Applications This Week ===\n")
        if weekly_stats:
            for app_name, total_time in weekly_stats:
                print(f"  {app_name}: {format_time(total_time)}")
        else:
            print("No data for this week")
        return
    
    if args.daemon:
        try:
            tracker.start()
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            tracker.stop()
        return
    
    print("Screen Time Tracker for Windows 11")
    print("Commands:")
    print("  start - start tracking")
    print("  stop - stop tracking")
    print("  stats - show today statistics")
    print("  week - show weekly statistics")
    print("  system - show system processes")
    print("  add <process> - add process to system list")
    print("  remove <process> - remove process from system list")
    print("  exit - exit")
    
    while True:
        try:
            cmd = input("\n> ").strip().lower()
            
            if cmd == 'start':
                tracker.start()
            elif cmd == 'stop':
                tracker.stop()
            elif cmd == 'stats':
                stats = tracker.get_today_stats()
                print(f"\n=== Statistics for {stats['date']} ===\n")
                if stats['apps']:
                    for app_name, total_time in stats['apps']:
                        print(f"  {app_name}: {format_time(total_time)}")
                else:
                    print("No data")
            elif cmd == 'week':
                weekly_stats = tracker.get_weekly_summary()
                print("\n=== Top Applications This Week ===\n")
                if weekly_stats:
                    for app_name, total_time in weekly_stats:
                        print(f"  {app_name}: {format_time(total_time)}")
                else:
                    print("No data for this week")
            elif cmd == 'system':
                processes = tracker.get_system_processes_list()
                print("\nSystem Processes:")
                for proc in sorted(processes):
                    print(f"  {proc}")
            elif cmd.startswith('add '):
                proc_name = cmd[4:].strip()
                if tracker.add_system_process(proc_name):
                    print(f"Added process: {proc_name}")
                else:
                    print("Process already in list")
            elif cmd.startswith('remove '):
                proc_name = cmd[7:].strip()
                if tracker.remove_system_process(proc_name):
                    print(f"Removed process: {proc_name}")
                else:
                    print("Process not found in list")
            elif cmd == 'exit':
                if tracker.running:
                    tracker.stop()
                break
            else:
                print("Unknown command")
        except KeyboardInterrupt:
            if tracker.running:
                tracker.stop()
            break
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    main()
