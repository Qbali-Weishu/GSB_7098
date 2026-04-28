#!/usr/bin/env python3
import argparse
import json
import csv
import sys
from datetime import datetime
from typing import List, Dict, Any, Optional


class USBHistoryParser:
    def __init__(self, input_path: str, output_format: str = 'table'):
        self.input_path = input_path
        self.output_format = output_format
        self.devices: List[Dict[str, Any]] = []

    def parse_mock_json(self) -> List[Dict[str, Any]]:
        with open(self.input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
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
                'status': 'Connected' if device.get('last_remove_time') is None else 'Disconnected'
            }
            devices.append(parsed_device)
        
        return devices

    def parse(self) -> bool:
        try:
            if self.input_path.endswith('.json'):
                self.devices = self.parse_mock_json()
            else:
                print(f"Error: Unsupported file format for {self.input_path}")
                return False
            
            return True
        except Exception as e:
            print(f"Error parsing file: {e}")
            return False

    def sort_by_time(self, key: str = 'last_connect_time') -> None:
        self.devices.sort(key=lambda x: x.get(key, ''), reverse=True)

    def format_time(self, time_str: str) -> str:
        if not time_str:
            return 'N/A'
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
        output = {
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'total_devices': len(self.devices),
            'devices': self.devices
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))

    def output_csv(self) -> None:
        if not self.devices:
            print("No USB devices found.")
            return
        
        writer = csv.writer(sys.stdout)
        headers = ['Device Name', 'Serial Number', 'Vendor ID', 'Product ID', 'First Connect Time', 'Last Connect Time', 'Status']
        writer.writerow(headers)
        
        for device in self.devices:
            row = [
                device['device_name'],
                device['serial_number'],
                device['vendor_id'],
                device['product_id'],
                self.format_time(device['first_connect_time']),
                self.format_time(device['last_connect_time']),
                device['status']
            ]
            writer.writerow(row)

    def output_timeline(self) -> None:
        if not self.devices:
            print("No USB devices found.")
            return
        
        events = []
        for device in self.devices:
            if device['first_connect_time']:
                events.append({
                    'time': device['first_connect_time'],
                    'type': 'First Connect',
                    'device': device['device_name'],
                    'serial': device['serial_number']
                })
            
            if device['last_connect_time']:
                events.append({
                    'time': device['last_connect_time'],
                    'type': 'Last Connect',
                    'device': device['device_name'],
                    'serial': device['serial_number']
                })
            
            if device['last_remove_time']:
                events.append({
                    'time': device['last_remove_time'],
                    'type': 'Remove',
                    'device': device['device_name'],
                    'serial': device['serial_number']
                })
        
        events.sort(key=lambda x: x['time'])
        
        print("=" * 100)
        print("USB Device Connection Timeline")
        print("=" * 100)
        print(f"{'Time':<25} {'Event Type':<15} {'Device Name':<40} {'Serial Number':<20}")
        print("-" * 100)
        
        for event in events:
            print(f"{self.format_time(event['time']):<25} {event['type']:<15} {event['device']:<40} {event['serial']:<20}")
        
        print("=" * 100)

    def output(self) -> None:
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

    def get_devices(self) -> List[Dict[str, Any]]:
        return self.devices


def main():
    parser = argparse.ArgumentParser(
        description='USB Device History Parser - Parse and analyze USB device connection history',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  python usb_history_parser.py --input mock_usb_history.json --output-format table
  python usb_history_parser.py --input mock_usb_history.json --output-format json
  python usb_history_parser.py --input mock_usb_history.json --output-format csv
  python usb_history_parser.py --input mock_usb_history.json --output-format timeline
        '''
    )
    
    parser.add_argument('--input', '-i', required=True, 
                        help='Path to the input file (mock JSON file or registry export)')
    parser.add_argument('--output-format', '-f', default='table',
                        choices=['table', 'json', 'csv', 'timeline'],
                        help='Output format (default: table)')
    parser.add_argument('--sort-by', '-s', default='last_connect_time',
                        choices=['first_connect_time', 'last_connect_time', 'device_name'],
                        help='Sorting key (default: last_connect_time)')
    parser.add_argument('--verify', '-v', action='store_true',
                        help='Verify parsed data against expected values (for testing)')
    
    args = parser.parse_args()
    
    usb_parser = USBHistoryParser(args.input, args.output_format)
    
    if not usb_parser.parse():
        sys.exit(1)
    
    usb_parser.sort_by_time(args.sort_by)
    usb_parser.output()
    
    if args.verify:
        print("\n" + "=" * 100)
        print("Verification Results:")
        print("=" * 100)
        verify_parsing(usb_parser.get_devices(), args.input)


def verify_parsing(parsed_devices: List[Dict[str, Any]], input_path: str) -> None:
    with open(input_path, 'r', encoding='utf-8') as f:
        original_data = json.load(f)
    
    original_devices = original_data.get('usb_devices', [])
    
    print(f"Total devices: {len(parsed_devices)} (expected: {len(original_devices)})")
    
    original_by_serial = {device.get('serial_number'): device for device in original_devices}
    
    all_matched = True
    
    for i, parsed in enumerate(parsed_devices):
        serial = parsed.get('serial_number')
        original = original_by_serial.get(serial)
        
        if not original:
            print(f"\n--- Device {i+1}: {parsed['device_name']} ---")
            print(f"  ✗ Device with serial number '{serial}' not found in original data")
            all_matched = False
            continue
        
        print(f"\n--- Device {i+1}: {parsed['device_name']} ---")
        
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
    
    print("\n" + "=" * 100)
    if all_matched:
        print("✓ All fields verified successfully! Parsed data matches original records.")
    else:
        print("✗ Verification failed! Some fields do not match.")
        sys.exit(1)
    print("=" * 100)


if __name__ == '__main__':
    main()
