"""Fix a terminal setting that can break secure (https) connections on Windows.

Some terminals (for example MSYS2 / Git Bash, or Conda) set SSL_CERT_FILE to a
certificate file that Windows Python cannot find. Gradio and OpenAI then crash
with "FileNotFoundError". If the file is missing, we ignore the setting, and
Python uses its own certificates instead.

Import this file BEFORE gradio or openai:  import ssl_fix
"""

import os

cert_file = os.environ.get("SSL_CERT_FILE")
if cert_file and not os.path.exists(cert_file):
    print(f"Note: SSL_CERT_FILE points to a missing file ({cert_file}). Ignoring it.")
    del os.environ["SSL_CERT_FILE"]
