#!/usr/bin/env python3
import http.server
import subprocess
import re
import sys
import signal

EXPORTER_PORT = 9996
SWITCH_IP = "10.0.0.2"
COMMUNITY = "h22media"

def snmpwalk(oid):
    try:
        result = subprocess.run(
            ["snmpwalk", "-v2c", "-c", COMMUNITY, SWITCH_IP, oid],
            capture_output=True, text=True, timeout=10
        )
        lines = result.stdout.strip().split('\n') if result.returncode == 0 else []
        return lines
    except Exception as e:
        return []

def parse_oid_value(lines):
    results = {}
    for line in lines:
        match = re.search(r'\.(\d+)\s*=\s*(?:STRING:\s*)?"?([^"]*)"?', line)
        if match:
            idx, val = match.groups()
            results[idx] = val.strip()
    return results

def parse_oid_counter(lines):
    results = {}
    for line in lines:
        match = re.search(r'\.(\d+)\s*=\s*(?:Counter32|Counter64|Gauge32|INTEGER):\s*(\d+)', line)
        if match:
            idx, val = match.groups()
            results[idx] = val
    return results

def format_metrics():
    lines = []
    
    # Get interfaces (ifDescr)
    ifDescr_lines = snmpwalk("1.3.6.1.2.1.2.2.1.2")
    interfaces = parse_oid_value(ifDescr_lines)
    
    # Filter for physical interfaces only
    phys_interfaces = {idx: name for idx, name in interfaces.items() 
                       if 'GigabitEthernet' in name or 'FastEthernet' in name}
    
    # Get stats for each interface
    stats = {}
    oid_map = [
        ('ifInOctets', '1.3.6.1.2.1.2.2.1.10'),
        ('ifOutOctets', '1.3.6.1.2.1.2.2.1.16'),
        ('ifInErrors', '1.3.6.1.2.1.2.2.1.14'),
        ('ifOutErrors', '1.3.6.1.2.1.2.2.1.20'),
        ('ifInDiscards', '1.3.6.1.2.1.2.2.1.13'),
        ('ifOutDiscards', '1.3.6.1.2.1.2.2.1.19'),
        ('ifOperStatus', '1.3.6.1.2.1.2.2.1.8'),
        ('ifAdminStatus', '1.3.6.1.2.1.2.2.1.7'),
        ('ifSpeed', '1.3.6.1.2.1.2.2.1.5'),
    ]
    
    for metric_name, oid in oid_map:
        oid_lines = snmpwalk(oid)
        values = parse_oid_counter(oid_lines)
        for idx, val in values.items():
            if idx not in stats:
                stats[idx] = {}
            stats[idx][metric_name] = val
    
    # Format metrics for physical interfaces
    for idx, name in phys_interfaces.items():
        if idx in stats:
            s = stats[idx]
            labels = f'ifDescr="{name}",ifIndex="{idx}"'
            
            for metric_name, metric_value in s.items():
                metric_type = 'counter' if 'Octets' in metric_name or 'Errors' in metric_name or 'Discards' in metric_name else 'gauge'
                lines.append(f'# HELP {metric_name} {metric_name}')
                lines.append(f'# TYPE {metric_name} {metric_type}')
                lines.append(f'{metric_name}{{{labels}}} {metric_value}')
    
    # System uptime
    uptime_lines = snmpwalk("1.3.6.1.2.1.1.3.0")
    if uptime_lines:
        match = re.search(r'(\d+)', uptime_lines[0])
        if match:
            uptime = int(match.group(1))
            lines.append('# HELP cisco_up System uptime in seconds')
            lines.append('# TYPE cisco_up gauge')
            lines.append(f'cisco_up {uptime / 100}')
    
    # System name
    sysname_lines = snmpwalk("1.3.6.1.2.1.1.5.0")
    if sysname_lines:
        match = re.search(r'STRING:\s*"([^"]*)"', sysname_lines[0])
        if match:
            sysname = match.group(1)
            lines.append('# HELP cisco_sysname System name')
            lines.append('# TYPE cisco_sysname gauge')
            lines.append(f'cisco_sysname{{name="{sysname}"}} 1')
    
    # Up status
    lines.append('# HELP snmp_up SNMP scrape success')
    lines.append('# TYPE snmp_up gauge')
    lines.append('snmp_up 1')
    
    return '\n'.join(lines)

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/metrics':
            metrics = format_metrics()
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; version=0.0.4')
            self.end_headers()
            self.wfile.write(metrics.encode())
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, *args):
        pass

if __name__ == '__main__':
    def signal_handler(sig, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    server = http.server.HTTPServer(('0.0.0.0', EXPORTER_PORT), Handler)
    print(f'Cisco SNMP exporter on port {EXPORTER_PORT}')
    server.serve_forever()
