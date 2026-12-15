"""
Rebuild the data release for a past week (e.g. one missed while downloads
were failing) and write its assets to an output directory.

Processed files newer than the target week are deleted from the working
copy, then the regular merge runs, so the result is what the daily update
would have released for that week. Run it in CI or a throwaway checkout.

Usage: uv run python backfill_release.py 2026W42 release_assets
"""

import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import main

week_tag = sys.argv[1]
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

m = re.fullmatch(r"(\d{4})W(\d{2})", week_tag)
if not m:
    sys.exit(f"week must look like 2026W42, got {week_tag!r}")
target = (int(m[1]), int(m[2]))

order = ["zensu", "teiten", "trend", "ari"]
removed = 0
for t in order:
    for f in Path(f"data/{t}/processed").glob(f"*-{t}-clean.csv"):
        y, w = f.name.split("-")[:2]
        if (int(y), int(w)) > target:
            f.unlink()
            removed += 1
print(f"Removed {removed} processed files after {week_tag}")

for t in order:
    main.merge_all_csv(t)

stats = main.generate_release_notes(out / "RELEASE_NOTES.md")
latest = {t: stats[t]["latest_week"] for t in order}
if set(latest.values()) != {week_tag}:
    sys.exit(f"latest weeks do not match {week_tag}: {latest}")
D = {t:(f"data/{t}/merged_{t}.csv", f"data/{t}/merged_{t}.parquet") for t in ["zensu","teiten","trend","ari"]}
def mk(name, files):
    with zipfile.ZipFile(out/name, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files: z.write(f, Path(f).name)
csvz=f"kansenshou-data-{week_tag}-csv.zip"; pqz=f"kansenshou-data-{week_tag}-parquet.zip"; fz=f"kansenshou-data-{week_tag}-full.zip"
mk(csvz,[D[t][0] for t in order]); mk(pqz,[D[t][1] for t in order]); mk(fz,[f for t in order for f in D[t]])
with open(out/"SHA256SUMS.txt","w") as f:
    for n in sorted([csvz,fz,pqz]):
        f.write(f"{hashlib.sha256((out/n).read_bytes()).hexdigest()}  {n}\n")
def hs(n):
    b=(out/n).stat().st_size
    return f"{b/1024/1024:.1f}M" if b>=1024*1024 else f"{b/1024:.0f}K"
s=stats; today=datetime.now(timezone.utc).strftime("%Y-%m-%d")
body=f"""## 日本感染症サーベイランスデータ / Japanese Infectious Disease Surveillance Data

**データ期間 / Data Period**: 2012W37 - {week_tag}
**更新日 / Updated**: {today}
**データソース / Source**: [国立健康危機管理研究機構](https://id-info.jihs.go.jp/surveillance/idwr/)

### 📊 データセット / Datasets

| Type | Description | Records | CSV Size | Parquet Size |
|------|-------------|---------|----------|--------------|
| **Zensu (総数)** | Total case counts | {s['zensu']['records']} weeks | {s['zensu']['csv_size']} | {s['zensu']['parquet_size']} |
| **Teiten (定点)** | Sentinel surveillance | {s['teiten']['records']} weeks | {s['teiten']['csv_size']} | {s['teiten']['parquet_size']} |
| **Trend (トレンド)** | 10-year historical comparison | {s['trend']['records']} weeks | {s['trend']['csv_size']} | {s['trend']['parquet_size']} |
| **ARI (急性呼吸器感染症)** | Acute respiratory infections | {s['ari']['records']} weeks | {s['ari']['csv_size']} | {s['ari']['parquet_size']} |

### 📥 ダウンロード / Downloads

- **CSV Format** ({hs(csvz)} compressed): `{csvz}`
- **Parquet Format** ({hs(pqz)} compressed, recommended for analysis): `{pqz}`
- **All Formats** ({hs(fz)} compressed): `{fz}`
- **Checksums**: `SHA256SUMS.txt`

### 🔄 変更内容 / Changes

- Added data for week {week_tag}
- Updated all datasets with latest surveillance reports
- 遡及作成 / Backfilled on {today}: this release was missed while the source URLs were broken, and was rebuilt from the per-week files available up to {week_tag}

### 📖 利用方法 / Usage

**Python (pandas)**:
```python
import pandas as pd

# CSV
df = pd.read_csv('merged_teiten.csv')

# Parquet (faster, smaller)
df = pd.read_parquet('merged_teiten.parquet')
```

**R**:
```r
# CSV
df <- read.csv('merged_teiten.csv')

# Parquet
library(arrow)
df <- read_parquet('merged_teiten.parquet')
```

**Web Visualization**: https://kansenshou.ringsaturn.me

### ⚖️ ライセンス / License

データは国立健康危機管理研究機構が提供しています。
詳細は [DATA_LICENSE.md](https://github.com/ringsaturn/kansenshou/blob/main/DATA_LICENSE.md) および [利用規約.md](https://github.com/ringsaturn/kansenshou/blob/main/利用規約.md) をご覧ください。

---

**データの正確性について**：本データは公開されている感染症サーベイランスデータを機械的に処理したものです。利用にあたっては必ず元データソースをご確認ください。
"""
(out / "release_body.md").write_text(body, encoding="utf-8")
print("BUILT", week_tag, json.dumps({t:s[t]['records'] for t in order}))
