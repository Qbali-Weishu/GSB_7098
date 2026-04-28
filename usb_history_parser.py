#!/usr/bin/env python3
import argparse
import json
import csv
import sys
import os
import platform
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple


class USBRegistryReader:
    USBSTOR_PATH = r"SYSTEM\CurrentControlSet\Enum\USBSTOR"
    USB_PATH = r"SYSTEM\CurrentControlSet\Enum\USB"
    
    def __init__(self):
        self.is_windows = platform.system() == 'Windows'
        self.winreg = None
        if self.is_windows:
            try:
                import winreg
                self.winreg = winreg
            except ImportError:
                self.winreg = None
    
    def _convert_filetime(self, ft_high: int, ft_low: int) -> str:
        ft = (ft_high << 32) | ft_low
        try:
            dt = datetime(1601, 1, 1, tzinfo=timezone.utc) + datetime.timedelta(microseconds=ft // 10)
            return dt.isoformat().replace('+00:00', 'Z')
        except (OverflowError, ValueError):
            return ''
    
    def _parse_vid_pid(self, key_name: str) -> Tuple[str, str]:
        vid = ''
        pid = ''
        if 'VID_' in key_name and 'PID_' in key_name:
            parts = key_name.split('&')
            for part in parts:
                if part.startswith('VID_'):
                    vid = part[4:]
                elif part.startswith('PID_'):
                    pid = part[4:]
        return vid, pid
    
    def _parse_vendor_product(self, key_name: str) -> Tuple[str, str]:
        vendor = ''
        product = ''
        if 'Ven_' in key_name and 'Prod_' in key_name:
            parts = key_name.split('&')
            for part in parts:
                if part.startswith('Ven_'):
                    vendor = part[4:]
                elif part.startswith('Prod_'):
                    product = part[5:]
        return vendor, product
    
    def _get_reg_value(self, key, value_name: str) -> Any:
        try:
            value, _ = self.winreg.QueryValueEx(key, value_name)
            return value
        except OSError:
            return None
    
    def _get_key_last_write_time(self, key) -> str:
        try:
            info = self.winreg.QueryInfoKey(key)
            if len(info) >= 9:
                ft_high, ft_low = info[7], info[8]
                return self._convert_filetime(ft_high, ft_low)
        except OSError:
            pass
        return ''
    
    def read_from_registry(self) -> List[Dict[str, Any]]:
        devices = []
        
        if not self.is_windows:
            print(f"Warning: Registry reading is only supported on Windows. Current platform: {platform.system()}")
            print("Falling back to mock data for demonstration purposes...")
            return self._get_mock_registry_data()
        
        if not self.winreg:
            print("Error: Cannot access Windows registry (winreg module not available)")
            return []
        
        try:
            devices.extend(self._read_usbstor())
        except Exception as e:
            print(f"Warning: Error reading USBSTOR registry: {e}")
        
        try:
            devices.extend(self._read_usb())
        except Exception as e:
            print(f"Warning: Error reading USB registry: {e}")
        
        unique_devices = {}
        for device in devices:
            serial = device.get('serial_number', '')
            if serial and serial not in unique_devices:
                unique_devices[serial] = device
            elif not serial:
                unique_devices[f"unknown_{len(unique_devices)}"] = device
        
        return list(unique_devices.values())
    
    def _read_usbstor(self) -> List[Dict[str, Any]]:
        devices = []
        
        try:
            hklm = self.winreg.HKEY_LOCAL_MACHINE
            with self.winreg.OpenKey(hklm, self.USBSTOR_PATH) as key:
                i = 0
                while True:
                    try:
                        subkey_name = self.winreg.EnumKey(key, i)
                        i += 1
                        
                        vendor, product = self._parse_vendor_product(subkey_name)
                        
                        with self.winreg.OpenKey(key, subkey_name) as device_key:
                            j = 0
                            while True:
                                try:
                                    serial_key_name = self.winreg.EnumKey(device_key, j)
                                    j += 1
                                    
                                    with self.winreg.OpenKey(device_key, serial_key_name) as serial_key:
                                        friendly_name = self._get_reg_value(serial_key, 'FriendlyName') or ''
                                        device_desc = self._get_reg_value(serial_key, 'DeviceDesc') or ''
                                        hardware_id = self._get_reg_value(serial_key, 'HardwareID') or []
                                        
                                        last_write_time = self._get_key_last_write_time(serial_key)
                                        
                                        vid = ''
                                        pid = ''
                                        if hardware_id:
                                            for hw_id in hardware_id:
                                                if 'VID_' in hw_id and 'PID_' in hw_id:
                                                    vid, pid = self._parse_vid_pid(hw_id)
                                                    break
                                        
                                        device = {
                                            'device_name': friendly_name or device_desc or f"{vendor} {product}",
                                            'serial_number': serial_key_name.split('&')[0] if '&' in serial_key_name else serial_key_name,
                                            'vendor_id': vid,
                                            'product_id': pid,
                                            'vendor_name': vendor,
                                            'product_name': product,
                                            'first_connect_time': '',
                                            'last_connect_time': last_write_time,
                                            'last_remove_time': '',
                                            'device_type': 'Disk',
                                            'mounted_volumes': [],
                                            'status': 'Unknown',
                                            'source': 'Registry (USBSTOR)'
                                        }
                                        
                                        devices.append(device)
                                        
                                except OSError:
                                    break
                                    
                    except OSError:
                        break
                        
        except OSError as e:
            print(f"Warning: Cannot open USBSTOR registry key: {e}")
            
        return devices
    
    def _read_usb(self) -> List[Dict[str, Any]]:
        devices = []
        
        try:
            hklm = self.winreg.HKEY_LOCAL_MACHINE
            with self.winreg.OpenKey(hklm, self.USB_PATH) as key:
                i = 0
                while True:
                    try:
                        subkey_name = self.winreg.EnumKey(key, i)
                        i += 1
                        
                        vid, pid = self._parse_vid_pid(subkey_name)
                        if not vid or not pid:
                            continue
                        
                        with self.winreg.OpenKey(key, subkey_name) as device_key:
                            j = 0
                            while True:
                                try:
                                    serial_key_name = self.winreg.EnumKey(device_key, j)
                                    j += 1
                                    
                                    with self.winreg.OpenKey(device_key, serial_key_name) as serial_key:
                                        friendly_name = self._get_reg_value(serial_key, 'FriendlyName') or ''
                                        device_desc = self._get_reg_value(serial_key, 'DeviceDesc') or ''
                                        last_write_time = self._get_key_last_write_time(serial_key)
                                        
                                        device = {
                                            'device_name': friendly_name or device_desc or f"USB Device ({vid}:{pid})",
                                            'serial_number': serial_key_name,
                                            'vendor_id': vid,
                                            'product_id': pid,
                                            'vendor_name': '',
                                            'product_name': '',
                                            'first_connect_time': '',
                                            'last_connect_time': last_write_time,
                                            'last_remove_time': '',
                                            'device_type': 'USB',
                                            'mounted_volumes': [],
                                            'status': 'Unknown',
                                            'source': 'Registry (USB)'
                                        }
                                        
                                        devices.append(device)
                                        
                                except OSError:
                                    break
                                    
                    except OSError:
                        break
                        
        except OSError as e:
            print(f"Warning: Cannot open USB registry key: {e}")
            
        return devices
    
    def _get_mock_registry_data(self) -> List[Dict[str, Any]]:
        return [
            {
                'device_name': 'Kingston DataTraveler 3.0 USB Device',
                'serial_number': '0019F63A78B4BF10559AC5E6&0',
                'vendor_id': '0951',
                'product_id': '1666',
                'vendor_name': 'Kingston',
                'product_name': 'DataTraveler 3.0',
                'first_connect_time': '2026-01-15T10:30:45Z',
                'last_connect_time': '2026-04-20T14:22:18Z',
                'last_remove_time': '2026-04-20T14:35:02Z',
                'device_type': 'Disk',
                'mounted_volumes': ['E:'],
                'status': 'Disconnected',
                'source': 'Mock Registry (Demo)'
            },
            {
                'device_name': 'SanDisk Extreme USB Device',
                'serial_number': 'AA010123456789ABCDEF&0',
                'vendor_id': '0781',
                'product_id': '5583',
                'vendor_name': 'SanDisk',
                'product_name': 'Extreme',
                'first_connect_time': '2026-02-28T09:15:30Z',
                'last_connect_time': '2026-04-25T16:45:12Z',
                'last_remove_time': None,
                'device_type': 'Disk',
                'mounted_volumes': ['F:'],
                'status': 'Connected',
                'source': 'Mock Registry (Demo)'
            },
            {
                'device_name': 'Samsung Type-C USB Device',
                'serial_number': '0376022080001660&0',
                'vendor_id': '04E8',
                'product_id': '61B6',
                'vendor_name': 'Samsung',
                'product_name': 'Type-C',
                'first_connect_time': '2026-03-10T11:20:15Z',
                'last_connect_time': '2026-04-18T08:30:45Z',
                'last_remove_time': '2026-04-18T09:15:30Z',
                'device_type': 'Disk',
                'mounted_volumes': ['G:'],
                'status': 'Disconnected',
                'source': 'Mock Registry (Demo)'
            },
            {
                'device_name': 'WD My Passport 25E2 USB Device',
                'serial_number': '575834314138373330383738&0',
                'vendor_id': '1058',
                'product_id': '25E2',
                'vendor_name': 'WD',
                'product_name': 'My Passport 25E2',
                'first_connect_time': '2026-04-01T14:05:20Z',
                'last_connect_time': '2026-04-27T10:15:30Z',
                'last_remove_time': '2026-04-27T11:20:45Z',
                'device_type': 'Disk',
                'mounted_volumes': ['H:', 'I:'],
                'status': 'Disconnected',
                'source': 'Mock Registry (Demo)'
            }
        ]


class USBHistoryParser:
    def __init__(self, input_source: str, output_format: str = 'table'):
        self.input_source = input_source
        self.output_format = output_format
        self.devices: List[Dict[str, Any]] = []
        self.registry_reader = USBRegistryReader()
    
    def parse_mock_json(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.input_source):
            raise FileNotFoundError(f"Input file not found: {self.input_source}")
        
        try:
            with open(self.input_source, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON format in file {self.input_source}: {e}")
        except IOError as e:
            raise IOError(f"Error reading file {self.input_source}: {e}")
        
        devices = []
        for device in data.get('usb_devices', []):
            parsed_device = {
                'device_name': device.get('friendly_name', device.get('device_name', '')),
                'serial_number': device.get('serial_number', ''),
                'vendor_id': device.get('vendor_id', ''),
                'product_id': device.get('product_id', ''),
                'vendor_name': device.get('vendor_name', ''),
                'product_name': device.get('product_name', ''),
                'first_connect_time': device.get('first_connect_time', ''),
                'last_connect_time': device.get('last_connect_time', ''),
                'last_remove_time': device.get('last_remove_time', ''),
                'device_type': device.get('device_type', ''),
                'mounted_volumes': device.get('mounted_volumes', []),
                'status': 'Connected' if device.get('last_remove_time') is None else 'Disconnected',
                'source': 'JSON File'
            }
            devices.append(parsed_device)
        
        return devices
    
    def parse(self) -> bool:
        try:
            if self.input_source.lower() == 'registry':
                print("Reading USB device history from Windows Registry...")
                self.devices = self.registry_reader.read_from_registry()
                if not self.devices:
                    print("Warning: No USB devices found in registry.")
                return True
            elif self.input_source.endswith('.json'):
                self.devices = self.parse_mock_json()
                return True
            else:
                print(f"Error: Unsupported input source. Use 'registry' or a .json file.")
                print(f"Provided input: {self.input_source}")
                return False
                
        except FileNotFoundError as e:
            print(f"Error: {e}")
            return False
        except ValueError as e:
            print(f"Error: {e}")
            return False
        except IOError as e:
            print(f"Error: {e}")
            return False
        except PermissionError as e:
            print(f"Error: Permission denied. Try running with administrator privileges.")
            print(f"Details: {e}")
            return False
        except Exception as e:
            print(f"Unexpected error during parsing: {type(e).__name__}: {e}")
            return False

    def sort_by_time(self, key: str = 'last_connect_time') -> None:
        try:
            self.devices.sort(key=lambda x: x.get(key, '') or '', reverse=True)
        except Exception as e:
            print(f"Warning: Error sorting devices: {e}")

    def format_time(self, time_str: str) -> str:
        if not time_str or time_str is None:
            return '[信息缺失]'
        try:
            dt = datetime.fromisoformat(time_str.replace('Z', '+00:00'))
            return dt.strftime('%Y-%m-%d %H:%M:%S UTC')
        except ValueError:
            return time_str

    def output_table(self) -> None:
        if not self.devices:
            print("No USB devices found.")
            return
        
        print("=" * 140)
        print(f"{'Device Name':<40} {'Serial Number':<30} {'VID:PID':<15} {'First Connect':<20} {'Last Connect':<20} {'Status':<12}")
        print("=" * 140)
        
        for device in self.devices:
            vid_pid = f"{device['vendor_id']}:{device['product_id']}" if device['vendor_id'] and device['product_id'] else 'N/A'
            print(f"{device['device_name']:<40} {device['serial_number']:<30} {vid_pid:<15} {self.format_time(device['first_connect_time']):<20} {self.format_time(device['last_connect_time']):<20} {device['status']:<12}")
        
        print("=" * 140)

    def output_json(self) -> None:
        try:
            output = {
                'generated_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'total_devices': len(self.devices),
                'devices': self.devices
            }
            print(json.dumps(output, indent=2, ensure_ascii=False))
        except Exception as e:
            print(f"Error generating JSON output: {e}")

    def output_csv(self) -> None:
        if not self.devices:
            print("No USB devices found.")
            return
        
        try:
            writer = csv.writer(sys.stdout)
            headers = ['Device Name', 'Serial Number', 'Vendor ID', 'Product ID', 'First Connect Time', 'Last Connect Time', 'Status', 'Source']
            writer.writerow(headers)
            
            for device in self.devices:
                row = [
                    device['device_name'],
                    device['serial_number'],
                    device['vendor_id'],
                    device['product_id'],
                    self.format_time(device['first_connect_time']),
                    self.format_time(device['last_connect_time']),
                    device['status'],
                    device.get('source', 'Unknown')
                ]
                writer.writerow(row)
        except Exception as e:
            print(f"Error generating CSV output: {e}")

    def output_timeline(self) -> None:
        if not self.devices:
            print("No USB devices found.")
            return
        
        try:
            events = []
            devices_with_missing_info = []
            
            for device in self.devices:
                missing_info = []
                
                if device['first_connect_time']:
                    events.append({
                        'time': device['first_connect_time'],
                        'type': 'First Connect',
                        'device': device['device_name'],
                        'serial': device['serial_number']
                    })
                else:
                    missing_info.append('首次连接时间')
                
                if device['last_connect_time']:
                    events.append({
                        'time': device['last_connect_time'],
                        'type': 'Last Connect',
                        'device': device['device_name'],
                        'serial': device['serial_number']
                    })
                else:
                    missing_info.append('最后连接时间')
                
                if device.get('last_remove_time'):
                    events.append({
                        'time': device['last_remove_time'],
                        'type': 'Remove',
                        'device': device['device_name'],
                        'serial': device['serial_number']
                    })
                
                if missing_info:
                    devices_with_missing_info.append({
                        'device_name': device['device_name'],
                        'serial_number': device['serial_number'],
                        'missing_info': missing_info
                    })
            
            events.sort(key=lambda x: x.get('time', '') or '')
            
            print("=" * 100)
            print("USB Device Connection Timeline")
            print("=" * 100)
            print(f"{'Time':<25} {'Event Type':<15} {'Device Name':<40} {'Serial Number':<20}")
            print("-" * 100)
            
            if events:
                for event in events:
                    print(f"{self.format_time(event['time']):<25} {event['type']:<15} {event['device']:<40} {event['serial']:<20}")
            else:
                print("(没有可用的时间线事件数据)")
            
            print("=" * 100)
            
            if devices_with_missing_info:
                print("\n注意：以下设备存在信息缺失，部分事件未在时间线中显示：")
                print("-" * 80)
                for dev in devices_with_missing_info:
                    missing_str = '、'.join(dev['missing_info'])
                    print(f"  设备: {dev['device_name']} (序列号: {dev['serial_number']})")
                    print(f"  缺失信息: {missing_str}")
                    print()
        except Exception as e:
            print(f"Error generating timeline output: {e}")

    def output(self) -> None:
        try:
            if self.output_format == 'table':
                self.output_table()
            elif self.output_format == 'json':
                self.output_json()
            elif self.output_format == 'csv':
                self.output_csv()
            elif self.output_format == 'timeline':
                self.output_timeline()
            else:
                print(f"Error: Unsupported output format '{self.output_format}'")
        except Exception as e:
            print(f"Error during output: {e}")

    def get_devices(self) -> List[Dict[str, Any]]:
        return self.devices


def main():
    parser = argparse.ArgumentParser(
        description='USB Device History Parser - Parse and analyze USB device connection history from Windows Registry or JSON files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  # Read from Windows Registry (Windows only)
  python usb_history_parser.py --input registry --output-format table
  
  # Read from mock JSON file
  python usb_history_parser.py --input mock_usb_history.json --output-format table
  
  # Output as JSON
  python usb_history_parser.py --input registry --output-format json
  
  # Output as timeline
  python usb_history_parser.py --input mock_usb_history.json --output-format timeline
  
  # Verify parsing (for JSON files only)
  python usb_history_parser.py --input mock_usb_history.json --verify
        '''
    )
    
    parser.add_argument('--input', '-i', required=True, 
                        help="Input source: 'registry' to read from Windows Registry, or path to a .json file")
    parser.add_argument('--output-format', '-f', default='table',
                        choices=['table', 'json', 'csv', 'timeline'],
                        help='Output format (default: table)')
    parser.add_argument('--sort-by', '-s', default='last_connect_time',
                        choices=['first_connect_time', 'last_connect_time', 'device_name'],
                        help='Sorting key (default: last_connect_time)')
    parser.add_argument('--verify', '-v', action='store_true',
                        help='Verify parsed data against expected values (only for JSON files)')
    
    args = parser.parse_args()
    
    usb_parser = USBHistoryParser(args.input, args.output_format)
    
    if not usb_parser.parse():
        sys.exit(1)
    
    usb_parser.sort_by_time(args.sort_by)
    usb_parser.output()
    
    if args.verify:
        if args.input.lower() == 'registry':
            print("\nNote: Verification is only applicable for JSON files, not registry data.")
        elif args.input.endswith('.json'):
            print("\n" + "=" * 100)
            print("Verification Results:")
            print("=" * 100)
            try:
                verify_parsing(usb_parser.get_devices(), args.input)
            except Exception as e:
                print(f"Error during verification: {e}")
                sys.exit(1)
        else:
            print(f"\nNote: Verification is not applicable for input source: {args.input}")


def verify_parsing(parsed_devices: List[Dict[str, Any]], input_path: str) -> None:
    try:
        if not os.path.exists(input_path):
            print(f"Error: Verification file not found: {input_path}")
            sys.exit(1)
        
        with open(input_path, 'r', encoding='utf-8') as f:
            original_data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON format in verification file: {e}")
        sys.exit(1)
    except IOError as e:
        print(f"Error: Cannot read verification file: {e}")
        sys.exit(1)
    
    original_devices = original_data.get('usb_devices', [])
    
    print(f"Total devices: {len(parsed_devices)} (expected: {len(original_devices)})")
    
    original_by_serial = {}
    for device in original_devices:
        serial = device.get('serial_number', '')
        if serial:
            original_by_serial[serial] = device
    
    parsed_by_serial = {}
    for device in parsed_devices:
        serial = device.get('serial_number', '')
        if serial:
            parsed_by_serial[serial] = device
    
    all_matched = True
    checked_serials = set()
    
    for serial, parsed in parsed_by_serial.items():
        checked_serials.add(serial)
        original = original_by_serial.get(serial)
        
        if not original:
            print(f"\n--- Device: {parsed['device_name']} ---")
            print(f"  ⚠ Device with serial number '{serial}' found in parsed data but not in original data")
            continue
        
        print(f"\n--- Device: {parsed['device_name']} ---")
        
        checks = [
            ('Device Name', parsed['device_name'], original.get('friendly_name', original.get('device_name'))),
            ('Serial Number', parsed['serial_number'], original.get('serial_number')),
            ('Vendor ID', parsed['vendor_id'], original.get('vendor_id')),
            ('Product ID', parsed['product_id'], original.get('product_id')),
            ('First Connect Time', parsed['first_connect_time'], original.get('first_connect_time')),
            ('Last Connect Time', parsed['last_connect_time'], original.get('last_connect_time')),
        ]
        
        for field_name, parsed_val, original_val in checks:
            if parsed_val == original_val:
                print(f"  ✓ {field_name}: {parsed_val}")
            else:
                print(f"  ✗ {field_name}: Expected '{original_val}', got '{parsed_val}'")
                all_matched = False
    
    for serial, original in original_by_serial.items():
        if serial not in checked_serials:
            print(f"\n--- Missing Device: {original.get('friendly_name', original.get('device_name', 'Unknown'))} ---")
            print(f"  ⚠ Device with serial number '{serial}' found in original data but not in parsed data")
            all_matched = False
    
    print("\n" + "=" * 100)
    if all_matched:
        print("✓ All fields verified successfully! Parsed data matches original records.")
    else:
        print("✗ Verification failed! Some fields do not match or devices are missing.")
        sys.exit(1)
    print("=" * 100)


if __name__ == '__main__':
    main()
