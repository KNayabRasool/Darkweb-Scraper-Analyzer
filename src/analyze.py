import os, pandas as pd

def main():
    csv_path = "data/metadata.csv"
    if not os.path.exists(csv_path):
        print("No data/metadata.csv found. Run scraper first."); return

    df = pd.read_csv(csv_path)
    print("=== Summary ===")
    print(df.describe(include="all"))
    print("\nStatus counts:\n", df["status"].value_counts())
    print("\nTop by risk (heuristic):")
    df["risk_score"] = (df["num_emails"]>0).astype(int)+(df["num_btc"]>0).astype(int)+(df["num_xmr"]>0).astype(int)+(df["text_len"]<200).astype(int)
    print(df[["url","risk_score"]].sort_values("risk_score", ascending=False).head(10))

if __name__ == "__main__":
    main()
