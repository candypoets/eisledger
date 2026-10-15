"""Export every page of proto.figcraft to PNGs under shots/ (run build_proto.py first)."""
import json, subprocess
CLI = "/root/figcraft-host/vendor/figcraft-cli"
for page in json.load(open("proto.pages.json")):
    subprocess.run([CLI, "export", "proto.figcraft", "-o", "shots", "--format", "png", "--page", page], capture_output=True)
