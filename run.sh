#!/bin/bash
# ขั้นตอนทั้งหมดของงานอัตโนมัติ (stocks.yml เรียกไฟล์นี้)
set -e
push() { (
  cd out
  [ -d .git ] || git init -q -b data
  git config user.name stocks-bot
  git config user.email stocks-bot@users.noreply.github.com
  git add -A
  git diff --cached --quiet || git commit -q -m "update prices"
  git push -q "$REPO_URL" data
); }
pip install -q yfinance
git clone -q --depth 1 -b data "$REPO_URL" out || mkdir -p out
python update_stocks.py
node scan.js
push
python fundamentals.py || echo "::warning::ดึงข้อมูลพื้นฐานไม่สำเร็จ"
node value.js || echo "::warning::คำนวณมูลค่าไม่สำเร็จ"
push
