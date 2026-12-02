"""Local API smoke test: health -> create article -> read article content."""
import argparse
from getpass import getpass
import uuid
import httpx

BASE = "http://127.0.0.1:8000/api/v1"
suffix = uuid.uuid4().hex[:8]
title = f"LinguaFlow Smoke Test {suffix}"
content = (
    "Artificial intelligence is reshaping scientific research.\\n"
    "Researchers use large language models to summarize papers and generate hypotheses.\\n"
    "Reliable research still depends on human verification and reproducible evidence."
)

def main():
    parser = argparse.ArgumentParser(description="Check reading with your own local account")
    parser.add_argument("--username", help="Registered reading account")
    args = parser.parse_args()
    name = args.username or input("Reader username: ").strip()
    with httpx.Client(timeout=20) as client:
        login = client.post(f"{BASE}/auth/login", json={"username": name, "password": getpass("Password: ")})
        login.raise_for_status()
        health = client.get(f"{BASE}/system/health")
        health.raise_for_status()
        print(f"health_http: {health.status_code}")

        created = client.post(f"{BASE}/articles", json={
            "title": title,
            "content": content,
            "source_type": "upload",
            "source_name": "Local Smoke Test",
            "category": "technology"
        })
        if created.status_code != 201:
            raise SystemExit(f"article_create_failed: HTTP {created.status_code}; body={created.text[:500]}")
        article = created.json()
        article_id = article["id"]
        print(f"article_create_http: {created.status_code}")
        print(f"article_id: {article_id}")

        fetched = client.get(f"{BASE}/articles/{article_id}/content")
        fetched.raise_for_status()
        data = fetched.json()
        paragraphs = data.get("paragraphs", [])
        print(f"article_content_http: {fetched.status_code}")
        print(f"paragraph_count: {len(paragraphs)}")
        print(f"title_matches: {data.get('title') == title}")
        if len(paragraphs) < 1 or data.get("title") != title:
            raise SystemExit("article_read_validation_failed")
        print("smoke_test: PASS")
        print("cleanup: test article retained; delete only this article after confirming its ID.")

if __name__ == "__main__":
    main()
