#!/usr/bin/env python3
import http.server
import json
import urllib.request
import sys

STASH_HOST = "10.0.0.45"
STASH_PORT = "9999"
STASH_API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1aWQiOiJhIiwic3ViIjoiQVBJS2V5IiwiaWF0IjoxNzc0MzgzMjQyfQ.Zn6Qq6JOhObGYhVl5SGyaujrIlMj8LEE3zPywgRPQu4"
EXPORTER_PORT = 9998

def query_stash(query):
    url = f"http://{STASH_HOST}:{STASH_PORT}/graphql"
    data = json.dumps({"query": query}).encode('utf-8')
    req = urllib.request.Request(url, data=data, method='POST')
    req.add_header('Content-Type', 'application/json')
    req.add_header('ApiKey', STASH_API_KEY)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read().decode('utf-8'))
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return None

def get_stats():
    query = '{ stats { scene_count scenes_size image_count images_size gallery_count movie_count studio_count performer_count tag_count } }'
    result = query_stash(query)
    if result and 'data' in result:
        return result['data']['stats']
    return None

def format_metrics():
    metrics = []
    stats = get_stats()
    if stats:
        metrics.append('# HELP stash_scene_count Total scenes')
        metrics.append('# TYPE stash_scene_count gauge')
        metrics.append(f'stash_scene_count {stats["scene_count"]}')
        metrics.append('# HELP stash_scenes_size_bytes Total scene size')
        metrics.append('# TYPE stash_scenes_size_bytes gauge')
        metrics.append(f'stash_scenes_size_bytes {stats["scenes_size"]}')
        metrics.append('# HELP stash_image_count Total images')
        metrics.append('# TYPE stash_image_count gauge')
        metrics.append(f'stash_image_count {stats["image_count"]}')
        metrics.append('# HELP stash_images_size_bytes Total image size')
        metrics.append('# TYPE stash_images_size_bytes gauge')
        metrics.append(f'stash_images_size_bytes {stats["images_size"]}')
        metrics.append('# HELP stash_gallery_count Total galleries')
        metrics.append('# TYPE stash_gallery_count gauge')
        metrics.append(f'stash_gallery_count {stats["gallery_count"]}')
        metrics.append('# HELP stash_movie_count Total movies')
        metrics.append('# TYPE stash_movie_count gauge')
        metrics.append(f'stash_movie_count {stats["movie_count"]}')
        metrics.append('# HELP stash_studio_count Total studios')
        metrics.append('# TYPE stash_studio_count gauge')
        metrics.append(f'stash_studio_count {stats["studio_count"]}')
        metrics.append('# HELP stash_performer_count Total performers')
        metrics.append('# TYPE stash_performer_count gauge')
        metrics.append(f'stash_performer_count {stats["performer_count"]}')
        metrics.append('# HELP stash_tag_count Total tags')
        metrics.append('# TYPE stash_tag_count gauge')
        metrics.append(f'stash_tag_count {stats["tag_count"]}')
        metrics.append('# HELP stash_up API status')
        metrics.append('# TYPE stash_up gauge')
        metrics.append(f'stash_up 1')
    else:
        metrics.append('# HELP stash_up API status')
        metrics.append('# TYPE stash_up gauge')
        metrics.append('stash_up 0')
    return '\n'.join(metrics)

class MetricsHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/metrics':
            metrics = format_metrics()
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
            self.end_headers()
            self.wfile.write(metrics.encode('utf-8'))
        elif self.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'OK')
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, format, *args):
        pass

if __name__ == '__main__':
    server = http.server.HTTPServer(('0.0.0.0', EXPORTER_PORT), MetricsHandler)
    print(f"StashApp exporter listening on port {EXPORTER_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
