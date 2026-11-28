#!/usr/bin/env python3
"""Generate reusable clips for the latest edition; Google credentials stay server-side."""
import argparse
import base64
import concurrent.futures
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

PROJECT = "decoded-bulwark-516018-k8"
MONTHLY_CAP = 850_000  # Conservative app cap; unrelated Google usage is not included.
IDS = ["kerala", "india", "global", "technology", "design", "architecture"]


def lines(edition):
    result = []
    sections = {s["id"]: s for s in edition["sections"]}
    for sid in IDS:
        s = sections[sid]
        for i, item in enumerate(s["items"]):
            result.extend([
                (s["name"] + ". " if i == 0 else "") + item["title"],
                ". ".join([s["name"], item["source"], item["time"], item["title"]]),
                item["summary"],
                "Why it matters. " + item["takeaway"],
            ])
    return list(dict.fromkeys(result))


def key(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def generate(public, token, verify_access=False):
    feed = public / "feed"
    index = json.loads((feed / "index.json").read_text())
    date = max(x["date"] for x in index)
    edition = json.loads((feed / "editions" / (date + ".json")).read_text())
    texts = lines(edition)
    directory = feed / "audio" / "charon"
    directory.mkdir(parents=True, exist_ok=True)
    missing = [t for t in texts if not (directory / (key(t) + ".mp3")).is_file()]
    if verify_access and not missing and texts:
        missing = [texts[0]]  # One real synthesis request verifies the new Google identity.
    if any(len(t.encode("utf-8")) > 4900 for t in missing):
        raise ValueError("A card section exceeds Google's request limit")
    ledger_path = directory / "usage.json"
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
    month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
    chars = sum(len(t) for t in missing)
    used = ledger.get(month, 0)
    if used + chars > MONTHLY_CAP:
        print(json.dumps({"voice": "Charon", "skipped": "app monthly cap", "used": used}))
        return
    # Reserve before requests; failed attempts conservatively count against the cap.
    if chars:
        ledger[month] = used + chars
        write_json(ledger_path, ledger)

    def synthesize(text):
        payload = {"input": {"text": text},
                   "voice": {"languageCode": "en-IN", "name": "en-IN-Chirp3-HD-Charon"},
                   "audioConfig": {"audioEncoding": "MP3"}}
        request = urllib.request.Request(
            "https://texttospeech.googleapis.com/v1/text:synthesize",
            data=json.dumps(payload).encode(),
            headers={"Authorization": "Bearer " + token,
                     "x-goog-user-project": PROJECT, "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as response:
            audio = base64.b64decode(json.load(response)["audioContent"], validate=True)
        if not 100 < len(audio) <= 2_000_000 or not (audio[:3] == b"ID3" or (audio[0] == 255 and audio[1] & 224 == 224)):
            raise ValueError("Invalid MP3 response")
        target = directory / (key(text) + ".mp3")
        temp = target.with_suffix(".tmp")
        temp.write_bytes(audio)
        temp.replace(target)

    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(synthesize, text) for text in missing]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception:
                errors += 1  # No request headers, tokens or provider bodies in logs.
    manifest = {"voice": "en-IN-Chirp3-HD-Charon", "date": date,
                "clips": [key(t) for t in texts if (directory / (key(t) + ".mp3")).is_file()]}
    write_json(directory / "latest.json", manifest)
    print(json.dumps({"date": date, "clips": len(manifest["clips"]), "generated": len(missing) - errors,
                      "reservedCharacters": chars, "failed": errors}), flush=True)
    if errors:
        raise RuntimeError("Some voice clips were unavailable; successful clips are retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", type=Path, default=Path("public"))
    parser.add_argument("--verify-access", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("GOOGLE_ACCESS_TOKEN")
    if not token:
        token = subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()
    generate(args.public, token, args.verify_access)
