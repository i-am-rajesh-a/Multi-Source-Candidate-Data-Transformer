#!/usr/bin/env python3
"""
Lightweight API server for the Multi-Source Candidate Data Transformer.
Zero-dependency implementation using Python's standard http.server.
Serves index.html and provides APIs to list inputs, upload files, and run the pipeline.
"""
import os
import sys
import json
import re
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse

# Ensure imports from the local src directory work correctly
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from pipeline import run_pipeline

UPLOAD_DIR = os.path.join(WORKSPACE_DIR, "uploaded_inputs")
SAMPLE_DIR = os.path.join(WORKSPACE_DIR, "sample_inputs")
CONFIG_DIR = os.path.join(WORKSPACE_DIR, "config")

# Ensure uploaded_inputs directory exists
os.makedirs(UPLOAD_DIR, exist_ok=True)


class APIServerHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Quiet down server logs unless there is an error
        pass

    def send_json(self, data, status=200):
        try:
            response_bytes = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Content-Length", str(len(response_bytes)))
            self.end_headers()
            self.wfile.write(response_bytes)
        except Exception as e:
            print(f"Error sending json: {e}", file=sys.stderr)

    def do_OPTIONS(self):
        # Support CORS preflight
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path in ("/", "/index.html"):
            index_path = os.path.join(SRC_DIR, "index.html")
            if not os.path.exists(index_path):
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"index.html not found.")
                return

            with open(index_path, "rb") as f:
                content = f.read()

            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        elif path == "/api/inputs":
            inputs = []
            
            # List sample_inputs
            if os.path.exists(SAMPLE_DIR):
                for fname in sorted(os.listdir(SAMPLE_DIR)):
                    fpath = os.path.join(SAMPLE_DIR, fname)
                    if os.path.isfile(fpath):
                        inputs.append({
                            "name": f"sample_inputs/{fname}",
                            "type": "sample",
                            "size": os.path.getsize(fpath)
                        })
            
            # List uploaded_inputs
            if os.path.exists(UPLOAD_DIR):
                for fname in sorted(os.listdir(UPLOAD_DIR)):
                    fpath = os.path.join(UPLOAD_DIR, fname)
                    if os.path.isfile(fpath):
                        inputs.append({
                            "name": f"uploaded_inputs/{fname}",
                            "type": "upload",
                            "size": os.path.getsize(fpath)
                        })

            self.send_json(inputs)

        elif path == "/api/example-config":
            config_path = os.path.join(CONFIG_DIR, "example_config.json")
            config_data = {}
            if os.path.exists(config_path):
                try:
                    with open(config_path, "r", encoding="utf-8") as f:
                        config_data = json.load(f)
                except Exception as e:
                    print(f"Error loading config file: {e}")
            self.send_json(config_data)

        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path == "/api/run":
            content_length = int(self.headers.get("Content-Length", 0))
            post_data = self.rfile.read(content_length).decode("utf-8")
            
            try:
                payload = json.loads(post_data)
                input_paths = payload.get("inputs", [])
                config = payload.get("config", {})

                # Resolve all file paths relative to workspace dir
                resolved_paths = []
                for p in input_paths:
                    # Clean up double dots/security checks if any
                    clean_p = p.replace("../", "").replace("..\\", "")
                    resolved_paths.append(os.path.join(WORKSPACE_DIR, clean_p))

                result = run_pipeline(resolved_paths, config)
                self.send_json(result)
            except Exception as e:
                self.send_json({"error": str(e), "profiles": [], "warnings": [f"Server pipeline error: {e}"]}, status=400)

        elif path == "/api/upload":
            content_type = self.headers.get("Content-Type", "")
            if not content_type or "boundary=" not in content_type:
                self.send_json({"error": "Missing multipart boundary"}, status=400)
                return

            try:
                boundary = content_type.split("boundary=")[1].strip()
                if boundary.startswith('"') and boundary.endswith('"'):
                    boundary = boundary[1:-1]
                boundary_bytes = b"--" + boundary.encode("utf-8")

                content_length = int(self.headers.get("Content-Length", 0))
                body_bytes = self.rfile.read(content_length)

                parts = body_bytes.split(boundary_bytes)
                uploaded_files = []

                for part in parts:
                    if not part or part == b"--" or part == b"--\r\n" or part == b"\r\n":
                        continue
                    if part.startswith(b"\r\n"):
                        part = part[2:]

                    if b"\r\n\r\n" in part:
                        header_part, content_part = part.split(b"\r\n\r\n", 1)
                    elif b"\n\n" in part:
                        header_part, content_part = part.split(b"\n\n", 1)
                    else:
                        continue

                    header_text = header_part.decode("utf-8", errors="ignore")
                    filename_match = re.search(r'filename="([^"]+)"', header_text)

                    if filename_match:
                        filename = filename_match.group(1)
                        # Normalize filename to avoid directory traversal
                        filename = os.path.basename(filename)

                        # Strip trailing boundary newline
                        if content_part.endswith(b"\r\n"):
                            content_part = content_part[:-2]
                        elif content_part.endswith(b"\n"):
                            content_part = content_part[:-1]

                        target_path = os.path.join(UPLOAD_DIR, filename)
                        with open(target_path, "wb") as f:
                            f.write(content_part)

                        uploaded_files.append({
                            "name": f"uploaded_inputs/{filename}",
                            "type": "upload",
                            "size": len(content_part)
                        })

                if uploaded_files:
                    self.send_json({"success": True, "files": uploaded_files})
                else:
                    self.send_json({"error": "No file content detected"}, status=400)

            except Exception as e:
                self.send_json({"error": f"Upload failed: {str(e)}"}, status=500)

        elif path == "/api/delete-file":
            content_length = int(self.headers.get("Content-Length", 0))
            post_data = self.rfile.read(content_length).decode("utf-8")
            try:
                payload = json.loads(post_data)
                file_to_delete = payload.get("name", "")
                base_name = os.path.basename(file_to_delete)
                file_path = os.path.join(UPLOAD_DIR, base_name)
                if os.path.exists(file_path):
                    os.remove(file_path)
                    self.send_json({"success": True, "message": f"Deleted {base_name}"})
                else:
                    self.send_json({"error": "File not found"}, status=404)
            except Exception as e:
                self.send_json({"error": str(e)}, status=400)

        elif path == "/api/clear-uploads":
            try:
                for fname in os.listdir(UPLOAD_DIR):
                    fpath = os.path.join(UPLOAD_DIR, fname)
                    if os.path.isfile(fpath):
                        os.remove(fpath)
                self.send_json({"success": True, "message": "Cleared all uploads"})
            except Exception as e:
                self.send_json({"error": str(e)}, status=500)

        else:
            self.send_response(404)
            self.end_headers()


def run_server(port=8000):
    server_address = ("", port)
    httpd = HTTPServer(server_address, APIServerHandler)
    print(f"Multi-Source Candidate Data Transformer Web UI running at http://localhost:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
        httpd.server_close()


if __name__ == "__main__":
    port = 8000
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    run_server(port)
