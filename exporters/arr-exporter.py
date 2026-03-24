#!/usr/bin/env python3
import http.server
import json
import urllib.request
import ssl
import sys

EXPORTER_PORT = 9997
SERVICES = {
    'radarr_remote': {'base_url': 'https://radarr.h22designs.box.ca', 'api_key': 'a29ba75caeed45e78228a5360c3dc01d', 'api_path': '/api/v3'},
    'sonarr_remote': {'base_url': 'https://sonarr.h22designs.box.ca', 'api_key': 'c6ac9002dbca415abe7a6c863748dd52', 'api_path': '/api/v3'},
    'prowlarr_remote': {'base_url': 'https://prowlarr.h22designs.box.ca', 'api_key': '076b9e23bfe4490f9642a0742dbe5da3', 'api_path': '/api/v1.0'},
    'sabnzbd_remote': {'base_url': 'https://sabnzbd.h22designs.box.ca', 'api_key': 'fujhb26gtqkfsvy9rox43xv12x2acwhf'},
    'jellyfin_remote': {'base_url': 'https://jellyfin.h22designs.box.ca', 'api_key': '7bdc61edc7204e89a222cd871b73534b'},
    'bazarr_remote': {'base_url': 'https://bazarr.h22designs.box.ca', 'api_key': 'u6rot3126t4t57vxv7o6szef6qcwm15s'},
}

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def fetch(url, headers=None):
    req = urllib.request.Request(url)
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            return json.loads(resp.read())
    except:
        return None

def get_radarr_stats(svc):
    data = fetch(f"{svc['base_url']}{svc['api_path']}/movie", {'X-Api-Key': svc['api_key']})
    if data:
        total = len(data)
        downloaded = sum(1 for m in data if m.get('hasFile'))
        return {'total': total, 'downloaded': downloaded, 'missing': total - downloaded}
    return None

def get_sonarr_stats(svc):
    data = fetch(f"{svc['base_url']}{svc['api_path']}/series", {'X-Api-Key': svc['api_key']})
    if data:
        total = len(data)
        ep_data = fetch(f"{svc['base_url']}{svc['api_path']}/episode", {'X-Api-Key': svc['api_key']})
        ep_total = len(ep_data) if ep_data else 0
        ep_downloaded = sum(1 for e in ep_data if e.get('hasFile')) if ep_data else 0
        return {'series': total, 'episodes': ep_total, 'downloaded': ep_downloaded}
    return None

def get_sabnzbd_stats(svc):
    data = fetch(f"{svc['base_url']}/api?output=json&apikey={svc['api_key']}&mode=queue")
    if data and 'queue' in data:
        q = data['queue']
        return {'speed': float(q.get('kbpersec', 0)), 'mbleft': float(q.get('mbleft', 0)), 'mb': float(q.get('mb', 0)), 'diskspace': float(q.get('diskspace1', 0))}
    return None

def get_jellyfin_stats(svc):
    data = fetch(f"{svc['base_url']}/System/Info", {'X-MediaBrowser-Token': svc['api_key']})
    if data:
        return {'version': data.get('Version', 'unknown')}
    return None

def format_metrics():
    lines = []
    for name, svc in SERVICES.items():
        label = name.replace('_remote', '')
        if 'radarr' in name:
            s = get_radarr_stats(svc)
            if s:
                lines.append(f'arr_movie_count{{instance="{label}",type="total"}} {s["total"]}')
                lines.append(f'arr_movie_count{{instance="{label}",type="downloaded"}} {s["downloaded"]}')
                lines.append(f'arr_movie_count{{instance="{label}",type="missing"}} {s["missing"]}')
                lines.append(f'arr_up{{instance="{label}"}} 1')
            else:
                lines.append(f'arr_up{{instance="{label}"}} 0')
        elif 'sonarr' in name:
            s = get_sonarr_stats(svc)
            if s:
                lines.append(f'arr_series_count{{instance="{label}"}} {s["series"]}')
                lines.append(f'arr_episode_count{{instance="{label}",type="total"}} {s["episodes"]}')
                lines.append(f'arr_episode_count{{instance="{label}",type="downloaded"}} {s["downloaded"]}')
                lines.append(f'arr_up{{instance="{label}"}} 1')
            else:
                lines.append(f'arr_up{{instance="{label}"}} 0')
        elif 'sabnzbd' in name:
            s = get_sabnzbd_stats(svc)
            if s:
                lines.append(f'download_speed_bytes{{instance="{label}",client="sabnzbd"}} {s["speed"]*1024}')
                lines.append(f'download_queue_bytes{{instance="{label}",client="sabnzbd"}} {s["mbleft"]*1024*1024}')
                lines.append(f'download_diskspace_gb{{instance="{label}",client="sabnzbd"}} {s["diskspace"]}')
                lines.append(f'arr_up{{instance="{label}"}} 1')
            else:
                lines.append(f'arr_up{{instance="{label}"}} 0')
        elif 'jellyfin' in name:
            s = get_jellyfin_stats(svc)
            if s:
                lines.append(f'arr_up{{instance="{label}"}} 1')
            else:
                lines.append(f'arr_up{{instance="{label}"}} 0')
        elif 'bazarr' in name:
            s = fetch(f"{svc['base_url']}/api/system/status", {'X-API-KEY': svc['api_key']})
            lines.append(f'arr_up{{instance="{label}"}} {1 if s else 0}')
        elif 'prowlarr' in name:
            s = fetch(f"{svc['base_url']}{svc['api_path']}/system/status", {'X-Api-Key': svc['api_key']})
            lines.append(f'arr_up{{instance="{label}"}} {1 if s else 0}')
    return '\n'.join(lines)

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/metrics':
            m = format_metrics()
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; version=0.0.4')
            self.end_headers()
            self.wfile.write(m.encode())
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, *args):
        pass

if __name__ == '__main__':
    server = http.server.HTTPServer(('0.0.0.0', EXPORTER_PORT), Handler)
    print(f'*arr exporter on port {EXPORTER_PORT}')
    server.serve_forever()
