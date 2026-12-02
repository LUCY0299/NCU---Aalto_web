# NCU × Aalto EMBA 官方網站

![Next.js](https://img.shields.io/badge/Next.js-16-black)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-VM-blue)
![License](https://img.shields.io/badge/License-MIT-yellow)

國立中央大學 × 阿爾托大學 高階經營管理碩士在職學位學程（EMBA）官方網站，包含：

- **前台網站**（Next.js）：訪客瀏覽的網站，中英雙語
- **後台管理系統**（FastAPI + 原生 HTML/JS）：編輯人員管理頁面內容、圖片、選單
- **REST API**：前台每次開頁時向後台讀取最新內容，後台儲存後前台重新整理即生效，不需重新部署

| 用途 | 網址 |
|------|------|
| 前台網站 | https://aalto.mgt.ncu.edu.tw （英文版：`/en`） |
| 後台管理 | https://aalto-api.mgt.ncu.edu.tw/admin |
| API 文件（Swagger） | https://aalto-api.mgt.ncu.edu.tw/docs |

> 後台網域（`aalto-api`）僅限中央大學校內網路（140.115.x.x）連線，校外請先連 GlobalProtect VPN；其中 `/uploads/`（圖片與檔案）開放所有人讀取。
>
> **帳號密碼、伺服器連線、資料庫等資訊記錄在《NCU-Aalto EMBA 網站維護手冊》**，因 repo 為公開，手冊不放在 Git 中，請向維護者索取。

---

## 目錄

- [系統架構](#系統架構)
- [目錄結構](#目錄結構)
- [技術棧](#技術棧)
- [本機開發](#本機開發)
- [環境變數](#環境變數)
- [資料模型](#資料模型)
- [API 概要](#api-概要)
- [部署到正式站](#部署到正式站)
- [開發注意事項](#開發注意事項)
- [Git 協作流程](#git-協作流程)
- [開發者](#開發者)

---

## 系統架構

正式環境全部架設在中央大學的 Ubuntu 24.04 虛擬機上，以 systemd 常駐服務、nginx 依網域分流。

```
                  ┌ aalto.mgt.ncu.edu.tw（公開）──────────────────────────────┐
訪客瀏覽器 ─────▶ │  /                     ─▶ :3000 Next.js 前台（aalto-web）  │
                  │  /api/v1/content/…、/api/v1/search、/api/v1/pages/{slug}  │
                  │  /uploads/…            ─▶ :8000 FastAPI（只允許 GET）      │
                  └───────────────────────────────────────────────────────────┘
                  ┌ aalto-api.mgt.ncu.edu.tw（只限校內，/uploads/ 例外）──────┐
編輯人員 ───────▶ │  /admin、/api/v1/…、/docs ─▶ :8000 FastAPI（aalto-admin）  │
                  └───────────────────────────────────────────────────────────┘
                                         ▼
                           PostgreSQL 18（VM 本機，資料庫 aalto_db）
```

訪客的瀏覽器只連公開網域 `aalto.mgt.ncu.edu.tw`，由 nginx 把讀取內容的 API 與圖片轉給後端；登入、儲存、上傳等寫入操作只能從校內的 `aalto-api` 網域進行。

---

## 目錄結構

```
NCU---Aalto_web/
├── web/                          # 前台 Next.js
│   └── app/
│       ├── layout.jsx            # 全站外框：Navbar + CTA + Footer、動態分頁標題 / favicon
│       ├── page.jsx              # 首頁
│       ├── <路徑>/page.jsx       # 各頁面（about-emba、event、information、degree…）
│       ├── en/                   # 英文版頁面（結構與中文版相同）
│       ├── components/           # 19 個頁面元件，各自呼叫後台 API
│       └── globals.css
├── admin/
│   ├── backend/                  # 後端 FastAPI
│   │   ├── main.py               # 入口：CORS、圖片上傳、Logo API、掛載 /admin
│   │   ├── database.py           # 資料庫連線（讀 .env 的 DATABASE_URL）
│   │   ├── models.py / schemas.py
│   │   ├── routers/auth.py       # 登入 / JWT
│   │   ├── routers/pages.py      # 頁面、區塊、欄位、前台內容、搜尋 API
│   │   ├── search_utils.py       # 全站搜尋的結果整理（前台網址對照表 PAGE_ROUTES）
│   │   ├── seed.py               # 初始資料（每次啟動自動執行，不覆蓋既有資料）
│   │   ├── change_password.py    # 修改後台帳號密碼
│   │   └── uploads/              # 上傳的圖片（依頁面分資料夾）
│   └── frontend/                 # 後台介面：index（登入）、dashboard（頁面列表）、editor（編輯器）
└── README.md
```

---

## 技術棧

| 項目 | 技術 |
|------|------|
| 前台 | Next.js 16（App Router）、React 19、Tailwind CSS 4 |
| 後端 | FastAPI 0.111、Uvicorn、SQLAlchemy 2.0、Pydantic 2 |
| 資料庫 | 本機 SQLite ／ 正式 PostgreSQL 18 |
| 認證 | JWT（python-jose）+ bcrypt |
| 後台編輯器 | 原生 HTML/CSS/JS + Quill 1.3.6 富文本 |
| 正式環境 | Ubuntu 24.04、nginx、systemd、Let's Encrypt |

> Next.js 16 有不少破壞性變更，修改前台前請先看 `web/AGENTS.md` 的提醒。

---

## 本機開發

需求：Python 3.10+、Node.js 20+、Git

### 1. 後端（API + 後台介面）

```bash
git clone https://github.com/LUCY0299/NCU---Aalto_web.git
cd NCU---Aalto_web/admin/backend

python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # macOS / Linux

pip install -r requirements.txt
cp .env.example .env           # 內容見「環境變數」
uvicorn main:app --reload --port 8000
```

第一次啟動會自動建立資料表並寫入初始資料（不必另外執行 `seed.py`）。

- 後台：http://localhost:8000/admin/ （本機預設帳號 `admin`，密碼為 `.env` 的 `ADMIN_PASSWORD`）
- API 文件：http://localhost:8000/docs

> ⚠️ 啟動時終端機會印出目前連線的資料庫。若看到 `[DB][WARNING] 遠端/正式站資料庫`，代表你正在直接修改**正式站資料**，請立刻檢查 `.env` 的 `DATABASE_URL`。

### 2. 前台（Next.js）

```bash
cd NCU---Aalto_web/web
npm install
npm run dev                    # http://localhost:3000 ，英文版 /en
```

> ⚠️ 前台預設讀取**正式站** API。要讓本機前台讀本機後端，在 `web/.env.local` 加上
> `NEXT_PUBLIC_API_URL=http://localhost:8000` 後重啟 `npm run dev`。

---

## 環境變數

### 後端 `admin/backend/.env`

| 變數 | 說明 |
|------|------|
| `SECRET_KEY` | JWT 簽章密鑰。產生：`python -c "import secrets; print(secrets.token_hex(32))"` |
| `TOKEN_EXPIRE_HOURS` | 登入有效時間（小時），預設 24 |
| `DATABASE_URL` | 本機 `sqlite:///./admin.db`；正式 `postgresql://使用者:密碼@127.0.0.1:5432/資料庫` |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | 首次建立管理員帳號用。之後改密碼請用 `python change_password.py` |

### 前台 `web/.env.local`（本機）／ `web/.env.production`（正式站）

| 變數 | 說明 |
|------|------|
| `NEXT_PUBLIC_API_URL` | 後台 API 位址。正式站為 `https://aalto.mgt.ncu.edu.tw`（經公開網域轉接）；本機開發用 `http://localhost:8000`；未設定時程式預設 `https://aalto-api.mgt.ncu.edu.tw`（只限校內）。修改後需重新 `npm run build` |

`.env` 含密鑰，已列在 `.gitignore`，**請勿上傳**。

---

## 資料模型

```
Page（頁面，slug 例如 home、events）
  ├── Section（區塊，section_key 例如 hero、event_news）× N
  │     └── ContentField（欄位）× N × 語系（zh-TW / en-US）
  └── 子頁面（以 parent_slug 指向父頁面）
```

清單類內容（活動、文章、校友、連結卡片、導覽列…）以 JSON 陣列字串存在單一欄位中，每筆都有 `is_active`，設為 `false` 時前台不顯示。

---

## API 概要

完整、可試打的文件在 `/docs`。前綴皆為 `/api/v1`。

| 方法 | 路徑 | 登入 | 說明 |
|------|------|:---:|------|
| POST | `/auth/login` | | 登入，取得 JWT |
| GET | `/content/{slug}/{section_key}?locale=` | | **前台主要使用**：取得單一區塊內容 |
| GET | `/pages/{slug}` | | 取得頁面完整內容 |
| GET | `/search?q=&locale=` | | 導覽列全站搜尋（最多 8 筆） |
| GET | `/pages`、`/page-tree` | ✔ | 頁面列表 / 樹狀結構 |
| PUT | `/sections/{id}/fields` | ✔ | **後台儲存時使用**：批次更新區塊欄位 |
| PATCH | `/sections/{id}/status` | ✔ | 啟用 / 停用區塊 |
| POST | `/upload` | ✔ | 上傳圖片，存到 `uploads/<頁面>/` |

```javascript
// 前台讀取範例
const res = await fetch(`${BASE_URL}/api/v1/content/home/hero?locale=zh-TW`);
const { is_active, fields } = await res.json();   // fields.title、fields.image_url …
```

---

## 部署到正式站

程式碼合併到 `main` 後，正式站**不會自動更新**，需 SSH 進伺服器手動更新（連線資訊見維護手冊）。只改後台內容（文字、圖片）不需要部署。

```bash
cd ~/NCU---Aalto_web
git pull origin main

# 前台（web/ 有改動時）
cd web && npm install && npm run build
sudo systemctl restart aalto-web

# 後端（admin/backend/ 有改動時）
sudo systemctl restart aalto-admin

# 後台介面（admin/frontend/ 有改動時）：git pull 後即生效，瀏覽器 Ctrl+F5 強制重新整理

# 查看錯誤
sudo journalctl -u aalto-admin -n 100 --no-pager
```

正式站需定期備份**資料庫**與 **`admin/backend/uploads/` 資料夾**（資料庫只存圖片網址，圖片檔案在 uploads）。目前伺服器**沒有自動備份排程**，請手動備份或設定排程。

修改 nginx 設定時，請保留 `aalto-api` 中 `/uploads/` 開放讀取的例外：資料庫中的圖片網址都指向 `aalto-api`，移除後校外訪客會看不到所有圖片。

---

## 開發注意事項

- **新增前台頁面**時需同時建立：
  1. `web/app/<路徑>/page.jsx` **與** `web/app/en/<路徑>/page.jsx`
  2. 在 `admin/backend/search_utils.py` 的 `PAGE_ROUTES` 加上「後台 slug → 前台網址、中英文名稱」，新頁面才搜尋得到
  3. 需要出現在選單的話，到後台「導覽列」加入連結（中英文都要）
- 使用 `useSearchParams()` 的頁面要包在 `<Suspense>` 裡（參考 `app/eventlist-2/page.jsx`），否則 `npm run build` 會失敗。
- 圖片網址：後台編輯器會把上傳結果存成完整網址 `https://aalto-api.mgt.ncu.edu.tw/uploads/...`；前台的 `getImageUrl()` 對相對路徑會自動補上 `NEXT_PUBLIC_API_URL`。
- 活動、文章詳情頁以陣列位置 `?index=N` 取資料；調整清單順序後，舊的分享連結會指到不同篇。
- 本機與正式站資料庫各自獨立，不會同步。

---

## Git 協作流程

`main` 為正式版本，每位開發者在自己的分支開發，完成後合併回 `main`。

```bash
git checkout <你的分支>
git pull origin main                 # 開始前先同步

git add <檔案>
git commit -m "feat: 說明"            # feat / fix / refactor / style / chore
git push origin <你的分支>

git checkout main && git pull origin main
git merge <你的分支> && git push origin main
git checkout <你的分支>
```

- 不要直接在 `main` 上修改；合併前先告知其他成員
- 不要提交 `.env`、`*.db`、`venv/`、`node_modules/`、測試用的 `uploads/` 檔案與 `*.bak`

---

## 開發者

| 名字 | 聯絡方式 |
|------|---------|
| 琦崴（Lucy） | [@LUCY0299](https://github.com/LUCY0299) |
| 芝瑢（Rong） | [lizrong1017@gmail.com](mailto:lizrong1017@gmail.com) |

## 授權

MIT License © 2025 NCU × Aalto EMBA Program
