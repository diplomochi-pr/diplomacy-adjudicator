# diplomacy-adjudicator

Stateless Diplomacy adjudicator on Cloudflare Workers (diplomacy 1.1.2)

標準ルールのディプロマシーの裁定だけを行う、Cloudflare の Python Worker です。
何も保存せず、毎回、要求に入った局面（state）と命令（orders）だけから裁定して、結果と次の局面を返します。

- 裁定エンジン：[diplomacy](https://pypi.org/project/diplomacy/) 1.1.2（GNU AGPL v3 以降）。**本体は無改変**で使っています。
- やり取りの形：[docs/adjudicator_api_v1.md](docs/adjudicator_api_v1.md)（版1）
- ライセンス：AGPL-3.0-or-later（[LICENSE](LICENSE)）

## 中身
| 場所 | 中身 |
|---|---|
| `src/adjudicator.py` | 入力の形の検査、局面からの作り直し、裁定、返事の組み立て（Cloudflare に依存しない） |
| `src/entry.py` | Worker の入口。窓口は `POST /adjudicate` だけ |
| `stubs/` | tornado・bcrypt・ujson の代役（下を参照） |
| `tools/build_wheels.py` | `wheels/` に、使う wheel を作る |
| `tools/verify_board.py` | 試合の盤面と命令の記録を使って、1フェイズずつ本番と同じ流れで照合する |
| `tools/check_license.py` | 2つのライセンスの本文が同じかを確かめる |

### 代役（stubs）について
diplomacy は、パッケージの入口でネット対戦用の部品（クライアント・サーバー）まで読み込み、そこで tornado・bcrypt・ujson が必要になります。これらは Python Workers（Pyodide）で使える形がなく、裁定（`diplomacy.engine`）では使いません。そこで、次の代役に差し替えています。diplomacy 本体のファイルには手を入れていません。

- tornado：読み込みだけを通す空の部品（`@gen.coroutine` などの飾りは関数をそのまま返す）
- bcrypt：呼ばれたらエラーにする
- ujson：Python 標準の `json` に取り次ぐ（区切りの詰め方と `\/` の書き方は ujson に合わせている）

### diplomacy の wheel について
diplomacy 1.1.2 は PyPI に wheel がなく、Python Workers は wheel しか受け付けません。`tools/build_wheels.py` が、PyPI の配布物（`diplomacy-1.1.2.tar.gz`）の SHA-256 を確かめてから、同じ版を wheel に組み立てます。

## 使い方
必要なもの：[uv](https://docs.astral.sh/uv/)、Node.js。

```
uv run --no-project --with pip python tools/build_wheels.py   # wheels/ を作る
uv sync                                                        # 手元の環境を作る
uv run python tools/verify_board.py <board ファイル>            # PC の Python で照合
uv run pywrangler dev                                          # 手元で Worker を動かす
uv run python tools/verify_board.py <board ファイル> --url http://127.0.0.1:8787
uv run pywrangler deploy                                       # デプロイ
```

- `wrangler.toml` には、アカウント ID・ルート・公開の URL を書いていません。workers.dev とプレビューの URL も切っています。呼び出し側の Worker から Service Binding（HTTP の形）で呼ぶ想定です。
- `SOURCE_URL`（`wrangler.toml` の `[vars]`）に入れた場所が、返事の `source.url` になります。
- board ファイル（試合の記録から作るもの）は、このリポジトリのフォルダの外に置いてください。

## 返事の例
```
POST /adjudicate
{"v": 1}
→ 200 {"v":1,"engine":"diplomacy 1.1.2","adjudicator_version":"1.0.1",
       "next_state":{"phase":"S1901M",...},"next_info":{...},"game_done":false,
       "source":{"url":null,"license":"AGPL-3.0-or-later"}}
```
