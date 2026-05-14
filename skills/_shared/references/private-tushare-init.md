# Private Tushare Init

This workspace has a canonical private Tushare initializer:

- code path: `D:\fund-workspace\fund_agent\tushare_private.py`
- main entry: `create_tushare_pro()`
- canonical import file: `D:\fund-workspace\fund_agent\tushare_init.py`
- canonical import function: `init_tushare_pro()`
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
from fund_agent.tushare_init import init_tushare_pro

pro = init_tushare_pro()
```

This is the workspace-equivalent form of:

```python
import tushare as ts

pro = ts.pro_api('6a1cdbc828f23330f4fa92c60e95af6acdf3434a1d29e495f2f34064')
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

## Standard Reusable File

Future code in this workspace should initialize Tushare through:

```python
from fund_agent.tushare_init import init_tushare_pro

pro = init_tushare_pro()
```

If you want the exact verification sequence in reusable form:

```python
from fund_agent.tushare_init import sample_private_tushare_call

index_df, bar_df = sample_private_tushare_call()
print(index_df)
print(bar_df)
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
