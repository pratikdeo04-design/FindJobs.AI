"""Run the agent so your phone can use it on the same Wi-Fi. Locked with a private token."""
import socket, secrets, pathlib, os, uvicorn
t = pathlib.Path("token.txt")
if not t.exists(): t.write_text(secrets.token_urlsafe(16))
os.environ["JOBAGENT_TOKEN"] = t.read_text().strip()
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try: s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]
except Exception: ip = "YOUR-PC-IP"
print(f"\nOpen on your phone (same Wi-Fi):\n  http://{ip}:8000/?key={os.environ['JOBAGENT_TOKEN']}\nThen use 'Add to Home Screen'.\n")
uvicorn.run("main:app", host="0.0.0.0", port=8000)
