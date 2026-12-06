# Puti-AI 教學工具庫 — 自動備份網站

本專案定期備份 [Puti-AI 教學工具庫 (Padlet)](https://padlet.com/clongwh/puti_ai_tools) 的所有分類、工具名稱與連結至 `data/tools.json`，並透過靜態網頁提供快速搜尋、分類瀏覽與匯出（JSON / CSV）。

## 自動化機制
- **排程更新**：透過 GitHub Actions（`.github/workflows/weekly-backup.yml`），每週日台灣時間 08:00（UTC 00:00）自動使用 Playwright 抓取最新看板資料並更新 `data/tools.json`。
- **手動更新**：可隨時至 GitHub Repo 的 **Actions → Weekly Padlet Backup → Run workflow** 立即觸發備份。
- **歷史版本**：每次更新皆會產生 Git Commit，可隨時回溯任何時間點的備份紀錄。

## 本地執行
```bash
pip install playwright
playwright install chromium
python scripts/scrape_padlet.py
```
