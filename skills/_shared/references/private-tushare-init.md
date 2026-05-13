# Private Tushare Init

This workspace has a canonical private Tushare initializer:

- code path: `D:\fund-workspace\fund_agent\tushare_private.py`
- main entry: `create_tushare_pro()`
- workspace secret config: `D:\fund-workspace\config\tushare.private.json`

## Runtime Rules

- Active workspace source is `config/tushare.private.json`
- Token in that file is the active default
- Private endpoint in that file is the active default
- Env vars `TUSHARE_TOKEN` and `TUSHARE_HTTP_URL` remain supported as fallback or override inputs
- If no file and no env are present, default URL falls back to:
  - `http://118.89.66.41:8010/`

## Equivalent Initialization

```python
from fund_agent.tushare_private import create_tushare_pro

pro = create_tushare_pro()
```

This is the workspace-equivalent form of:

```python
import tushare as ts

pro = ts.pro_api('<TOKEN>')  # 使用 config/tushare.private.json 里的 token
pro._DataApi__http_url = "http://118.89.66.41:8010/"

df = pro.index_basic(limit=5)
print(df)

df = ts.pro_bar(api=pro, ts_code="000001.SZ", limit=3)
print(df)
```

⭐️如果显示 Token 不对，请检查代码是不是少了这行：

```python
pro._DataApi__http_url = "http://118.89.66.41:8010/"
```

## Validation Command

```powershell
python -m fund_agent tushare-check --json
.\scripts\tushare-check.ps1 -Json
```

## Failure Pattern

- This provider can return HTTP `503` while the `tushare` SDK quietly yields empty DataFrames.
- Do not treat an empty `index_basic` or `daily` result as success.
- Use `tushare-check` to inspect the raw probe status before assuming the token or initialization is wrong.
