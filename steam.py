import os
import re
import requests
import winreg
import time
import ctypes

from colorama import init, Fore, Style


class SteamDownloadMonitor:
    """Класс для мониторинга загрузок игр в Steam."""
    
    def __init__(self):
        """Инициализация монитора загрузок Steam."""
        init(autoreset=True)
        self.steam_path = None
        self.log_file_path = None
    
    def get_steam_path_from_registry(self):
        """Получает путь установки Steam из реестра Windows."""
        try:
            registry_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam")
            steam_path, _ = winreg.QueryValueEx(registry_key, "SteamPath")
            return steam_path
        except WindowsError:
            return None
    
    def get_game_name_from_steam_api(self, appid):
        """Получает название игры по AppID через Steam API."""
        try:
            url = f'https://store.steampowered.com/api/appdetails?appids={appid}'
            response = requests.get(url, timeout=5)
            data = response.json()
            
            if data.get(str(appid), {}).get('success'):
                return data[str(appid)]['data']['name']
        except Exception as e:
            print(f"{Fore.RED}Не удалось получить имя игры для AppID {appid} через API: {e}{Style.RESET_ALL}")
        return None
    
    def check_if_download_completed(self):
        """Проверяет, завершена ли загрузка игры по наличию commit в логе."""
        try:
            with open(self.log_file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                recent_lines = lines[-50:] if len(lines) > 50 else lines
                for line in reversed(recent_lines):
                    if "starting commit" in line.lower():
                        if " to " in line.lower():
                            to_match = re.search(r' to ["\']([^"\']+)["\']', line, re.IGNORECASE)
                            if to_match:
                                to_path = to_match.group(1)
                                if "\\common\\" in to_path or "/common/" in to_path or "\\common" in to_path or "/common" in to_path:
                                    match = re.search(r"AppID (\d+) starting commit", line, re.IGNORECASE)
                                    if match:
                                        return True, match.group(1)
        except FileNotFoundError:
            print(f"{Fore.RED}Не удалось найти лог файл: {self.log_file_path}{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}Ошибка при чтении лога: {e}{Style.RESET_ALL}")
        return False, None
    
    def get_active_download_appid(self):
        """Получает AppID активной загрузки из лога."""
        try:
            with open(self.log_file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                
                last_rate_line_index = -1
                for i, line in enumerate(reversed(lines)):
                    if "Current download rate" in line:
                        last_rate_line_index = len(lines) - i - 1
                        break
                
                if last_rate_line_index >= 0:
                    context_start = max(0, last_rate_line_index - 100)
                    for prev_line in reversed(lines[context_start:last_rate_line_index + 1]):
                        if "AppID" in prev_line and ("update started" in prev_line.lower() or 
                                                       "downloading" in prev_line.lower() or
                                                       "update changed" in prev_line.lower() or
                                                       "app update changed" in prev_line.lower()):
                            match = re.search(r"AppID (\d+)", prev_line)
                            if match:
                                return match.group(1)
                
                for line in reversed(lines):
                    if "update started" in line.lower():
                        match = re.search(r"AppID (\d+)", line)
                        if match:
                            return match.group(1)
                
                for i, line in enumerate(reversed(lines)):
                    if "downloading" in line.lower() and "chunks for depot" in line.lower():
                        line_index = len(lines) - i - 1
                        for prev_line in reversed(lines[max(0, line_index-20):line_index]):
                            match = re.search(r"AppID (\d+)", prev_line)
                            if match:
                                return match.group(1)
        except FileNotFoundError:
            print(f"{Fore.RED}Не удалось найти лог файл: {self.log_file_path}{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}Ошибка при чтении лога: {e}{Style.RESET_ALL}")
        return None
    
    def get_download_speed_from_log(self):
        """Получает последнюю скорость загрузки из лога."""
        try:
            with open(self.log_file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                for line in reversed(lines):
                    match = re.search(r"Current download rate: (\d+(?:\.\d+)?)\s*(Mbps|MB/s|KB/s)", line, re.IGNORECASE)
                    if match:
                        return f"{match.group(1)} {match.group(2)}"
        except FileNotFoundError:
            print(f"{Fore.RED}Не удалось найти лог файл: {self.log_file_path}{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}Ошибка при чтении лога: {e}{Style.RESET_ALL}")
        return None
    
    def is_download_updating(self, appid):
        """Проверяет статус загрузки через реестр Windows."""
        try:
            registry_path = f"Software\\Valve\\Steam\\Apps\\{appid}"
            registry_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry_path)
            updating_value, _ = winreg.QueryValueEx(registry_key, "Updating")
            winreg.CloseKey(registry_key)
            return updating_value == 1
        except WindowsError:
            return False
        except Exception as e:
            print(f"{Fore.RED}Ошибка при чтении реестра для AppID {appid}: {e}{Style.RESET_ALL}")
            return False
    
    def print_check_header(self, iteration, elapsed_minutes):
        """Выводит заголовок проверки."""
        print(f"\n{Fore.MAGENTA}{Style.BRIGHT}{'='*60}")
        print(f"{Fore.MAGENTA}{Style.BRIGHT}Проверка #{iteration} {Fore.WHITE}(прошло {Fore.YELLOW}{elapsed_minutes} {Fore.WHITE}минут)")
        print(f"{Fore.MAGENTA}{Style.BRIGHT}{'='*60}{Style.RESET_ALL}")
    
    def print_completed_download(self, commit_appid):
        """Выводит информацию о завершенной загрузке."""
        game_name = self.get_game_name_from_steam_api(commit_appid)
        if game_name:
            print(f"{Fore.GREEN}{Style.BRIGHT}✓ {Fore.WHITE}Последняя игра {Fore.CYAN}{Style.BRIGHT}{game_name}{Fore.WHITE} была успешно загружена.")
            print(f"{Fore.GREEN}Активных загрузок нет.{Style.RESET_ALL}")
        else:
            print(f"{Fore.GREEN}{Style.BRIGHT}✓ {Fore.WHITE}Последняя игра {Fore.CYAN}(AppID: {commit_appid}){Fore.WHITE} была успешно загружена.")
            print(f"{Fore.GREEN}Активных загрузок нет.{Style.RESET_ALL}")
    
    def print_active_download(self, active_appid):
        """Выводит информацию об активной загрузке."""
        game_name = self.get_game_name_from_steam_api(active_appid)
        
        print(f"{Fore.CYAN}{Style.BRIGHT}Игра:{Style.RESET_ALL} ", end="")
        if game_name:
            print(f"{Fore.YELLOW}{Style.BRIGHT}{game_name}{Style.RESET_ALL} {Fore.WHITE}(AppID: {Fore.CYAN}{active_appid}{Fore.WHITE})")
        else:
            print(f"{Fore.YELLOW}AppID {Fore.CYAN}{active_appid}{Fore.WHITE} {Fore.RED}(название не получено){Style.RESET_ALL}")
        
        is_updating = self.is_download_updating(active_appid)
        
        if is_updating:
            download_speed = self.get_download_speed_from_log()
            print(f"{Fore.CYAN}Статус:{Style.RESET_ALL} {Fore.GREEN}{Style.BRIGHT}● Загрузка идет{Style.RESET_ALL}", end="")
            if download_speed:
                speed_color = Fore.GREEN
                if "KB/s" in download_speed:
                    speed_color = Fore.YELLOW
                elif "MB/s" in download_speed:
                    speed_color = Fore.GREEN
                print(f" {Fore.WHITE}| {Fore.CYAN}Скорость: {speed_color}{Style.BRIGHT}{download_speed}{Style.RESET_ALL}")
            else:
                print(f" {Fore.WHITE}| {Fore.YELLOW}Скорость не найдена в логе{Style.RESET_ALL}")
        else:
            print(f"{Fore.CYAN}Статус:{Style.RESET_ALL} {Fore.YELLOW}{Style.BRIGHT}⏸ Загрузка приостановлена{Style.RESET_ALL}")
    
    def initialize(self):
        """Инициализирует монитор: получает путь Steam и проверяет лог файл."""
        self.steam_path = self.get_steam_path_from_registry()
        if not self.steam_path:
            print(f"{Fore.RED}Не удалось найти путь установки Steam в реестре.{Style.RESET_ALL}")
            return False
        
        print(f"{Fore.CYAN}Путь установки Steam: {Fore.WHITE}{self.steam_path}")
        
        self.log_file_path = os.path.join(self.steam_path, 'logs', 'content_log.txt')
        
        if not os.path.exists(self.log_file_path):
            print(f"{Fore.RED}Лог файл не найден: {Fore.WHITE}{self.log_file_path}{Style.RESET_ALL}")
            return False
        
        return True
    
    def run_monitoring_cycle(self, iteration, elapsed_minutes):
        """Выполняет один цикл мониторинга."""
        self.print_check_header(iteration, elapsed_minutes)
        
        is_completed, commit_appid = self.check_if_download_completed()
        
        if is_completed:
            self.print_completed_download(commit_appid)
        else:
            active_appid = self.get_active_download_appid()
            
            if active_appid:
                self.print_active_download(active_appid)
            else:
                print(f"{Fore.YELLOW}Активных загрузок не обнаружено.{Style.RESET_ALL}")
    
    def run(self, duration_minutes=5):
        """Запускает мониторинг загрузок на указанное время."""
        if not self.initialize():
            return
        
        iteration = 0
        start_time = time.time()
        duration_seconds = duration_minutes * 60
        
        while True:
            elapsed_seconds = time.time() - start_time
            if elapsed_seconds >= duration_seconds:
                iteration += 1
                elapsed_minutes = int(elapsed_seconds / 60)
                self.run_monitoring_cycle(iteration, elapsed_minutes)
                break
            
            iteration += 1
            elapsed_minutes = int(elapsed_seconds / 60)
            self.run_monitoring_cycle(iteration, elapsed_minutes)
            
            print(f"\n{Fore.BLUE}Следующая проверка будет через 1 минуту...{Style.RESET_ALL}")
            time.sleep(60)

        print(f"\n{Fore.MAGENTA}{Style.BRIGHT}{'='*60}")
        print(f"{Fore.MAGENTA}{Style.BRIGHT}{duration_minutes} минут прошло.")
        print(f"{Fore.MAGENTA}{Style.BRIGHT}{'='*60}{Style.RESET_ALL}")
        
        response = input(f"\n{Fore.YELLOW}Хотите продолжить мониторинг? (y/n): {Style.RESET_ALL}")
        if response.lower() != 'y':
            print(f"\n{Fore.GREEN}Мониторинг завершён.{Style.RESET_ALL}")
            return
        
        print(f"{Fore.CYAN}Продолжаем мониторинг...{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Для остановки нажмите {Fore.WHITE}{Style.BRIGHT}Ctrl + C{Style.RESET_ALL}{Fore.YELLOW}.{Style.RESET_ALL}\n")
        
        try:
            while True:
                iteration += 1
                elapsed_minutes = iteration
                self.run_monitoring_cycle(iteration, elapsed_minutes)
                print(f"\n{Fore.BLUE}Следующая проверка будет через 1 минуту...{Style.RESET_ALL}")
                time.sleep(60)
        except KeyboardInterrupt:
            print(f"\n\n{Fore.MAGENTA}{Style.BRIGHT}{'='*60}")
            print(f"{Fore.MAGENTA}{Style.BRIGHT}Мониторинг остановлен пользователем.")
            print(f"{Fore.MAGENTA}{Style.BRIGHT}{'='*60}{Style.RESET_ALL}")


def check_admin_rights():
    """Проверяет права администратора и запрашивает перезапуск при необходимости."""
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print(f"{Fore.RED}{Style.BRIGHT}Этот скрипт должен быть запущен от имени администратора.{Style.RESET_ALL}")
        response = input(f"{Fore.YELLOW}Хотите перезапустить скрипт с правами администратора? (y/n): {Style.RESET_ALL}")
        if response.lower() == 'y':
            ctypes.windll.shell32.ShellExecuteW(None, "runas", "python", " ".join([os.path.abspath(__file__)]), None, 1)
        else:
            print(f"{Fore.RED}Скрипт завершён.{Style.RESET_ALL}")
        return False
    return True


if __name__ == "__main__":
    init(autoreset=True)
    if check_admin_rights():
        monitor = SteamDownloadMonitor()
        monitor.run()
