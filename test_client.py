"""
Quick manual test script -- hits the running API with both sample requests
and prints the agent's task list + assumptions, then downloads each docx.

Usage:
    python test_client.py
(Make sure the server is running first: uvicorn app.main:app --reload)
"""
import json
import os

import requests

BASE_URL = "http://127.0.0.1:8000"


def run_case(label: str, json_path: str):
    with open(json_path) as f:
        payload = json.load(f)

    print(f"\n{'=' * 70}\n{label}\nRequest: {payload['request']}\n{'=' * 70}")

    resp = requests.post(f"{BASE_URL}/agent", json=payload, timeout=60)
    print(f"Status code: {resp.status_code}")
    data = resp.json()
    print(json.dumps(data, indent=2))

    if resp.status_code == 200:
        filename = data["docx_filename"]
        download = requests.get(f"{BASE_URL}/download/{filename}")
        os.makedirs("downloaded", exist_ok=True)
        out_path = os.path.join("downloaded", filename)
        with open(out_path, "wb") as f:
            f.write(download.content)
        print(f"Saved: {out_path}")


if __name__ == "__main__":
    run_case("TEST 1: Standard business request", "sample_requests/standard_request.json")
    run_case("TEST 2: Complex / ambiguous request", "sample_requests/complex_request.json")
