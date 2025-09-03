import os, re, time, hashlib, argparse, sqlite3
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from tqdm import tqdm
import pandas as pd

EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
BTC_RE = re.compile(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b")
XMR_RE = re.compile(r"\b4[0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b")

def sha256_text(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()

def make_session(socks_hostport: str):
    s = requests.Session()
    s.headers.update({"User-Agent": "CyberSecResearchBot/1.0 (+defensive)"})
    s.proxies.update({"http": f"socks5h://{socks_hostport}", "https": f"socks5h://{socks_hostport}"})
    s.verify = False
    return s

def extract_text(html: str):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script","style","noscript"]): tag.decompose()
    title = (soup.title.string.strip() if (soup.title and soup.title.string) else "")
    text = " ".join(soup.get_text(" ").split())
    outlinks = [a.get("href") for a in soup.find_all("a", href=True)]
    return title, text, outlinks

def setup_db(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT, domain TEXT, status INTEGER, title TEXT,
        text_len INTEGER, num_outlinks INTEGER, num_emails INTEGER,
        num_btc INTEGER, num_xmr INTEGER, sha256 TEXT, timestamp TEXT
    )""")
    conn.commit()
    return conn

def valid_onion(url: str) -> bool:
    try:
        p = urlparse(url)
        return (p.scheme in ("http","https")) and (p.hostname or "").endswith(".onion")
    except: return False

def main():
    ap = argparse.ArgumentParser(description="Dark Web Scraper (defensive)")
    ap.add_argument("--seeds", default="seeds/onion_seeds.txt")
    ap.add_argument("--socks", default="127.0.0.1:9050")
    ap.add_argument("--out-db", default="data/pages.db")
    ap.add_argument("--out-csv", default="data/metadata.csv")
    ap.add_argument("--max-pages", type=int, default=10)
    ap.add_argument("--delay", type=float, default=2.0)
    args = ap.parse_args()

    os.makedirs("data/raw", exist_ok=True)
    conn = setup_db(args.out_db)

    with open(args.seeds, "r", encoding="utf-8") as f:
        seeds = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]

    session = make_session(args.socks)
    rows = []; fetched = 0

    for url in tqdm(seeds, desc="Fetching"):
        if fetched >= args.max_pages: break
        if not valid_onion(url):
            print("Skipping invalid/non-onion:", url); continue
        try:
            time.sleep(args.delay)
            r = session.get(url, timeout=30)
            status = r.status_code
            html = r.text if status == 200 else ""
        except Exception as e:
            status = 0; html = ""

        title = text = ""
        outlinks = []
        if html:
            title, text, outlinks = extract_text(html)
            host_dir = os.path.join("data","raw",(urlparse(url).hostname or "host").replace(".","_"))
            os.makedirs(host_dir, exist_ok=True)
            with open(os.path.join(host_dir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(html)

        emails = EMAIL_RE.findall(text or "")
        btc = BTC_RE.findall(text or "")
        xmr = XMR_RE.findall(text or "")
        digest = sha256_text(text or "")
        ts = time.strftime("%Y-%m-%d %H:%M:%S")

        rows.append({
            "url": url, "domain": urlparse(url).hostname,
            "status": status, "title": title, "text_len": len(text or ""),
            "num_outlinks": len(outlinks), "num_emails": len(emails),
            "num_btc": len(btc), "num_xmr": len(xmr), "sha256": digest, "timestamp": ts
        })

        conn.execute("""INSERT INTO pages (url,domain,status,title,text_len,num_outlinks,num_emails,num_btc,num_xmr,sha256,timestamp)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                     (url, urlparse(url).hostname, status, title, len(text or ""), len(outlinks),
                      len(emails), len(btc), len(xmr), digest, ts))
        conn.commit()
        fetched += 1

    if rows:
        os.makedirs(os.path.dirname(args.out_csv), exist_ok=True)
        pd.DataFrame(rows).to_csv(args.out_csv, index=False)
    print(f"Fetched {fetched} pages. Results: {args.out_csv}")

if __name__ == "__main__":
    main()
